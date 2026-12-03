"""Tier C signals (plan §5.3-C): when a result's URL and title say too little, read the page
itself — schema types, og:type, numbered headings, a contact form, a price, calls to action.

Pages are read directly (no API cost). When a site does not answer, DataForSEO content parsing
is the fallback and gives the headings. What is learnt is cached per URL, so later runs reuse it.
"""
from __future__ import annotations

import http.client
import ipaddress
import json
import re
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urlsplit

from contentlib import pagecontent
from contentlib import taxonomy as tx
from contentlib.classify import EVIDENCE_STRONG, ResultClass
from contentlib.config import FETCH_WORKERS
from contentlib.fetcher import Fetcher
from contentlib.htmlscan import scan
from contentlib.textutils import normalize_text

USER_AGENT = "Mozilla/5.0 (compatible; content-agent/1.0; page-type check)"
REQUEST_TIMEOUT_SECONDS = 15
MAX_PAGE_BYTES = 1_500_000
ALLOWED_SCHEMES = ("http", "https")
STRONG_SCORE = 3
MIN_NUMBERED_HEADINGS = 3
MIN_CTA_HITS = 2
LONG_ARTICLE_WORDS = 600
MAX_HEADINGS_KEPT = 60
UNREADABLE = {"source": "none"}

SCHEMA_VOTES = {
    "product": ("product_page", 5), "productgroup": ("product_page", 5),
    "collectionpage": ("category_page", 4), "offercatalog": ("category_page", 4),
    "service": ("service_page", 4), "localbusiness": ("service_page", 4), "professionalservice": ("service_page", 4),
    "article": ("blog_post", 4), "blogposting": ("blog_post", 4), "newsarticle": ("blog_post", 4),
    "techarticle": ("blog_post", 4), "howto": ("blog_post", 4), "recipe": ("blog_post", 4),
    "faqpage": ("blog_post", 1),
    "discussionforumposting": ("forum", 5), "qapage": ("forum", 5),
    "softwareapplication": ("tool", 4), "webapplication": ("tool", 4), "mobileapplication": ("tool", 4),
    "videoobject": ("video", 1),
}
SCHEMA_SUFFIX_VOTES = (("business", "service_page", 3), ("service", "service_page", 3))
SCHEMA_FORMATS = (("howto", "how_to"), ("recipe", "how_to"), ("newsarticle", "news"))
OG_VOTES = {"article": ("blog_post", 3), "product": ("product_page", 4), "og:product": ("product_page", 4)}
OG_VIDEO_PREFIX = "video"

# Arabic is written the way textutils.normalize_text leaves it (ة→ه, ى→ي, أ/إ→ا).
NUMBERED_HEADING = re.compile(r"^\d{1,2}\s+\S")
STEP_HEADING = re.compile(r"(?:^|\s)(?:الخطوه|خطوه|steps?)(?:\s|$)")
CTA_PHRASES = re.compile(
    r"احجز|اطلب الان|اطلب عرض|تواصل معنا|اتصل بنا|عرض سعر|استشاره مجانيه|واتساب"
    r"|\bbook (?:now|a call|an appointment)\b|\bget a quote\b|\brequest a quote\b|\bcontact us\b|\bcall us\b"
    r"|\bwhatsapp\b"
)
CART_PHRASES = re.compile(
    r"اضف الي السله|اضف للسله|اضافه الي السله|اشتري الان|\badd to (?:cart|bag|basket)\b|\bbuy now\b"
)
PRICE = re.compile(
    r"(?:\$|€|£)\s?\d|\d[\d.,]*\s?(?:ريال|جنيه|درهم|دينار|دولار|ر\.س|ج\.م|د\.إ|sar|egp|aed|usd|kwd|qar)(?!\w)", re.I)
CHARSET = re.compile(r"charset=([\w\-]+)", re.I)


@dataclass(frozen=True)
class Evidence:
    content_type: str | None  # None: the page says nothing decisive about its type
    content_format: str | None
    score: int
    reasons: tuple[str, ...]


