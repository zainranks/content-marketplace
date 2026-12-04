"""DataForSEO REST client (stdlib only). Scripts call the API directly so SERP JSON never has to
pass through the model's context.

Credentials are looked up in this order and never printed:
  1. DATAFORSEO_LOGIN (or DATAFORSEO_USERNAME) + DATAFORSEO_PASSWORD environment variables
  2. the `env` block of a `dataforseo` MCP server in ~/.claude.json
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from contentlib.config import SERP_DEPTH
from contentlib.errors import AccountError, ContentError

API_ROOT = "https://api.dataforseo.com"
SERP_PATH = "/v3/serp/google/organic/live/advanced"
OVERVIEW_PATH = "/v3/dataforseo_labs/google/keyword_overview/live"
ADS_VOLUME_PATH = "/v3/keywords_data/google_ads/search_volume/live"
RANKED_PATH = "/v3/dataforseo_labs/google/ranked_keywords/live"
INTERSECTION_PATH = "/v3/dataforseo_labs/google/domain_intersection/live"
RELATED_PATH = "/v3/dataforseo_labs/google/related_keywords/live"
SUGGESTIONS_PATH = "/v3/dataforseo_labs/google/keyword_suggestions/live"
RELATED_DEPTH = 2  # two levels of "searches related to": up to 72 keywords per seed
CONTENT_PARSING_PATH ="/v3/on_page/content_parsing/live"
USER_PATH = "/v3/appendix/user_data"
LABS_LOCATIONS_PATH = "/v3/dataforseo_labs/locations_and_languages"

OK_CODE = 20000
NO_RESULTS_CODE = 40102
PARTIAL_RESULTS_CODE = 40106
FATAL_CODES = {40100, 40104, 40200, 40201, 40203, 40204, 40207, 40208, 40210}
RETRY_CODES = {40101, 40103, 40202, 40209, 50000, 50001, 50301, 50302, 50303, 50401, 50402}
FATAL_HTTP = (401, 402, 403)
MAX_ATTEMPTS = 4
BACKOFF_SECONDS = 4
SERP_MAX_TURNAROUND_SECONDS = 260  # DataForSEO's ceiling once goto redirects are resolved
REQUEST_TIMEOUT_SECONDS = 300

Transport = Callable[[str, str, object], dict]


class DfsError(ContentError):
    """A single request failed; other requests can continue."""


class TransportError(Exception):
    """Network-level failure that is worth retrying."""


@dataclass(frozen=True)
class Credentials:
    login: str
    password: str

    def header(self) -> str:
        token = base64.b64encode(f"{self.login}:{self.password}".encode()).decode()
        return f"Basic {token}"


def load_credentials() -> Credentials:
    login = os.environ.get("DATAFORSEO_LOGIN") or os.environ.get("DATAFORSEO_USERNAME")
    password = os.environ.get("DATAFORSEO_PASSWORD")
    if login and password:
        return Credentials(login, password)
    config = Path.home() / ".claude.json"
    if config.exists():
        try:
            env = json.loads(config.read_text(encoding="utf-8"))["mcpServers"]["dataforseo"]["env"]
            login = env.get("DATAFORSEO_LOGIN") or env.get("DATAFORSEO_USERNAME")
            password = env.get("DATAFORSEO_PASSWORD")
            if login and password:
                return Credentials(login, password)
        except (KeyError, TypeError, json.JSONDecodeError):
            pass
    raise AccountError(
        "DataForSEO credentials not found. Set the DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD environment "
        "variables (API credentials from https://app.dataforseo.com/api-access), then open a new terminal."
    )


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """The API answers directly. Following a redirect would hand the credentials to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201 - stdlib signature
        return None


