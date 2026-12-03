"""Content gap, site level (plan §4-D): keywords the competitors in niche.md rank for and the map lacks.

The candidates take the same road as the team's keywords (SERP, classification, grouping). The pages
already in the map act as anchors: a candidate that shares a page's SERP and page type is suggested as
a merge into that page, everything else is a new page proposal. A person approves decisions/gap.csv;
`gap_promote.promote` then adds the new pages to the map as `proposed`.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from contentlib import config, costs, decisions, mapio, validate
from contentlib.errors import UserFixableError
from contentlib.fetcher import Fetcher
from contentlib.maprows import cell, map_csv_path, split_cell
from contentlib.niche import Niche
from contentlib.serp_parse import parse_serp
from contentlib.store import now_iso, read_csv, read_json
from contentlib.textutils import normalize_text, normalize_url, similarity
from contentlib.validate_report import Target

INPUT_TYPE = "gap"
DISMISSED_FILE = "dismissed.json"
LIST_SEPARATOR = "; "
MAX_LIMIT_PER_COMPETITOR = 1000  # the most the Labs endpoints return in one request
PLACEMENT_MIN_SHARED_URLS = 2  # a candidate is placed next to a page it shares this many results with
PLACEMENT_MIN_SIMILARITY = 0.5  # ...or, failing that, half of its meaningful words

GAP = Target(
    "gap", "تقرير فجوة المحتوى (Content Gap)", "gap.md", "gap-classification.md", suggestions=False,
    extra_columns=tuple(decisions.GAP_EXTRA_COLUMNS), editable_extra=("pillar_id", "cluster_id"),
    review_steps=(
        "كل صف قراره صفحة جديدة (`keep` / `separate page` / `different page type`) لازم يتحدد مكانه في الخريطة: "
        "`pillar_id` لبيلر موجود، و`cluster_id` لكلاستر في نفس البيلر أو اسم كلاستر جديد (حروف إنجليزي صغيرة "
        "وأرقام وشرطات). السكريبت بيقترح المكان لما يلاقي صفحة قريبة، والفاضي مستني اختيارك.",
        "`merge → <كلمة>` ممكن تشاور على صفحة موجودة في الخريطة (بكلمتها الرئيسية) أو على كلمة تانية في نفس الملف.",
    ),
    after_approval=(
        "بعد الموافقة: `content-agent gap promote --by \"اسمك\"` — الصفحات الجديدة تدخل الخريطة بحالة `proposed` "
        "وتتضاف لـ `decisions/map.csv`. راجِع الخريطة ووافق عليها (`approve map`) ثم `content-agent map build` "
        "عشان تبقى `planned`.",
    ),
    command="gap", run_action="fetch",
)


@dataclass(frozen=True)
class Candidate:
    keyword: str
    search_volume: int | None
    keyword_difficulty: int | None
    intent: str | None
    competitors: tuple[str, ...]
    best_rank: int | None


def _whole(value: object) -> int | None:
    """A number from the API as an int; anything else (missing, text) as None."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return int(value)


def _with_row(seen: Candidate | None, keyword: str, competitor: str, row: dict) -> Candidate:
    volume, rank = _whole(row.get("search_volume")), _whole(row.get("rank"))
    difficulty, intent = _whole(row.get("keyword_difficulty")), row.get("intent") or None
    if seen is None:
        return Candidate(keyword, volume, difficulty, intent, (competitor,), rank)
    volumes = [v for v in (seen.search_volume, volume) if v is not None]
    ranks = [r for r in (seen.best_rank, rank) if r is not None]
    return Candidate(
        seen.keyword, max(volumes, default=None),
        seen.keyword_difficulty if seen.keyword_difficulty is not None else difficulty, seen.intent or intent,
        seen.competitors if competitor in seen.competitors else (*seen.competitors, competitor),
        min(ranks, default=None),
    )


def _merged(rows_by_competitor: dict[str, list[dict]]) -> list[Candidate]:
    """One candidate per keyword: who ranks for it, their best rank, the highest volume reported."""
    found: dict[str, Candidate] = {}
    for competitor, rows in rows_by_competitor.items():
        for row in rows:
            keyword = " ".join(str(row.get("keyword") or "").split())
            key = normalize_text(keyword)
            if key:
                found[key] = _with_row(found.get(key), keyword, competitor, row)
    return list(found.values())


def _left_out(candidate: Candidate, known: set[str], brands: list[str], min_volume: int) -> str | None:
    """Why a candidate is not worth a SERP request, or None when it is."""
    key = normalize_text(candidate.keyword)
    if key in known:
        return "already_covered"
    if any(f" {brand} " in f" {key} " for brand in brands):
        return "brand"
    if candidate.search_volume is not None and candidate.search_volume < min_volume:
        return "low_volume"
    return None


