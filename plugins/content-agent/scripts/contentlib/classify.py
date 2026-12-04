"""Label one ranking result with a page type and (for articles) a format — plan §5.3-B.

Rules are transparent on purpose: every label carries the signals that produced it, so a
person can see why a result was labelled and correct the rule. A result with no signal at all
is assumed to be an article only when its URL looks like a content page, and that guess is
marked as weak evidence.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from contentlib import signals as sg
from contentlib import taxonomy as tx
from contentlib.config import ANGLE_MIN_TITLES
from contentlib.niche import CustomType
from contentlib.serp_parse import OrganicResult
from contentlib.store import today_iso
from contentlib.textutils import (
    host_of,
    is_arabic,
    normalize_arabic,
    normalize_text,
    registered_domain,
    url_path,
    url_query,
)

STRONG_EVIDENCE_SCORE = 2
PLATFORM_WEIGHT = 5
CUSTOM_DOMAIN_WEIGHT = 5
CUSTOM_PATTERN_WEIGHT = 4
EVIDENCE_STRONG, EVIDENCE_WEAK, EVIDENCE_NONE = "strong", "weak", "none"
REFERENCE_DEFAULT_FORMAT = "what_is"


@dataclass(frozen=True)
class ResultClass:
    content_type: str
    content_format: str | None
    evidence: str
    signals: tuple[str, ...]


def site_kind(domain: str) -> str:
    host = host_of(domain)
    reg = registered_domain(host)
    if reg in sg.VIDEO_DOMAINS:
        return "video"
    if reg in sg.FORUM_DOMAINS or host.startswith(sg.FORUM_HOST_PREFIXES):
        return "forum"
    if reg in sg.SOCIAL_DOMAINS:
        return "social"
    if reg in sg.REFERENCE_DOMAINS:
        return "reference"
    if reg in sg.DIRECTORY_DOMAINS:
        return "directory"
    if reg.split(".")[0] in sg.MARKETPLACE_NAMES or reg in sg.RETAILER_DOMAINS:
        return "store"
    if reg in sg.PUBLISHER_DOMAINS:
        return "publisher"
    return ""


def _format_of(text: str) -> str | None:
    if sg.STARTS_HOW_TO.search(text):
        return "how_to"
    if sg.STARTS_WHAT_IS.search(text):
        return "what_is"
    if sg.CHOICE_WORD.search(text) or sg.OR_WITH_CHOICE.search(text):
        return "comparison"
    for name, pattern in sg.FORMAT_PATTERNS:
        if pattern.search(text):
            return name
    return None


def _slug_text(path: str) -> str:
    segments = [s for s in path.split("/") if s]
    return normalize_text(segments[-1].replace("-", " ").replace("_", " ")) if segments else ""


def detect_format(title: str, path: str = "") -> str | None:
    """Article format from the title; the URL slug is the fallback when the title says nothing."""
    return _format_of(normalize_text(title)) or (_format_of(_slug_text(path)) if path else None)


class _Tally:
    def __init__(self) -> None:
        self.scores: Counter[str] = Counter()
        self.signals: list[str] = []

    def add(self, content_type: str, weight: int, reason: str) -> None:
        self.scores[content_type] += weight
        self.signals.append(reason)


def _custom_signals(tally: _Tally, result: OrganicResult, title: str, path: str,
                    custom_types: tuple[CustomType, ...]) -> None:
    reg = registered_domain(host_of(result.domain))
    for custom in custom_types:
        if any(registered_domain(host_of(d)) == reg for d in custom.domains):
            tally.add(custom.id, CUSTOM_DOMAIN_WEIGHT, f"niche type {custom.id}: domain")
        if any(normalize_text(p) in title for p in custom.title_patterns if p.strip()):
            tally.add(custom.id, CUSTOM_PATTERN_WEIGHT, f"niche type {custom.id}: title pattern")
        if any(normalize_arabic(p.lower()) in path for p in custom.url_patterns if p.strip()):
            tally.add(custom.id, CUSTOM_PATTERN_WEIGHT, f"niche type {custom.id}: URL pattern")


def _site_signals(tally: _Tally, kind: str) -> None:
    if kind in ("video", "forum", "social"):
        tally.add(kind, PLATFORM_WEIGHT, f"{kind} platform")
    elif kind == "reference":
        tally.add("blog_post", PLATFORM_WEIGHT, "reference site")
    elif kind == "directory":
        tally.add("directory", 3, "directory site")
    elif kind == "publisher":
        tally.add("blog_post", 2, "publisher site")


def _root_signals(tally: _Tally, result: OrganicResult, title: str, kind: str) -> None:
    if sg.SERVICE_TITLE.search(title):
        tally.add("service_page", 5, "company homepage")
    elif sg.COMMERCE_TITLE.search(title) or result.has_price or kind == "store":
        tally.add("category_page", 5, "store homepage")
    else:
        tally.add("homepage", 4, "root URL")


def _url_signals(tally: _Tally, path: str, query: str, kind: str) -> bool:
    """Returns True when the URL is a product URL (later rules need to know)."""
    is_product = bool(sg.PRODUCT_PATH.search(path))
    is_article = bool(sg.ARTICLE_PATH.search(path))
    if is_product:
        tally.add("product_page", 3, "product URL")
    elif sg.CATEGORY_PATH.search(path) or (sg.SEARCH_QUERY.search(query) and path != "/"):
        if is_article or kind == "publisher":
            tally.add("hub", 3, "category archive of a content site")
        else:
            tally.add("category_page", 3, "category/search URL")
    if sg.HUB_PATH.search(path):
        tally.add("hub", 3, "tag/topic URL")
    if is_article:
        tally.add("blog_post", 3, "blog/article URL")
    if sg.SERVICE_PATH.search(path):
        tally.add("service_page", 3, "service URL")
    if sg.TOOL_PATH.search(path):
        tally.add("tool", 3, "tool URL")
    return is_product


def _snippet_signals(tally: _Tally, result: OrganicResult, path: str) -> None:
    if result.has_price and result.is_price_range:
        tally.add("category_page", 2, "price range in snippet")
    elif result.has_price:
        tally.add("product_page", 2, "price in snippet")
    if result.has_rating and not sg.ARTICLE_PATH.search(path):
        tally.add("product_page", 1, "rating stars")
    if result.published:
        tally.add("blog_post", 2, "publish date shown")


def _title_signals(tally: _Tally, result: OrganicResult, title: str, path: str,
                   kind: str, is_product: bool) -> None:
    title_format = _format_of(title)
    if title_format in sg.FORMATS_WITH_STRONG_TITLES:
        tally.add("blog_post", 2, f"{title_format} title")
    elif title_format == "listicle":
        tally.add("blog_post", 1, "listicle title")
    elif not is_product and _format_of(_slug_text(path)):
        tally.add("blog_post", 1, f"{_format_of(_slug_text(path))} URL slug")
    if sg.COMMERCE_TITLE.search(title):
        tally.add("category_page", 1, "shopping words in title")
    if sg.SERVICE_TITLE.search(title):
        tally.add("service_page", 1, "service words in title")
    if sg.TOOL_TITLE.search(title):
        tally.add("tool", 2, "tool words in title")
    if sg.CTA_TITLE.search(title) and not sg.ARTICLE_PATH.search(path):
        tally.add("landing_page", 2, "call to action in title")
    if kind == "store" and not is_product and not tally.scores["category_page"]:
        tally.add("category_page", 2, "store page that is not a product")


def _tally(result: OrganicResult, custom_types: tuple[CustomType, ...]) -> tuple[_Tally, str, str]:
    tally = _Tally()
    path = normalize_arabic(url_path(result.url).lower())
    query = url_query(result.url)
    title = normalize_text(result.title)
    kind = site_kind(result.domain)
    _custom_signals(tally, result, title, path, custom_types)
    _site_signals(tally, kind)
    if result.url and sg.HOMEPAGE_PATH.search(path) and not query:  # no address is not a root URL
        _root_signals(tally, result, title, kind)
        return tally, path, kind
    is_product = _url_signals(tally, path, query, kind)
    _snippet_signals(tally, result, path)
    _title_signals(tally, result, title, path, kind, is_product)
    return tally, path, kind


def _article_format(result: OrganicResult, path: str, kind: str, signals: list[str]) -> str:
    found = detect_format(result.title, path)
    if found:
        return found
    if kind == "reference":
        signals.append("format: reference page, read as a definition")
        return REFERENCE_DEFAULT_FORMAT
    signals.append(f"format: no marker in the title, default {tx.DEFAULT_FORMAT}")
    return tx.DEFAULT_FORMAT


def classify_result(result: OrganicResult, custom_types: tuple[CustomType, ...] = ()) -> ResultClass:
    tally, path, kind = _tally(result, custom_types)
    signals = list(tally.signals)
    ranked = tally.scores.most_common()
    if not ranked:
        if not result.url or sg.HOMEPAGE_PATH.search(path) or sg.FILE_PATH.search(path):
            return ResultClass(tx.UNKNOWN, None, EVIDENCE_NONE, ("no signal",))
        signals.append("no type signal: assumed an article")
        content_type, evidence = "blog_post", EVIDENCE_WEAK
    elif len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        signals.append(f"tie between {ranked[0][0]} and {ranked[1][0]}")
        return ResultClass(tx.UNKNOWN, None, EVIDENCE_NONE, tuple(signals))
    else:
        content_type = ranked[0][0]
        evidence = EVIDENCE_STRONG if ranked[0][1] >= STRONG_EVIDENCE_SCORE else EVIDENCE_WEAK
    content_format = None
    if content_type in tx.TYPES_WITH_FORMATS:
        content_format = _article_format(result, path, kind, signals)
    return ResultClass(content_type, content_format, evidence, tuple(signals))


def detect_angle(titles: list[str], keyword: str, current_year: int | None = None) -> str | None:
    """The angle most top-10 titles share (plan §5.2), in the keyword's language, or None."""
    normalized = [normalize_text(title) for title in titles]
    year = current_year or int(today_iso()[:4])
    counts: list[tuple[int, str]] = []
    for _, arabic, english, pattern in sg.ANGLES:
        hits = sum(1 for title in normalized if pattern.search(title))
        counts.append((hits, arabic if is_arabic(keyword) else english))
    year_hits = sum(1 for title in normalized if str(year) in sg.YEAR.findall(title))
    counts.append((year_hits, str(year)))
    best_hits, best_label = max(counts, key=lambda pair: pair[0])
    return best_label if best_hits >= ANGLE_MIN_TITLES else None
