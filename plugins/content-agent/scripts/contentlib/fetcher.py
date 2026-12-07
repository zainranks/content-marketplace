"""Paid lookups with a cache in front (plan §9): SERPs, volume/difficulty, page parsing.

Nothing is requested twice inside its cache window, every paid call lands in `spend.jsonl`,
and the DataForSEO client is only created when something really has to be fetched — a run
that is fully cached works without credentials.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, as_completed

from contentlib import cache as cache_mod
from contentlib import costs, spend
from contentlib.cache import Cache
from contentlib.config import FETCH_WORKERS, GAP_MAX_COMPETITOR_RANK
from contentlib.dfs import DfsClient, DfsError, default_client
from contentlib.niche import Niche
from contentlib.serp_parse import slim, unresolved_count
from contentlib.textutils import normalize_text

ADS_MAX_CHARS = 80
ADS_MAX_WORDS = 10
_ADS_FORBIDDEN = re.compile(r"[,!@%^()={};~`<>?\\|]")
RELATED, SUGGESTIONS = "related_keywords", "keyword_suggestions"
IDEA_SOURCES = {RELATED: "labs_related", SUGGESTIONS: "labs_suggestions"}  # endpoint -> source label
NO_DATA = {"search_volume": None, "keyword_difficulty": None, "intent": None, "source": "none"}


def _fold(keyword: str) -> str:
    return " ".join(keyword.lower().split())


def _batches(values: list[str], size: int) -> list[list[str]]:
    return [values[start:start + size] for start in range(0, len(values), size)]


def _ads_eligible(keyword: str) -> bool:
    return (len(keyword) <= ADS_MAX_CHARS and len(keyword.split()) <= ADS_MAX_WORDS
            and not _ADS_FORBIDDEN.search(keyword))


class Fetcher:
    def __init__(self, niche: Niche, client_factory: Callable[[], DfsClient] = default_client,
                 today: str | None = None, workers: int = FETCH_WORKERS) -> None:
        self.niche = niche
        self.cache = Cache(niche.paths.serp_cache)
        self.warnings: list[str] = []
        self._factory = client_factory
        self._client_instance: DfsClient | None = None
        self._today = today
        self._workers = workers

    def _client(self) -> DfsClient:
        if self._client_instance is None:
            self._client_instance = self._factory()
        return self._client_instance

    # ---- SERPs
    def _serp_key(self, keyword: str) -> str:
        n = self.niche
        return Cache.key(keyword, n.location_code, n.language_code, n.device)

    def serp_entry(self, keyword: str) -> dict | None:
        ttl = self.niche.thresholds.serp_cache_ttl_days
        return self.cache.get(cache_mod.SERP, self._serp_key(keyword), ttl, self._today)

    def missing_serps(self, keywords: list[str], refresh: bool = False) -> list[str]:
        return [k for k in keywords if refresh or self.serp_entry(k) is None]

    def _fetch_one_serp(self, keyword: str) -> tuple[dict | None, float] | DfsError:
        n = self.niche
        try:
            return self._client().serp(keyword, n.location_code, n.language_code, n.device)
        except DfsError as exc:
            return exc

    def _note_redirects(self, keyword: str, result: dict | None) -> None:
        unresolved = unresolved_count(result)
        if unresolved:
            self.warnings.append(f"{keyword}: {unresolved} of the results came back as a Google redirect, "
                                 "so its address is unknown")

    def _keep_serp(self, keyword: str, outcome: tuple[dict | None, float] | DfsError, errors: dict) -> None:
        """Caches and logs one SERP that came back, or notes why it did not."""
        if isinstance(outcome, DfsError):
            errors[keyword] = str(outcome)
            return
        n = self.niche
        result, cost = outcome
        request = {"keyword": keyword, "location_code": n.location_code,
                   "language_code": n.language_code, "device": n.device}
        self.cache.put(cache_mod.SERP, self._serp_key(keyword), request, slim(result), cost)
        spend.record(n.paths.spend, "serp", keyword, cost)
        self._note_redirects(keyword, result)

    def _buy_serps(self, todo: list[str], errors: dict) -> None:
        """Each SERP is kept as soon as it arrives, so a run that stops partway (no credit left, Ctrl-C)
        keeps and logs everything it paid for, including the requests that were still on their way."""
        pool = ThreadPoolExecutor(max_workers=max(1, min(self._workers, len(todo))))
        futures = {pool.submit(self._fetch_one_serp, keyword): keyword for keyword in todo}
        kept: set[Future] = set()
        try:
            for future in as_completed(futures):
                kept.add(future)
                self._keep_serp(futures[future], future.result(), errors)
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
            for future, keyword in futures.items():
                if future not in kept and not future.cancelled() and future.exception() is None:
                    self._keep_serp(keyword, future.result(), errors)

    def fetch_serps(self, keywords: list[str], refresh: bool = False) -> tuple[dict[str, dict], dict[str, str]]:
        """Cache entries (`result`, `fetched_at`) per keyword, and the keywords that failed."""
        todo = self.missing_serps(keywords, refresh)
        errors: dict[str, str] = {}
        if todo:
            self._client()  # fail early, on the calling thread, when credentials are missing
            self._buy_serps(todo, errors)
        entries = {k: self.serp_entry(k) for k in keywords if k not in errors}
        return {k: entry for k, entry in entries.items() if entry is not None}, errors

    # ---- Volume and difficulty
    def _overview_key(self, keyword: str) -> str:
        return Cache.key("overview", keyword, self.niche.location_code, self.niche.language_code)

    def _overview_entry(self, keyword: str) -> dict | None:
        ttl = self.niche.thresholds.volume_cache_ttl_days
        return self.cache.get(cache_mod.OVERVIEW, self._overview_key(keyword), ttl, self._today)

    def missing_overview(self, keywords: list[str], refresh: bool = False) -> list[str]:
        """Keywords without a cached volume; with `refresh`, also those whose volume was unknown."""
        entries = {k: self._overview_entry(k) for k in keywords}
        return [k for k, entry in entries.items()
                if entry is None or (refresh and entry["result"].get("search_volume") is None)]

    def _store_overview(self, keyword: str, metrics: dict) -> None:
        self.cache.put(cache_mod.OVERVIEW, self._overview_key(keyword), {"keyword": keyword}, metrics, 0)

    def _labs_overview(self, keywords: list[str]) -> dict[str, dict]:
        """Labs volumes, each batch cached as soon as it arrives (a run that stops keeps what it paid for)."""
        n = self.niche
        found: dict[str, dict] = {}
        for batch in _batches(keywords, costs.OVERVIEW_BATCH):
            metrics, cost = self._client().keyword_overview(batch, n.location_code, n.language_code)
            spend.record(n.paths.spend, "overview", f"{len(batch)} keywords", cost)
            folded = {_fold(k): v for k, v in metrics.items()}
            for keyword in batch:
                row = folded.get(_fold(keyword))
                if row and row.get("search_volume") is not None:
                    found[keyword] = {"search_volume": row.get("search_volume"),
                                      "keyword_difficulty": row.get("keyword_difficulty"),
                                      "intent": row.get("intent"), "source": "labs"}
                    self._store_overview(keyword, found[keyword])
        return found

    def _ads_volumes(self, keywords: list[str]) -> dict[str, dict] | None:
        """Google Ads volumes for keywords Labs has no data for. None when the lookup failed."""
        n = self.niche
        found: dict[str, dict] = {k: dict(NO_DATA) for k in keywords if not _ads_eligible(k)}
        for batch in _batches([k for k in keywords if _ads_eligible(k)], costs.ADS_VOLUME_BATCH):
            try:
                volumes, cost = self._client().ads_search_volume(batch, n.location_code, n.language_code)
            except DfsError as exc:
                self.warnings.append(f"Google Ads volume lookup failed ({exc}); those volumes stay unknown")
                return None
            spend.record(n.paths.spend, "ads_volume", f"{len(batch)} keywords", cost)
            respelled = {normalize_text(answered): volume for answered, volume in volumes.items()}
            for keyword in batch:
                volume = volumes.get(_fold(keyword))
                volume = respelled.get(normalize_text(keyword)) if volume is None else volume
                found[keyword] = dict(NO_DATA) if volume is None else {**NO_DATA, "search_volume": volume,
                                                                        "source": "google_ads"}
        return found

    def fetch_overview(self, keywords: list[str], refresh: bool = False) -> dict[str, dict]:
        """search_volume, keyword_difficulty, intent and source for every keyword."""
        todo = self.missing_overview(keywords, refresh)
        if todo:
            from_labs = self._labs_overview(todo)
            from_ads = self._ads_volumes([k for k in todo if k not in from_labs])
            for keyword, metrics in (from_ads or {}).items():
                self._store_overview(keyword, metrics)
        entries = {k: self._overview_entry(k) for k in keywords}
        return {k: (entry["result"] if entry else dict(NO_DATA)) for k, entry in entries.items()}

    # ---- Pages (OnPage content parsing)
    def _page_entry(self, url: str) -> dict | None:
        ttl = self.niche.thresholds.serp_cache_ttl_days
        return self.cache.get(cache_mod.ONPAGE, Cache.key("parse", url), ttl, self._today)

    def missing_pages(self, urls: list[str]) -> list[str]:
        return [u for u in urls if self._page_entry(u) is None]

    def fetch_page(self, url: str) -> dict | None:
        """Parsed content of one page (headings and text), or None when it could not be read."""
        entry = self._page_entry(url)
        if entry is None:
            try:
                item, cost = self._client().content_parsing(url)
            except DfsError as exc:
                self.warnings.append(f"could not parse {url} ({exc})")
                return None
            entry = self.cache.put(cache_mod.ONPAGE, Cache.key("parse", url), {"url": url}, item, cost)
            spend.record(self.niche.paths.spend, "content_parsing", url, cost)
        return entry["result"]

    def page_signals(self, url: str) -> dict | None:
        """Page-type signals read from this page earlier (see onpage), or None."""
        ttl = self.niche.thresholds.serp_cache_ttl_days
        entry = self.cache.get(cache_mod.ONPAGE, Cache.key("signals", url), ttl, self._today)
        return entry["result"] if entry else None

    def store_page_signals(self, url: str, signals: dict) -> None:
        self.cache.put(cache_mod.ONPAGE, Cache.key("signals", url), {"url": url}, signals, 0)

    # ---- Keyword ideas (DataForSEO Labs: Related Keywords, Keyword Suggestions)
    def _idea_entry(self, endpoint: str, seed: str, limit: int) -> dict | None:
        n = self.niche
        key = Cache.key(endpoint, seed, n.location_code, n.language_code, limit)
        return self.cache.get(cache_mod.LABS, key, n.thresholds.serp_cache_ttl_days, self._today)

    def missing_ideas(self, seeds: list[str], limit: int, refresh: bool = False) -> list[str]:
        """Seeds whose ideas (from either endpoint) are not cached."""
        return [seed for seed in seeds
                if refresh or any(self._idea_entry(endpoint, seed, limit) is None for endpoint in IDEA_SOURCES)]

    def _buy_ideas(self, endpoint: str, seed: str, limit: int) -> dict:
        n = self.niche
        ask = self._client().related_keywords if endpoint == RELATED else self._client().keyword_suggestions
        rows, cost = ask(seed, n.location_code, n.language_code, limit)
        request = {"keyword": seed, "location_code": n.location_code, "language_code": n.language_code,
                   "limit": limit}
        key = Cache.key(endpoint, seed, n.location_code, n.language_code, limit)
        entry = self.cache.put(cache_mod.LABS, key, request, rows, cost)
        spend.record(n.paths.spend, endpoint, seed, cost)
        return entry

    def keyword_ideas(self, seed: str, limit: int, refresh: bool = False) -> list[dict]:
        """New keyword ideas around one seed: Labs related keywords, then keyword suggestions, each
        bought once per cache window. Every row says which endpoint it came from."""
        found: list[dict] = []
        for endpoint, source in IDEA_SOURCES.items():
            entry = None if refresh else self._idea_entry(endpoint, seed, limit)
            entry = entry or self._buy_ideas(endpoint, seed, limit)
            found += [{**row, "source": source} for row in entry["result"]]
        return found

    # ---- Competitor gap (DataForSEO Labs)
    def _gap_request(self, competitor: str, limit: int) -> dict:
        n = self.niche
        return {"competitor": competitor, "own_domain": n.domain, "location_code": n.location_code,
                "language_code": n.language_code, "min_volume": n.thresholds.min_search_volume,
                "max_rank": GAP_MAX_COMPETITOR_RANK, "limit": limit}

    def _gap_entry(self, competitor: str, limit: int) -> dict | None:
        key = Cache.key("gap", *self._gap_request(competitor, limit).values())
        return self.cache.get(cache_mod.LABS, key, self.niche.thresholds.serp_cache_ttl_days, self._today)

    def missing_gaps(self, competitors: list[str], limit: int, refresh: bool = False) -> list[str]:
        return [c for c in competitors if refresh or self._gap_entry(c, limit) is None]

    def _buy_gap(self, competitor: str, limit: int) -> tuple[list[dict], float]:
        """Domain Intersection; when that request fails, the competitor's own ranked keywords."""
        request = self._gap_request(competitor, limit)
        market = (request["location_code"], request["language_code"], request["min_volume"],
                  request["max_rank"], limit)
        try:
            return self._client().domain_gap(competitor, request["own_domain"], *market)
        except DfsError as exc:
            self.warnings.append(
                f"Domain Intersection failed for {competitor} ({exc}); its ranked keywords were used instead")
            return self._client().ranked_keywords(competitor, *market)

    def fetch_gap(self, competitor: str, limit: int, refresh: bool = False) -> list[dict]:
        """Keywords a competitor ranks for and this site does not (plan §4-D): keyword, search_volume,
        keyword_difficulty, intent, rank, url."""
        entry = None if refresh else self._gap_entry(competitor, limit)
        if entry is None:
            rows, cost = self._buy_gap(competitor, limit)
            request = self._gap_request(competitor, limit)
            entry = self.cache.put(cache_mod.LABS, Cache.key("gap", *request.values()), request, rows, cost)
            spend.record(self.niche.paths.spend, "gap", competitor, cost)
        return entry["result"]

    # ---- Cost
    def estimate(self, keywords: list[str], refresh: bool = False, candidate_serps: int = 0,
                 candidate_volumes: int = 0) -> costs.CostPlan:
        """`candidate_*` count the extra SERPs and volumes of main-keyword candidates (see validate)."""
        return costs.estimate_validation(len(self.missing_serps(keywords, refresh)) + candidate_serps,
                                         len(self.missing_overview(keywords, refresh)) + candidate_volumes,
                                         candidate_serps)