def select(niche: Niche, rows_by_competitor: dict[str, list[dict]], known: set[str]) -> tuple[list[Candidate], dict]:
    """The candidates to validate, strongest first, and how many were left out and why."""
    brands = sorted({normalize_text(term) for term in niche.brand_terms} - {""})
    counts = {"competitor_keywords": 0, "already_covered": 0, "brand": 0, "low_volume": 0, "over_cap": 0}
    kept = []
    for candidate in _merged(rows_by_competitor):
        counts["competitor_keywords"] += 1
        reason = _left_out(candidate, known, brands, niche.thresholds.min_search_volume)
        if reason is None:
            kept.append(candidate)
        else:
            counts[reason] += 1
    kept.sort(key=lambda c: (-len(c.competitors), -(c.search_volume or 0), c.keyword))
    cap = config.GAP_MAX_PROPOSALS
    return kept[:cap], {**counts, "over_cap": max(len(kept) - cap, 0)}


def dismissed_path(niche: Niche) -> Path:
    return niche.paths.runs / GAP.gate / DISMISSED_FILE


def dismissed(niche: Niche) -> list[str]:
    """Gap keywords a person already dropped or marked as not a fit (they are not proposed again)."""
    stored = read_json(dismissed_path(niche), default=[])
    return [str(keyword) for keyword in stored] if isinstance(stored, list) else []


def known_keywords(niche: Niche, data: dict) -> set[str]:
    """Normalized keywords the team already decided on: the map, the map file (kept or dropped rows),
    the input file, the validation run and the dismissed gap keywords."""
    known: set[str] = set()
    for _, _, page in mapio.iter_pages(data):
        known.update(normalize_text(keyword) for keyword in (page["main_keyword"], *page["secondary_keywords"]))
    for row in read_csv(map_csv_path(niche)):
        known.update(normalize_text(keyword) for keyword in (cell(row, "main_keyword"),
                                                             *split_cell(row.get("secondary_keywords"))))
    known.update(normalize_text(row.get("keyword") or "") for row in read_csv(niche.paths.keywords_input))
    validation = read_json(validate.state_path(niche), default={})
    records = validation.get("records") if isinstance(validation, dict) else None
    known.update(normalize_text(record.get("keyword") or "") for record in records or [])
    known.update(normalize_text(keyword) for keyword in dismissed(niche))
    return known - {""}


def _page_keywords(data: dict) -> list[str]:
    return [page["main_keyword"] for _, _, page in mapio.iter_pages(data)]


def _anchors(data: dict, entries: dict[str, dict]) -> list[dict]:
    """Every page of the map with the top 10 of its main keyword: what a candidate is compared to."""
    anchors = []
    for pillar, cluster, page in mapio.iter_pages(data):
        keyword, info = page["main_keyword"], page["classification"]
        snapshot = parse_serp((entries.get(keyword) or {}).get("result"), keyword)
        anchors.append({
            "keyword": keyword, "page_id": page["id"], "pillar_id": pillar["id"], "cluster_id": cluster["id"],
            "search_volume": page.get("search_volume"), "content_type": info["content_type"],
            "content_format": info["content_format"],
            "urls": [result.url for result in snapshot.organic if result.url],
        })
    return anchors


def _place(keyword: str, urls: frozenset[str], anchors: list[tuple[dict, frozenset[str]]]) -> tuple[str, str]:
    """(pillar_id, cluster_id) of the closest existing page: by shared results, else by shared words."""
    best, best_score = None, (0, 0.0, 0)
    for anchor, anchor_urls in anchors:
        shared = len(urls & anchor_urls)
        shared = shared if shared >= PLACEMENT_MIN_SHARED_URLS else 0
        close = similarity(keyword, anchor["keyword"])
        if not shared and close < PLACEMENT_MIN_SIMILARITY:
            continue
        score = (shared, close, anchor.get("search_volume") or 0)
        if score > best_score:
            best, best_score = anchor, score
    return (best["pillar_id"], best["cluster_id"]) if best else ("", "")


def _records(niche: Niche, fetcher: Fetcher, found: list[Candidate], entries: dict[str, dict],
             errors: dict[str, str], anchors: list[dict]) -> list[dict]:
    """A validation record per candidate, plus who ranks for it and where it would go in the map."""
    with_urls = [(anchor, frozenset(normalize_url(url) for url in anchor["urls"])) for anchor in anchors]
    records = []
    for candidate in found:
        metrics = {"search_volume": candidate.search_volume, "keyword_difficulty": candidate.keyword_difficulty,
                   "intent": candidate.intent, "source": "labs"}
        record = validate.build_record(
            niche, validate.InputKeyword(candidate.keyword, INPUT_TYPE), metrics, entries.get(candidate.keyword),
            errors.get(candidate.keyword), fetcher.page_signals)
        urls = frozenset(normalize_url(row["url"]) for row in record["results"] if row.get("url"))
        pillar_id, cluster_id = _place(candidate.keyword, urls, with_urls)
        records.append({**record, "extra": {
            "competitors": LIST_SEPARATOR.join(candidate.competitors), "best_rank": candidate.best_rank,
            "pillar_id": pillar_id, "cluster_id": cluster_id}})
    return records