def http_transport(creds: Credentials) -> Transport:
    """Real HTTPS transport. Account-level HTTP errors stop the run; the rest are retried."""
    opener = urllib.request.build_opener(_NoRedirects)

    def send(method: str, path: str, payload: object) -> dict:
        body = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(
            API_ROOT + path, data=body, method=method,
            headers={"Authorization": creds.header(), "Content-Type": "application/json"},
        )
        try:
            with opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            if exc.code in FATAL_HTTP:
                raise AccountError(f"HTTP {exc.code} from DataForSEO (check credentials and balance)") from exc
            raise TransportError(f"HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise TransportError(f"network: {exc}") from exc

    return send


def _flat_keyword_row(keyword_data: dict, serp_element: dict) -> dict:
    return {
        "keyword": keyword_data.get("keyword") or "",
        "search_volume": (keyword_data.get("keyword_info") or {}).get("search_volume"),
        "keyword_difficulty": (keyword_data.get("keyword_properties") or {}).get("keyword_difficulty"),
        "intent": (keyword_data.get("search_intent_info") or {}).get("main_intent"),
        "rank": serp_element.get("rank_group"),
        "url": serp_element.get("url") or "",
    }


def _idea(keyword_data: dict) -> dict:
    return {"keyword": keyword_data.get("keyword") or "",
            "search_volume": (keyword_data.get("keyword_info") or {}).get("search_volume")}


def _first_result(task: dict) -> dict:
    return (task.get("result") or [None])[0] or {}


class DfsClient:
    def __init__(self, transport: Transport, sleep: Callable[[float], None] = time.sleep) -> None:
        self._transport = transport
        self._sleep = sleep

    def call(self, method: str, path: str, payload: object = None) -> dict:
        """Send one request and return tasks[0] (status_code, cost, result).

        Retries transient failures with backoff. Raises AccountError for account problems and
        DfsError for request-specific failures.
        """
        last_error = ""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                data = self._transport(method, path, payload)
            except TransportError as exc:
                last_error = str(exc)
            else:
                task = (data.get("tasks") or [{}])[0]
                top_code, task_code = data.get("status_code"), task.get("status_code", data.get("status_code"))
                message = f"{task_code}: {task.get('status_message') or data.get('status_message')}"
                if top_code in FATAL_CODES or task_code in FATAL_CODES:
                    raise AccountError(f"DataForSEO account problem ({message})")
                if top_code == OK_CODE and task_code in (OK_CODE, NO_RESULTS_CODE, PARTIAL_RESULTS_CODE):
                    return task
                if top_code not in RETRY_CODES and task_code not in RETRY_CODES:
                    raise DfsError(message)
                last_error = message
            if attempt < MAX_ATTEMPTS:
                self._sleep(BACKOFF_SECONDS * 2 ** (attempt - 1))
        raise DfsError(f"gave up after {MAX_ATTEMPTS} attempts ({last_error})")

    def serp(self, keyword: str, location_code: int, language_code: str, device: str,
             depth: int = SERP_DEPTH) -> tuple[dict | None, float]:
        """Top organic results plus SERP features for one keyword. Result is None when Google has none.

        Google now hands out organic links as `google.com/goto?url=…` redirects; `resolve_goto_urls`
        asks DataForSEO for the real addresses (up to 40 s more, same price)."""
        task = self.call("POST", SERP_PATH, [{
            "keyword": keyword, "location_code": location_code, "language_code": language_code,
            "device": device, "os": "android" if device == "mobile" else "windows", "depth": depth,
            "resolve_goto_urls": True,
        }])
        return (task.get("result") or [None])[0], float(task.get("cost") or 0)

    def keyword_overview(self, keywords: list[str], location_code: int,
                         language_code: str) -> tuple[dict[str, dict], float]:
        """Volume, difficulty and intent per keyword (max 700). Keywords without data are omitted."""
        task = self.call("POST", OVERVIEW_PATH, [{
            "keywords": keywords, "location_code": location_code, "language_code": language_code,
        }])
        metrics = {}
        for item in _first_result(task).get("items") or []:
            info = item.get("keyword_info") or {}
            metrics[item.get("keyword") or ""] = {
                "search_volume": info.get("search_volume"),
                "keyword_difficulty": (item.get("keyword_properties") or {}).get("keyword_difficulty"),
                "intent": (item.get("search_intent_info") or {}).get("main_intent"),
                "cpc": info.get("cpc"),
            }
        return metrics, float(task.get("cost") or 0)

    def ads_search_volume(self, keywords: list[str], location_code: int,
                          language_code: str) -> tuple[dict[str, int | None], float]:
        """Google Ads volumes (max 1000 keywords). Keys are lowercased, as Google Ads returns them."""
        task = self.call("POST", ADS_VOLUME_PATH, [{
            "keywords": keywords, "location_code": location_code, "language_code": language_code,
        }])
        volumes = {(row.get("keyword") or "").lower(): row.get("search_volume") for row in task.get("result") or []}
        return volumes, float(task.get("cost") or 0)

    def ranked_keywords(self, target: str, location_code: int, language_code: str, min_volume: int,
                        max_rank: int, limit: int) -> tuple[list[dict], float]:
        """Keywords a domain ranks for organically, highest volume first."""
        task = self.call("POST", RANKED_PATH, [{
            "target": target, "location_code": location_code, "language_code": language_code,
            "item_types": ["organic"],
            "filters": [["keyword_data.keyword_info.search_volume", ">=", min_volume], "and",
                        ["ranked_serp_element.serp_item.rank_group", "<=", max_rank]],
            "order_by": ["keyword_data.keyword_info.search_volume,desc"], "limit": limit,
        }])
        rows = [
            _flat_keyword_row(
                item.get("keyword_data") or {},
                (item.get("ranked_serp_element") or {}).get("serp_item") or {},
            )
            for item in _first_result(task).get("items") or []
        ]
        return rows, float(task.get("cost") or 0)

    def domain_gap(self, competitor: str, own_domain: str, location_code: int, language_code: str,
                   min_volume: int, max_rank: int, limit: int) -> tuple[list[dict], float]:
        """Keywords the competitor ranks for and our domain does not (intersections=false)."""
        task = self.call("POST", INTERSECTION_PATH, [{
            "target1": competitor, "target2": own_domain, "intersections": False,
            "location_code": location_code, "language_code": language_code, "item_types": ["organic"],
            "filters": [["keyword_data.keyword_info.search_volume", ">=", min_volume], "and",
                        ["first_domain_serp_element.rank_group", "<=", max_rank]],
            "order_by": ["keyword_data.keyword_info.search_volume,desc"], "limit": limit,
        }])
        rows = [
            _flat_keyword_row(item.get("keyword_data") or {}, item.get("first_domain_serp_element") or {})
            for item in _first_result(task).get("items") or []
        ]
        return rows, float(task.get("cost") or 0)

    def related_keywords(self, keyword: str, location_code: int, language_code: str,
                         limit: int) -> tuple[list[dict], float]:
        """Searches Google lists as related to the seed, two levels deep (up to 72), highest volume first."""
        task = self.call("POST", RELATED_PATH, [{
            "keyword": keyword, "location_code": location_code, "language_code": language_code,
            "depth": RELATED_DEPTH, "limit": limit,
        }])
        rows = [_idea(item.get("keyword_data") or {}) for item in _first_result(task).get("items") or []]
        return [row for row in rows if row["keyword"]], float(task.get("cost") or 0)

    def keyword_suggestions(self, keyword: str, location_code: int, language_code: str,
                            limit: int) -> tuple[list[dict], float]:
        """Longer searches that hold the seed phrase, highest volume first."""
        task = self.call("POST", SUGGESTIONS_PATH, [{
            "keyword": keyword, "location_code": location_code, "language_code": language_code, "limit": limit,
        }])
        rows = [_idea(item) for item in _first_result(task).get("items") or []]
        return [row for row in rows if row["keyword"]], float(task.get("cost") or 0)

    def content_parsing(self, url: str, accept_language: str = "") -> tuple[dict | None, float]:
        """Structured content (headings and text) of one page; None when the page gave nothing."""
        payload = {"url": url}
        if accept_language:
            payload["accept_language"] = accept_language
        task = self.call("POST", CONTENT_PARSING_PATH, [payload])
        items = _first_result(task).get("items") or []
        return (items[0] if items else None), float(task.get("cost") or 0)

    def balance(self) -> float | None:
        try:
            task = self.call("GET", USER_PATH)
        except DfsError:
            return None
        return (_first_result(task).get("money") or {}).get("balance")

    def labs_languages(self, location_code: int) -> list[str]:
        """Language codes DataForSEO Labs supports for a location (free call)."""
        task = self.call("GET", LABS_LOCATIONS_PATH)
        for location in task.get("result") or []:
            if location.get("location_code") == location_code:
                return [lang.get("language_code") for lang in location.get("available_languages") or []]
        return []


def default_client() -> DfsClient:
    return DfsClient(http_transport(load_credentials()))