def _is_public(url: str) -> bool:
    """http(s) only, and never a loopback/private address (a result page has no business there)."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ALLOWED_SCHEMES or not host or host == "localhost":
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (address.is_private or address.is_loopback or address.is_link_local or address.is_reserved)


class _PublicRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001 - stdlib signature
        if not _is_public(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(request: urllib.request.Request, timeout: float):  # noqa: ANN202 - stdlib response object
    return urllib.request.build_opener(_PublicRedirects).open(request, timeout=timeout)


def load_page(url: str, opener: Callable | None = None) -> str | None:
    """The page's HTML, or None when it cannot be read (blocked, not HTML, not a public http URL)."""
    if not _is_public(url):
        return None
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        with (opener or _open)(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            content_type = (response.headers.get("Content-Type") or "").lower()
            if content_type and "html" not in content_type:
                return None
            body = response.read(MAX_PAGE_BYTES)
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return None
    charset = CHARSET.search(content_type)
    try:
        return body.decode(charset.group(1) if charset else "utf-8", errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def _schema_types(blocks: list[str]) -> list[str]:
    found: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, dict):
            declared = node.get("@type")
            for name in declared if isinstance(declared, list) else [declared]:
                if isinstance(name, str) and name.strip():
                    found.add(name.strip().rsplit("/", 1)[-1].lower())
            for child in node.values():
                walk(child)

    for block in blocks:
        try:
            walk(json.loads(block))
        except (json.JSONDecodeError, RecursionError):
            continue
    return sorted(found)


def _heading_counts(headings: list[str]) -> tuple[int, int]:
    normalized = [normalize_text(text) for text in headings]
    numbered = sum(1 for text in normalized if NUMBERED_HEADING.search(text))
    steps = sum(1 for text in normalized if STEP_HEADING.search(text))
    return numbered, steps


def parse_html(html: str) -> dict:
    """Everything tier C looks at, taken from one page's HTML."""
    page = scan(html)
    numbered, steps = _heading_counts([text for level, text in page.headings if level >= 2])
    visible = normalize_text(page.text)
    fields = page.form_fields
    return {
        "source": "html",
        "schema_types": _schema_types(page.json_ld),
        "og_type": page.og_type,
        "headings": [[level, text] for level, text in page.headings[:MAX_HEADINGS_KEPT]],
        "numbered_headings": numbered, "step_headings": steps,
        "has_form": "textarea" in fields or "tel" in fields or {"email", "text"} <= fields,
        "has_price": bool(PRICE.search(page.text)),
        "has_cart": bool(CART_PHRASES.search(visible)),
        "cta_hits": len(CTA_PHRASES.findall(visible)),
        "has_article_tag": page.has_article_tag,
        "word_count": len(visible.split()),
    }


def from_content_parsing(item: dict) -> dict:
    """The same signals from a DataForSEO content-parsing item (headings and text only)."""
    found = pagecontent.headings(item)
    numbered, steps = _heading_counts([text for level, text in found if level != 1])
    return {
        "source": "dataforseo", "schema_types": [], "og_type": "",
        "headings": [[level, text] for level, text in found[:MAX_HEADINGS_KEPT]],
        "numbered_headings": numbered, "step_headings": steps, "has_form": False,
        "has_price": pagecontent.has_offers(item), "has_cart": False, "cta_hits": 0,
        "has_article_tag": False, "word_count": pagecontent.words(item),
    }


def _schema_vote(name: str) -> tuple[str, int] | None:
    if name in SCHEMA_VOTES:
        return SCHEMA_VOTES[name]
    for suffix, content_type, weight in SCHEMA_SUFFIX_VOTES:
        if name.endswith(suffix):
            return content_type, weight
    return None


def _votes(signals: dict) -> list[tuple[str, int, str]]:
    votes = []
    for name in signals.get("schema_types") or []:
        vote = _schema_vote(name)
        if vote:
            votes.append((vote[0], vote[1], f"schema {name}"))
    og_type = signals.get("og_type") or ""
    if og_type in OG_VOTES:
        votes.append((*OG_VOTES[og_type], f"og:type {og_type}"))
    elif og_type.startswith(OG_VIDEO_PREFIX):
        votes.append(("video", 3, f"og:type {og_type}"))
    if signals.get("has_cart"):
        votes.append(("product_page", 3, "add-to-cart button"))
    if signals.get("has_form"):
        votes.append(("service_page", 2, "contact form"))
        if (signals.get("cta_hits") or 0) >= MIN_CTA_HITS:
            votes.append(("service_page", 1, "calls to action"))
        if signals.get("has_price"):
            votes.append(("service_page", 1, "price next to a contact form"))
    if signals.get("has_article_tag") and (signals.get("word_count") or 0) >= LONG_ARTICLE_WORDS:
        votes.append(("blog_post", 2, "long text inside an <article> element"))
    return votes


def _structure_format(signals: dict) -> tuple[str, str] | None:
    """(format, reason) when the headings show steps or a numbered list of items."""
    steps, numbered = signals.get("step_headings") or 0, signals.get("numbered_headings") or 0
    if steps >= MIN_NUMBERED_HEADINGS:
        return "how_to", f"{steps} step headings"
    if numbered >= MIN_NUMBERED_HEADINGS:
        return "listicle", f"{numbered} numbered headings (list items)"
    return None


def evidence(signals: dict) -> Evidence:
    """Which page type (and article format) the page's own markup points to."""
    votes = _votes(signals)
    structure = _structure_format(signals)
    if structure:
        votes.append(("blog_post", 2, structure[1]))
    tally: Counter[str] = Counter()
    for content_type, weight, _ in votes:
        tally[content_type] += weight
    reasons = tuple(f"onpage: {reason}" for _, _, reason in votes)
    ranked = tally.most_common(2)
    if not ranked or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
        return Evidence(None, None, 0, reasons)
    schema_format = next((fmt for name, fmt in SCHEMA_FORMATS if name in (signals.get("schema_types") or [])), None)
    content_format = schema_format or (structure[0] if structure else None)
    return Evidence(ranked[0][0], content_format, ranked[0][1], reasons)


def _format_was_guessed(found: ResultClass) -> bool:
    return any(signal.startswith("format: ") for signal in found.signals)


def upgrade(found: ResultClass, signals: dict | None) -> ResultClass:
    """A weak or unknown label, replaced by what the page itself shows when that is decisive."""
    if not signals or found.evidence == EVIDENCE_STRONG:
        return found
    seen = evidence(signals)
    if seen.content_type is None or seen.score < STRONG_SCORE:
        return found
    content_format = None
    if seen.content_type in tx.TYPES_WITH_FORMATS:
        title_format = found.content_format if found.content_type == seen.content_type else None
        named_in_title = bool(title_format) and not _format_was_guessed(found)
        content_format = title_format if named_in_title else (seen.content_format or title_format or tx.DEFAULT_FORMAT)
    return ResultClass(seen.content_type, content_format, EVIDENCE_STRONG, (*found.signals, *seen.reasons))


def cached(fetcher: Fetcher, url: str) -> dict | None:
    return fetcher.page_signals(url)


def missing(fetcher: Fetcher, urls: list[str]) -> list[str]:
    return [url for url in dict.fromkeys(urls) if fetcher.page_signals(url) is None]


def _read(fetcher: Fetcher, url: str, loader: Callable[[str], str | None]) -> dict:
    html = loader(url)
    if html:
        return parse_html(html)
    parsed = fetcher.fetch_page(url)
    return from_content_parsing(parsed) if parsed else dict(UNREADABLE)


def collect(fetcher: Fetcher, urls: list[str], loader: Callable[[str], str | None] | None = None) -> dict[str, dict]:
    """Signals for every URL: from the cache, else from the page, else from content parsing."""
    load = loader or load_page
    todo = missing(fetcher, urls)
    if todo:
        with ThreadPoolExecutor(max_workers=max(1, min(FETCH_WORKERS, len(todo)))) as pool:
            fresh = list(pool.map(lambda url: _read(fetcher, url, load), todo))
        for url, signals in zip(todo, fresh, strict=True):
            fetcher.store_page_signals(url, signals)
    return {url: fetcher.page_signals(url) for url in dict.fromkeys(urls)}