def _cost_plan(niche: Niche, fetcher: Fetcher, limit: int, data: dict, known: set[str],
               refresh: bool) -> costs.CostPlan:
    """What a run would buy: exact once the competitors' keywords are cached, an upper bound before."""
    competitors, pages = list(niche.competitors), _page_keywords(data)
    new_gaps = fetcher.missing_gaps(competitors, limit, refresh)
    if new_gaps:
        candidates = min(config.GAP_MAX_PROPOSALS, len(competitors) * limit)
        new_serps = candidates + len(fetcher.missing_serps(pages, refresh))
    else:
        found, _ = select(niche, {c: fetcher.fetch_gap(c, limit) for c in competitors}, known)
        new_serps = len(fetcher.missing_serps([*(c.keyword for c in found), *pages], refresh))
    gaps, serps = costs.estimate_gap(len(new_gaps), limit), costs.estimate_serps(new_serps)
    bound = "up to " if new_gaps else ""
    detail = f"{gaps.detail}; {bound}{new_serps} SERPs (the candidates and the map's pages)"
    return costs.CostPlan(gaps.requests + serps.requests, round(gaps.usd + serps.usd, 4), detail)


def _notes(competitors: list[str], counts: dict) -> list[str]:
    """Extra header lines of the report: who was compared and what was left out."""
    return [
        f"المنافسين: {', '.join(competitors)}",
        f"كلمات المنافسين اللي الموقع مش ظاهر فيها: {counts['competitor_keywords']} — اتستبعد منها "
        f"{counts['already_covered']} متغطية أو اتقرر فيها قبل كده · {counts['brand']} فيها اسم براند · "
        f"{counts['low_volume']} حجم بحثها قليل · {counts['over_cap']} فوق حد الـ {config.GAP_MAX_PROPOSALS} "
        "كلمة في التشغيل الواحد (هتظهر في التشغيل الجاي)",
    ]


def _checked_limit(niche: Niche, limit: int | None) -> int:
    if not niche.competitors:
        raise UserFixableError(
            "niche.md lists no competitors. Add 3-5 competitor domains under `competitors:` and run again.")
    chosen = config.GAP_LIMIT_PER_COMPETITOR if limit is None else limit
    if not 1 <= chosen <= MAX_LIMIT_PER_COMPETITOR:
        raise UserFixableError(f"--limit must be between 1 and {MAX_LIMIT_PER_COMPETITOR}, got {chosen}")
    return chosen


def estimate(niche: Niche, fetcher: Fetcher, refresh: bool = False, limit: int | None = None) -> costs.CostPlan:
    """What a run would request and cost (nothing is bought)."""
    data = mapio.load_map(niche.paths.topical_map)
    per_competitor = _checked_limit(niche, limit)
    return _cost_plan(niche, fetcher, per_competitor, data, known_keywords(niche, data), refresh)


def fetch(niche: Niche, fetcher: Fetcher, approve_cost: bool = False, refresh: bool = False,
          limit: int | None = None) -> dict:
    """Find the gap, validate the candidates against the map, write gap.csv and the reports."""
    data = mapio.load_map(niche.paths.topical_map)
    per_competitor = _checked_limit(niche, limit)
    known = known_keywords(niche, data)
    plan = _cost_plan(niche, fetcher, per_competitor, data, known, refresh)
    costs.ensure_approved(plan, approve_cost, niche.thresholds.approval_request_threshold)
    competitors = list(niche.competitors)
    found, counts = select(niche, {c: fetcher.fetch_gap(c, per_competitor, refresh) for c in competitors}, known)
    entries, errors = fetcher.fetch_serps([*(c.keyword for c in found), *_page_keywords(data)], refresh)
    anchors = _anchors(data, entries)
    records = _records(niche, fetcher, found, entries, errors, anchors)
    state = {
        "generated_at": now_iso(), "gate": GAP.gate, "location_code": niche.location_code,
        "language_code": niche.language_code, "device": niche.device,
        "estimate": {"requests": plan.requests, "usd": plan.usd, "detail": plan.detail},
        "errors": errors, "warnings": list(fetcher.warnings), "competitors": competitors, "found": counts,
        "notes": _notes(competitors, counts), "anchors": anchors,
        "records": validate.finalize(niche, records, validate.load_overrides(niche, GAP), anchors),
    }
    return validate.save_state(niche, GAP, state)
