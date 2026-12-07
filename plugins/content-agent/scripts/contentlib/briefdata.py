"""The research behind a brief (plan §4-E): SERP, the pages that rank, and what they share.

`build` collects everything a person (or the seo-researcher agent) needs to write the brief and
`briefs/<id>.data.json` keeps it. The analysis functions are pure: pages in, plain dicts out.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from statistics import median, quantiles

from contentlib import brief_recheck, costs, mapio, onpage, pagecontent, validate
from contentlib.config import HEADING_MIN_PAGES
from contentlib.errors import UserFixableError
from contentlib.fetcher import Fetcher
from contentlib.formats import FormatSpec, format_id_for_page, has_no_template, load_format
from contentlib.htmlscan import scan
from contentlib.niche import Niche
from contentlib.store import now_iso, write_json, write_text
from contentlib.textutils import (
    STOPWORDS,
    content_tokens,
    normalize_text,
    similarity,
    stem,
    tokens,
    word_count,
)

BRIEFABLE_STATUSES = ("planned", "needs_rewrite", "briefed")
HEADING_LEVELS = (2, 3)
HEADING_SIMILARITY = 0.6  # two headings are "the same" when this share of their stems overlap
QUESTION_DUPLICATE_SIMILARITY = 0.8
MIN_MATCHING_PAGES = 2  # fewer same-type results than this and the next results fill the list
LENGTH_OUTLIER_IQR = 1.5  # pages outside [Q1 - 1.5 IQR, Q3 + 1.5 IQR] are dropped from the length target
LENGTH_MIN_PAGES_FOR_OUTLIERS = 4  # below this, quartiles say nothing: keep every page
LENGTH_HIGH_FACTOR = 1.3  # the ceiling is at least this multiple of the median
LENGTH_STEP = 50
TERM_MIN_PAGES = 2
TERM_MIN_CHARS = 3
TERM_MAX_WORDS = 3
TERMS_LIMIT = 60
HEADING_QUESTIONS_LIMIT = 20
SNIPPET_SHAPES = ("paragraph", "list", "table")

# Headings that are page furniture, not content. Written in normalized Arabic (see textutils).
BOILERPLATE_HEADINGS = (
    "التعليقات", "تعليقات", "اترك تعليقا", "اترك ردا", "اضف تعليقا", "اضف تعليق", "اكتب تعليقا",
    "مقالات ذات صله", "مقالات مشابهه", "مقالات ذات علاقه", "مواضيع ذات صله", "اقرا ايضا", "قد يعجبك ايضا",
    "شارك المقال", "شارك", "شاركنا رايك", "شارك هذا المقال", "تابعنا", "فهرس المحتويات", "جدول المحتويات",
    "محتويات المقال", "نبذه عن الكاتب", "عن الكاتب", "اشترك في النشره البريديه", "روابط سريعه",
    "comments", "comment", "leave a reply", "leave a comment", "related posts", "related articles",
    "related", "share", "share this", "share this post", "table of contents", "contents",
    "you may also like", "recent posts", "about the author", "follow us", "newsletter",
)
INTERROGATIVES_AR = ("هل", "ما", "ماذا", "كيف", "لماذا", "متي", "اين", "كم", "من")
INTERROGATIVES_EN = ("what", "how", "why", "when", "where", "which", "can", "does", "is", "who", "are", "do")
_QUESTION_MARKS = ("?", "؟")
_AMBIGUOUS_OPENERS = ("من",)  # also a preposition, so only a question mark makes it one


@dataclass(frozen=True)
class ReadPage:
    position: int
    url: str
    title: str
    source: str  # content_parsing | direct
    headings: tuple[tuple[int, str], ...]
    text: str

    @property
    def words(self) -> int:
        return word_count(self.text)


# ------------------------------------------------------------------ selection

def select_pages(results: list[dict], planned_type: str, top: int) -> list[dict]:
    """The SERP results worth reading: the planned type first (in SERP order), the rest as filler."""
    usable = sorted((r for r in results if r.get("url")), key=lambda r: r["position"])
    same = [r for r in usable if r.get("content_type") == planned_type]
    if len(same) >= MIN_MATCHING_PAGES:
        return same[:top]
    filler = [r for r in usable if r not in same]
    return sorted([*same, *filler[: max(0, top - len(same))]], key=lambda r: r["position"])


# ------------------------------------------------------------------ length

def _round_to_step(value: float) -> int:
    return int(round(value / LENGTH_STEP)) * LENGTH_STEP


def _without_outliers(counts: list[int]) -> list[int]:
    if len(counts) < LENGTH_MIN_PAGES_FOR_OUTLIERS:
        return counts
    q1, _, q3 = quantiles(counts, n=4, method="inclusive")
    spread = (q3 - q1) * LENGTH_OUTLIER_IQR
    return [count for count in counts if q1 - spread <= count <= q3 + spread]


def length_stats(word_counts: list[int]) -> dict:
    """The length target: the median of the pages (outliers dropped) is the floor, the ceiling follows p75.

    `pages`, `min`, `max` and `median` describe the set after outliers are dropped (`outliers_removed` counts them).
    """
    all_counts = sorted(count for count in word_counts if count > 0)
    if not all_counts:
        return {"pages": 0, "median": None, "min": None, "max": None, "p75": None, "outliers_removed": 0,
                "suggested": None}
    counts = _without_outliers(all_counts)
    middle = int(median(counts))
    p75 = int(quantiles(counts, n=4, method="inclusive")[2]) if len(counts) > 1 else counts[0]
    low = max(1, _round_to_step(middle))
    high = max(low + LENGTH_STEP, _round_to_step(max(p75, middle * LENGTH_HIGH_FACTOR)))
    return {"pages": len(counts), "median": middle, "min": counts[0], "max": counts[-1], "p75": p75,
            "outliers_removed": len(all_counts) - len(counts), "suggested": {"min_words": low, "max_words": high}}


# ------------------------------------------------------------------ headings

def is_boilerplate(heading: str) -> bool:
    text = normalize_text(heading)
    return any(text == entry or text.startswith(entry + " ") for entry in BOILERPLATE_HEADINGS)


def _page_headings(page: ReadPage) -> list[tuple[int, str]]:
    seen: set[str] = set()
    found = []
    for level, text in page.headings:
        key = normalize_text(text)
        if level in HEADING_LEVELS and key and key not in seen and not is_boilerplate(text) and content_tokens(text):
            seen.add(key)
            found.append((level, text))
    return found


def _cluster(entries: list[tuple[int, int, str]]) -> list[dict]:
    """Group (page_index, level, text) entries whose texts are similar; the first text leads."""
    clusters: list[dict] = []
    for page_index, level, text in entries:
        home = next((c for c in clusters if similarity(c["lead"], text) >= HEADING_SIMILARITY), None)
        if home is None:
            home = {"lead": text, "members": []}
            clusters.append(home)
        home["members"].append((page_index, level, text))
    return clusters


def _summarize(cluster: dict) -> dict:
    texts = Counter(text for _, _, text in cluster["members"])
    levels = Counter(level for _, level, _ in cluster["members"])
    best = max(texts, key=lambda t: (texts[t], -list(texts).index(t)))
    return {"text": best, "level": levels.most_common(1)[0][0],
            "pages": len({index for index, _, _ in cluster["members"]}),
            "variants": [text for text in texts if text != best]}


def common_headings(pages: list[ReadPage]) -> list[dict]:
    """H2/H3 headings shared by at least HEADING_MIN_PAGES pages, most shared first."""
    entries = [(index, level, text) for index, page in enumerate(pages) for level, text in _page_headings(page)]
    found = [_summarize(c) for c in _cluster(entries)]
    shared = [item for item in found if item["pages"] >= HEADING_MIN_PAGES]
    return sorted(shared, key=lambda item: -item["pages"])  # stable: first seen wins ties


# ------------------------------------------------------------------ terms

def _runs(page_tokens: list[str]) -> list[list[str]]:
    """Maximal runs of consecutive content words (a stopword, short word or number ends a run)."""
    runs: list[list[str]] = [[]]
    for token in page_tokens:
        usable = token not in STOPWORDS and len(token) >= TERM_MIN_CHARS and not token.isdigit()
        if usable:
            runs[-1].append(token)
        elif runs[-1]:
            runs.append([])
    return [run for run in runs if run]


def _ngrams(run: list[str], size: int) -> list[tuple[str, ...]]:
    return [tuple(run[i:i + size]) for i in range(len(run) - size + 1)]


def _drop_covered(stats: dict[tuple, dict]) -> dict[tuple, dict]:
    """A shorter term is dropped when it only ever appears inside one longer term."""
    covered: set[tuple] = set()
    for key, entry in stats.items():
        if len(key) < 2:
            continue
        for part in (key[:-1], key[1:]):
            if part in stats and stats[part]["count"] == entry["count"]:
                covered.add(part)
    return {key: entry for key, entry in stats.items() if key not in covered}


def _count_grams(stats: dict[tuple, dict], run: list[str], index: int, keyword_stems: set[str]) -> None:
    """Add every 1-3 word gram of one run of content words to `stats` (document-frequency counts)."""
    grams = (gram for size in range(1, TERM_MAX_WORDS + 1) for gram in _ngrams(run, size))
    for gram in grams:
        key = tuple(stem(t) for t in gram)
        if keyword_stems & set(key):
            continue
        entry = stats.setdefault(key, {"count": 0, "pages": set(), "surface": Counter()})
        entry["count"] += 1
        entry["pages"].add(index)
        entry["surface"][" ".join(gram)] += 1


def term_candidates(pages: list[ReadPage], main_keyword: str) -> list[dict]:
    """Words and 2-3 word phrases used by at least TERM_MIN_PAGES pages (document frequency)."""
    keyword_stems = {stem(t) for t in tokens(main_keyword)}
    stats: dict[tuple, dict] = {}
    for index, page in enumerate(pages):
        for run in _runs(tokens(page.text)):
            _count_grams(stats, run, index, keyword_stems)
    stats = {k: v for k, v in stats.items() if len(v["pages"]) >= TERM_MIN_PAGES}
    found = [{"term": entry["surface"].most_common(1)[0][0], "pages": len(entry["pages"]), "count": entry["count"]}
             for entry in _drop_covered(stats).values()]
    return sorted(found, key=lambda item: (-item["pages"], -item["count"], item["term"]))[:TERMS_LIMIT]


# ------------------------------------------------------------------ questions

def is_question(text: str) -> bool:
    marked = any(mark in (text or "") for mark in _QUESTION_MARKS)
    words = tokens(text)
    if not words:
        return False
    first = words[0]
    if first in _AMBIGUOUS_OPENERS:
        return marked
    return first in INTERROGATIVES_AR or first in INTERROGATIVES_EN


def _pages_asking(text: str, pages: list[ReadPage]) -> int:
    return sum(1 for page in pages if any(similarity(text, h) >= HEADING_SIMILARITY for _, h in page.headings))


def _heading_questions(pages: list[ReadPage]) -> list[dict]:
    entries = [(i, level, text) for i, page in enumerate(pages) for level, text in _page_headings(page)
               if is_question(text)]
    found = sorted((_summarize(c) for c in _cluster(entries)), key=lambda item: -item["pages"])
    return found[:HEADING_QUESTIONS_LIMIT]


def question_candidates(paa: list[str], related: list[str], pages: list[ReadPage]) -> list[dict]:
    """PAA, related searches that are questions and question-like headings, without duplicates."""
    candidates = [(text, "paa") for text in paa] + [(text, "related") for text in related if is_question(text)]
    candidates += [(item["text"], "heading") for item in _heading_questions(pages)]
    kept: list[dict] = []
    for text, source in candidates:
        if any(similarity(text, other["text"]) >= QUESTION_DUPLICATE_SIMILARITY for other in kept):
            continue
        kept.append({"text": text, "source": source, "pages": _pages_asking(text, pages)})
    return kept


# ------------------------------------------------------------------ snippet

def snippet_target(serp_shape: str | None, format_target: str) -> dict:
    if serp_shape in SNIPPET_SHAPES:
        return {"target": serp_shape, "source": "serp"}
    return {"target": format_target, "source": "format"}


# ------------------------------------------------------------------ reading pages

def _from_parsing(result: dict, item: dict) -> ReadPage | None:
    heads = tuple(pagecontent.headings(item))
    text = " ".join(pagecontent.text_blocks(item))
    if not heads and not text.strip():
        return None
    return ReadPage(result["position"], result["url"], result.get("title", ""), "content_parsing", heads, text)


def _from_html(result: dict, html: str) -> ReadPage | None:
    page = scan(html)
    if not page.headings and not page.text.strip():
        return None
    return ReadPage(result["position"], result["url"], result.get("title", ""), "direct",
                    tuple(page.headings), page.text)


def read_page(fetcher: Fetcher, result: dict, loader: Callable[[str], str | None]) -> ReadPage | None:
    """Content parsing first (cached, paid); a direct read when that gives nothing."""
    parsed = fetcher.fetch_page(result["url"])
    found = _from_parsing(result, parsed) if parsed else None
    if found is None:
        html = loader(result["url"])
        found = _from_html(result, html) if html else None
    return found


def read_pages(fetcher: Fetcher, chosen: list[dict],
               loader: Callable[[str], str | None] | None = None) -> tuple[list[ReadPage], list[str]]:
    load = loader or onpage.load_page
    pages, warnings = [], []
    for result in chosen:
        found = read_page(fetcher, result, load)
        if found is None:
            warnings.append(f"could not read {result['url']} (position {result['position']}); it is left out")
        else:
            pages.append(found)
    return pages, warnings


# ------------------------------------------------------------------ build

def _live_page_requests(fetcher: Fetcher, page: dict) -> int:
    """1 when the live page to rewrite is not cached yet (a cached read costs nothing), else 0."""
    from contentlib import currentpage  # late: currentpage -> answer_first -> briefdata

    url = currentpage.live_url(page)
    return len(fetcher.missing_pages([url])) if url else 0


def _plan(niche: Niche, fetcher: Fetcher, page: dict, serp_refresh: bool) -> tuple[costs.CostPlan, dict | None]:
    """The estimate for this run, and the classified SERP when it was already cached (free)."""
    keyword = page["main_keyword"]
    top = niche.thresholds.brief_top_pages
    serps = costs.estimate_serps(len(fetcher.missing_serps([keyword], serp_refresh)))
    record = None
    pages = costs.estimate_pages(top)
    if not serp_refresh and fetcher.serp_entry(keyword) is not None:
        record = validate.classify_keyword(niche, fetcher, keyword, False)
        urls = [r["url"] for r in select_pages(record["results"], page["classification"]["content_type"], top)]
        pages = costs.estimate_pages(len(fetcher.missing_pages(urls)))
    pages = costs.estimate_pages(pages.requests + _live_page_requests(fetcher, page))
    plan = costs.CostPlan(serps.requests + pages.requests, round(serps.usd + pages.usd, 4),
                          f"{serps.detail}, {pages.detail}")
    return plan, record


def _format_summary(spec: FormatSpec) -> dict:
    def checks(items: tuple) -> list[dict]:
        return [{"type": c.type, **c.params} for c in items]

    return {"id": spec.id, "label": spec.label, "snippet_target": spec.snippet_target,
            "sections": [{"id": s.id, "label": s.label, "required": s.required, "placement": s.placement,
                          "checks": checks(s.checks)} for s in spec.sections],
            "document_checks": checks(spec.document_checks), "body": spec.body}


def _link_row(page: dict) -> dict:
    return {"id": page["id"], "main_keyword": page["main_keyword"], "status": page["status"],
            "url": page.get("url")}


def _links(data: dict, page: dict, enabled: bool = True) -> dict:
    if not enabled:
        return {"links_to": [], "linked_from": [], "enabled": False}
    by_id = {p["id"]: p for _, _, p in mapio.iter_pages(data)}
    return {"links_to": [_link_row(by_id[t]) for t in page["links_to"] if t in by_id],
            "linked_from": [_link_row(p) for p in by_id.values() if page["id"] in p["links_to"]]}


def _snippet_facts(record: dict) -> dict:
    """Who owns the featured snippet, its shape and text, and whether an AI Overview shows. Records
    stored before these facts were kept have no `snippet`: owner and text are then None."""
    found, stored = record["classification"], record.get("snippet") or {}
    shape = found["featured_snippet"] or None
    return {"owner": stored.get("owner") or None, "shape": shape, "text": stored.get("text") or None,
            "ai_overview": "ai_overview" in found["serp_features"]}


def _serp_section(record: dict) -> dict:
    found = record["classification"]
    return {"keyword": record["keyword"], "features": found["serp_features"],
            "featured_snippet": found["featured_snippet"], "paa": record["paa"], "related": record["related"],
            "results": record["results"], "snippet": _snippet_facts(record)}


def _page_summary(page: ReadPage) -> dict:
    return {"position": page.position, "url": page.url, "title": page.title, "source": page.source,
            "words": page.words, "headings": [{"level": lv, "text": tx} for lv, tx in page.headings
                                              if lv in HEADING_LEVELS]}


def build(niche: Niche, fetcher: Fetcher, page_id: str, approve_cost: bool = False, refresh: bool = False,
          loader: Callable[[str], str | None] | None = None, today: str | None = None) -> dict:
    """Research one page, update the map's classification date when it is safe, and return data.json."""
    return _research(niche, fetcher, page_id, approve_cost, refresh, loader, today)[0]


