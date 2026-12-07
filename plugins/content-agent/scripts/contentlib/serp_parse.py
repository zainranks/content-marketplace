"""Turn a DataForSEO `organic/live/advanced` result into the facts the classifier reads:
the organic top 10, the SERP features, People Also Ask, related searches and the shape of the
featured snippet."""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from contentlib.config import TOP_N_RESULTS
from contentlib.textutils import host_of

VIDEO_TOP_MAX_RANK = 4  # a video block this high on the page counts as a strong video signal
LIST_MIN_ITEMS = 3
SUGGESTION_TYPES = ("related_searches", "people_also_search")
VIDEO_TYPES = ("video", "short_videos")
_BULLETS = re.compile(r"\s[·•▪●]\s")
_NUMBERED = re.compile(r"(?:^|\s)\d{1,2}[.)\-]\s")
_ORGANIC_KEYS = ("type", "rank_group", "rank_absolute", "url", "domain", "title", "description",
                 "breadcrumb", "website_name", "timestamp")
_SNIPPET_KEYS = ("type", "rank_absolute", "url", "domain", "title", "description")
_GOOGLE_HOST = re.compile(r"^(?:www\.)?google\.[a-z.]+$")
_REDIRECT_PATH = "/goto"


@dataclass(frozen=True)
class OrganicResult:
    position: int
    url: str
    domain: str
    title: str
    description: str = ""
    breadcrumb: str = ""
    website_name: str = ""
    has_price: bool = False
    is_price_range: bool = False
    has_rating: bool = False
    published: str = ""


@dataclass(frozen=True)
class Snapshot:
    keyword: str
    organic: tuple[OrganicResult, ...]
    features: tuple[str, ...]
    paa: tuple[str, ...]
    related: tuple[str, ...]
    featured_snippet: str | None  # paragraph | list | table
    featured_snippet_url: str = ""
    featured_snippet_domain: str = ""  # owner of the snippet, without `www.`
    featured_snippet_text: str = ""


def snippet_shape(item: dict) -> str:
    """Google does not label the snippet shape, so it is read from what came back."""
    if item.get("table"):
        return "table"
    text = item.get("description") or ""
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) >= LIST_MIN_ITEMS or len(_BULLETS.findall(text)) >= LIST_MIN_ITEMS - 1:
        return "list"
    if len(_NUMBERED.findall(text)) >= LIST_MIN_ITEMS:
        return "list"
    return "paragraph"


def is_google_redirect(url: str) -> bool:
    """A `google.<tld>/goto?url=…` link: the real address is sealed inside it."""
    parts = urlsplit(url or "")
    return bool(_GOOGLE_HOST.match(parts.netloc.lower())) and parts.path == _REDIRECT_PATH


def _address(item: dict) -> tuple[str, str]:
    """(url, domain). A redirect that DataForSEO did not resolve has no usable address; its site is
    taken from the breadcrumb when the breadcrumb is one (video results carry view counts there)."""
    url = item.get("url") or ""
    if not is_google_redirect(url):
        return url, item.get("domain") or ""
    crumb = (item.get("breadcrumb") or "").strip()
    return "", host_of(crumb) if crumb.startswith(("http://", "https://")) else ""


def unresolved_count(result: dict | None) -> int:
    """Organic results (raw or slimmed) whose address stayed a Google redirect."""
    items = (result or {}).get("items") or []
    return sum(1 for item in items if item.get("type") == "organic" and is_google_redirect(item.get("url") or ""))


def _organic(item: dict) -> OrganicResult:
    price = item.get("price") or {}
    url, domain = _address(item)
    return OrganicResult(
        position=int(item.get("rank_group") or 0),
        url=url,
        domain=domain,
        title=item.get("title") or "",
        description=item.get("description") or "",
        breadcrumb=item.get("breadcrumb") or "",
        website_name=item.get("website_name") or "",
        has_price=bool(price),
        is_price_range=bool(price.get("is_price_range")),
        has_rating=bool(item.get("rating")),
        published=item.get("timestamp") or "",
    )


def _titles(element: dict) -> list[str]:
    found = []
    for entry in element.get("items") or []:
        if isinstance(entry, str):
            found.append(entry)
        elif isinstance(entry, dict) and entry.get("title"):
            found.append(entry["title"])
    return found


def _feature_names(item: dict) -> list[str]:
    kind = item.get("type") or ""
    if kind == "featured_snippet":
        return [f"featured_snippet_{snippet_shape(item)}"]
    if kind in VIDEO_TYPES and 0 < int(item.get("rank_absolute") or 0) <= VIDEO_TOP_MAX_RANK:
        return [kind, "video_top"]
    return [kind] if kind else []


def _snippet_owner(snippet: dict | None) -> str:
    if not snippet:
        return ""
    return host_of(snippet.get("url") or "") or host_of(snippet.get("domain") or "")


def parse_serp(result: dict | None, keyword: str = "", top_n: int = TOP_N_RESULTS) -> Snapshot:
    """`result` is tasks[0].result[0] (raw or slimmed). None or empty means Google gave nothing."""
    items = (result or {}).get("items") or []
    organic = [_organic(item) for item in items if item.get("type") == "organic"]
    organic = sorted((r for r in organic if r.position > 0), key=lambda r: r.position)[:top_n]
    features: list[str] = []
    paa: list[str] = []
    related: list[str] = []
    snippet: dict | None = None
    for item in items:
        kind = item.get("type") or ""
        if kind == "organic":
            continue
        if kind in SUGGESTION_TYPES:
            related.extend(_titles(item))
            continue
        features.extend(name for name in _feature_names(item) if name not in features)
        if kind == "people_also_ask":
            paa.extend(_titles(item))
        elif kind == "featured_snippet" and snippet is None:
            snippet = item
    return Snapshot(
        keyword=keyword or (result or {}).get("keyword") or "",
        organic=tuple(organic),
        features=tuple(features),
        paa=tuple(dict.fromkeys(paa)),
        related=tuple(dict.fromkeys(related)),
        featured_snippet=snippet_shape(snippet) if snippet else None,
        featured_snippet_url=(snippet or {}).get("url") or "",
        featured_snippet_domain=_snippet_owner(snippet),
        featured_snippet_text=(snippet or {}).get("description") or "",
    )


def _slim_item(item: dict) -> dict:
    kind = item.get("type") or ""
    if kind == "organic":
        slim = {key: item[key] for key in _ORGANIC_KEYS if item.get(key) is not None}
        if item.get("price"):
            slim["price"] = {"is_price_range": bool(item["price"].get("is_price_range"))}
        if item.get("rating"):
            slim["rating"] = True
        return slim
    if kind == "featured_snippet":
        slim = {key: item[key] for key in _SNIPPET_KEYS if item.get(key) is not None}
        if item.get("table"):
            slim["table"] = {"table_header": (item["table"] or {}).get("table_header") or ["…"]}
        return slim
    slim = {"type": kind, "rank_absolute": item.get("rank_absolute")}
    if kind == "people_also_ask" or kind in SUGGESTION_TYPES:
        slim["items"] = _titles(item)
    return slim


def slim(result: dict | None) -> dict:
    """What we keep in the cache: only the fields the parser reads (a raw SERP is ~100 KB)."""
    result = result or {}
    kept = {key: result[key] for key in ("keyword", "check_url", "datetime", "item_types") if key in result}
    return {**kept, "items": [_slim_item(item) for item in result.get("items") or []]}