def _research(niche: Niche, fetcher: Fetcher, page_id: str, approve_cost: bool, refresh: bool,
              loader: Callable[[str], str | None] | None, today: str | None) -> tuple[dict, str | None]:
    """data.json, and the live page's Markdown when the page is one to be rewritten (and could be read)."""
    map_data = mapio.load_map(niche.paths.topical_map)
    page = mapio.find_page(map_data, page_id)
    if page is None:
        raise UserFixableError(f"Page '{page_id}' is not in the topical map. See `content-agent map show`.")
    if page["status"] not in BRIEFABLE_STATUSES:
        raise UserFixableError(f"Page '{page_id}' is {page['status']}; a brief needs a page that is "
                               f"{', '.join(BRIEFABLE_STATUSES)}. Move it with `content-agent map set-status`.")
    reason = brief_recheck.recheck_reason(page, refresh, niche.thresholds.classification_max_age_days,
                                          today)
    serp_refresh = reason in (brief_recheck.REASON_REFRESH, brief_recheck.REASON_STALE)
    spec = load_format(niche, format_id_for_page(niche, page))
    plan, record = _plan(niche, fetcher, page, serp_refresh)
    costs.ensure_approved(plan, approve_cost, niche.thresholds.approval_request_threshold)
    record = record or validate.classify_keyword(niche, fetcher, page["main_keyword"], serp_refresh)
    if record["fetch_error"]:
        raise UserFixableError(f"The SERP for '{page['main_keyword']}' could not be fetched "
                               f"({record['fetch_error']}). Fix the cause and rerun.")
    check = brief_recheck.classification_check(page, record, reason)
    check = brief_recheck.apply_fresh_classification(niche, map_data, page_id, record, check, today)
    chosen = select_pages(record["results"], page["classification"]["content_type"],
                          niche.thresholds.brief_top_pages)
    pages, warnings = read_pages(fetcher, chosen, loader)
    if not record["results"]:
        warnings.append("the SERP returned no organic results; the analysis below is empty")
    data = _assemble(niche, map_data, page, spec, record, check, pages,
                     [*warnings, *template_warnings(niche, page)])
    live = _live_page(fetcher, page, data)
    extra, current_text, notes = live
    warnings = list(dict.fromkeys([*data["warnings"], *notes, *fetcher.warnings]))
    return {**data, **extra, "warnings": warnings}, current_text


def _live_page(fetcher: Fetcher, page: dict, data: dict) -> tuple[dict, str | None, list[str]]:
    """({"current_page": ...} or {}, its Markdown, warnings) for a page that exists live."""
    from contentlib import currentpage  # late: currentpage -> answer_first -> briefdata

    url = currentpage.live_url(page)
    if not url:
        return {}, None, []
    found = currentpage.read(fetcher, page, data["length"]["median"])
    if found is None:
        return {}, None, [f"could not read the live page {url}; the brief has no current_page, "
                          "rewrite it from the page itself"]
    return {"current_page": found[0]}, found[1], []


def template_warnings(niche: Niche, page: dict) -> list[str]:
    """A money page whose URL matches no `page_templates` prefix is written without a fixed section list."""
    if not has_no_template(niche, page):
        return []
    return ["no_template: this money page's URL matches no page_templates prefix in niche.md, so nothing fixes its "
            "sections. Capture one: content-agent template capture <url-of-a-page-to-copy> --name <name>, then "
            "map its URL prefix in page_templates"]


def _assemble(niche: Niche, map_data: dict, page: dict, spec: FormatSpec, record: dict, check: dict,
              pages: list[ReadPage], warnings: list[str]) -> dict:
    keys = ("position", "url", "title", "content_type", "content_format")
    return {
        "page_id": page["id"], "generated_at": now_iso(), "main_keyword": page["main_keyword"],
        "secondary_keywords": page["secondary_keywords"], "search_volume": page.get("search_volume"),
        "keyword_difficulty": page.get("keyword_difficulty"), "classification": page["classification"],
        "classification_check": check, "format": _format_summary(spec), "serp": _serp_section(record),
        "serp_references": [{k: r.get(k) for k in keys} for r in record["results"]],
        "pages_read": [_page_summary(p) for p in pages],
        "length": length_stats([p.words for p in pages]), "common_headings": common_headings(pages),
        "terms": term_candidates(pages, page["main_keyword"]),
        "questions": question_candidates(record["paa"], record["related"], pages),
        "snippet_target": snippet_target(record["classification"]["featured_snippet"], spec.snippet_target),
        "links": _links(map_data, page, niche.internal_links), "niche_sections": dict(niche.sections),
        "warnings": list(dict.fromkeys(warnings)),
    }


def run(niche: Niche, fetcher: Fetcher, page_id: str, approve_cost: bool = False, refresh: bool = False,
        loader: Callable[[str], str | None] | None = None, today: str | None = None) -> dict:
    """`build`, then write briefs/<id>.data.json."""
    data, current_text = _research(niche, fetcher, page_id, approve_cost, refresh, loader, today)
    write_json(niche.paths.brief_data(page_id), data)
    if current_text is not None:
        write_text(niche.paths.brief_current(page_id), current_text)
    return data
