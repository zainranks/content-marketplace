"""Keyword validation end to end (plan §4-B): volume → SERP → classification → grouping →
fit → suggested decision.

State lives in `runs/<gate>/records.json`; every record is self-sufficient (it keeps its
labelled top 10), so reports can be rebuilt and classifications overridden without paying
for the SERP again.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from contentlib import candidates, costs, decisions, group, onpage
from contentlib import taxonomy as tx
from contentlib.classify import EVIDENCE_STRONG, ResultClass, classify_result
from contentlib.decide import CLEAR, MIXED, MIXED_TWO, NO_SERP, UNCERTAIN, decide
from contentlib.errors import UserFixableError
from contentlib.fetcher import Fetcher
from contentlib.niche import Niche
from contentlib.serp_parse import OrganicResult, Snapshot, parse_serp
from contentlib.store import now_iso, read_csv, read_json, write_csv, write_json
from contentlib.textutils import normalize_text, normalize_url
from contentlib.validate_report import SUGGESTIONS_FILE, VALIDATION, Target, write_outputs

INPUT_TYPES = ("main", "secondary")
INPUT_COLUMNS = ["keyword", "type", "notes", "page_ref"]  # page_ref: set by `import mastersheet`, optional
REVIEW_STATUSES = decisions.STATUSES_NEEDING_HUMAN_TYPE
ONPAGE_STATUSES = (UNCERTAIN, MIXED, MIXED_TWO)
AGENT = "agent"
ONPAGE = "onpage"
ACCEPTED = "new"
EXISTING_PAGE = "existing"  # the input type of an anchor: a page that is already in the map
PageLookup = Callable[[str], "dict | None"]
PAGE_SUGGESTIONS = ("keep", "separate page", "different page type")
DERIVED_FIELDS = ("group", "shared_urls_with_head", "nearest", "fit", "flags", "suggested_decision")


@dataclass(frozen=True)
class InputKeyword:
    keyword: str
    input_type: str
    notes: str = ""
    page_ref: str = ""


def _key(keyword: str) -> str:
    return normalize_text(keyword)


def _first_main(found: dict[str, InputKeyword], item: InputKeyword) -> dict[str, InputKeyword]:
    """`found` with `item` added: the first entry of a keyword wins, except that a main keyword replaces an
    earlier secondary one (a page's own main keyword is validated and reviewed for that page)."""
    key = _key(item.keyword)
    earlier = found.get(key)
    if earlier is None or (earlier.input_type != "main" and item.input_type == "main"):
        return {**found, key: item}
    return found


def read_inputs(niche: Niche) -> list[InputKeyword]:
    """keywords-input.csv, checked: one entry per keyword, type main or secondary."""
    path = niche.paths.keywords_input
    if not path.exists():
        raise UserFixableError(f"{path.name} is missing. Add the team's keywords (columns: keyword,type,notes).")
    rows = read_csv(path)
    if not rows or "keyword" not in rows[0]:
        raise UserFixableError(f"{path.name} needs a 'keyword' column and at least one row.")
    found: dict[str, InputKeyword] = {}
    for number, row in enumerate(rows, start=2):
        keyword = " ".join((row.get("keyword") or "").split())
        input_type = (row.get("type") or "main").strip().lower()
        if not keyword:
            continue
        if input_type not in INPUT_TYPES:
            raise UserFixableError(
                f"{path.name} line {number}: type '{input_type}' is not valid. Use main or secondary.")
        found = _first_main(found, InputKeyword(
            keyword, input_type, (row.get("notes") or "").strip(), (row.get("page_ref") or "").strip()))
    if not found:
        raise UserFixableError(f"{path.name} has no keywords yet.")
    return list(found.values())


def _result_row(result: OrganicResult, found: ResultClass) -> dict:
    return {"position": result.position, "url": result.url, "domain": result.domain, "title": result.title,
            "content_type": found.content_type, "content_format": found.content_format,
            "evidence": found.evidence, "signals": list(found.signals)}


def _with_page_evidence(classes: list[ResultClass], urls: list[str], lookup: PageLookup | None) -> list[ResultClass]:
    """Labels upgraded by what was read from the pages themselves (tier C), where that is known."""
    if lookup is None:
        return classes
    return [found if found.evidence == EVIDENCE_STRONG else onpage.upgrade(found, lookup(url))
            for found, url in zip(classes, urls, strict=True)]


def _verdict(niche: Niche, snapshot: Snapshot, labelled: list[ResultClass], lookup: PageLookup | None,
             classified_at: str) -> tuple[dict, list[ResultClass]]:
    classes = _with_page_evidence(labelled, [result.url for result in snapshot.organic], lookup)
    verdict = decide(snapshot, classes, niche.thresholds, niche.custom_intents, today=classified_at)
    if any(new is not old for new, old in zip(classes, labelled, strict=True)):
        verdict = {**verdict, "source": ONPAGE}
    return verdict, classes


def build_record(niche: Niche, item: InputKeyword, metrics: dict, entry: dict | None, error: str | None,
                 lookup: PageLookup | None = None) -> dict:
    """Everything known about one keyword: its metrics, its labelled top 10 and the verdict."""
    snapshot = parse_serp((entry or {}).get("result"), item.keyword)
    labelled = [classify_result(result, niche.custom_types) for result in snapshot.organic]
    fetched = ((entry or {}).get("fetched_at") or now_iso())[:10]
    verdict, classes = _verdict(niche, snapshot, labelled, lookup, fetched)
    return {
        "keyword": item.keyword, "input_type": item.input_type, "notes": item.notes,
        "page_ref": item.page_ref, "search_volume": metrics.get("search_volume"),
        "keyword_difficulty": metrics.get("keyword_difficulty"),
        "dfs_intent": metrics.get("intent"), "volume_source": metrics.get("source", "none"),
        "classification": verdict,
        "results": [_result_row(r, c) for r, c in zip(snapshot.organic, classes, strict=True)],
        "paa": list(snapshot.paa), "related": list(snapshot.related),
        "snippet": {"owner": snapshot.featured_snippet_domain or None,
                    "text": snapshot.featured_snippet_text or None},
        "fetch_error": error or "",
    }


def stored_labels(record: dict) -> tuple[Snapshot, list[ResultClass]]:
    """The snapshot and labels a stored record was built from (enough to decide again)."""
    rows = record["results"]
    organic = tuple(OrganicResult(position=r["position"], url=r["url"], domain=r["domain"], title=r["title"])
                    for r in rows)
    classes = [ResultClass(r["content_type"], r["content_format"], r["evidence"], tuple(r["signals"])) for r in rows]
    measured = record.get("script_classification") or record["classification"]
    snapshot = Snapshot(record["keyword"], organic, tuple(measured["serp_features"]), tuple(record["paa"]),
                        tuple(record["related"]), measured["featured_snippet"])
    return snapshot, classes


def _reclassified(record: dict, niche: Niche, lookup: PageLookup) -> dict:
    """A stored record decided again with the page evidence that is now available."""
    snapshot, labelled = stored_labels(record)
    measured = record.get("script_classification") or record["classification"]
    verdict, classes = _verdict(niche, snapshot, labelled, lookup, measured["classified_at"])
    if verdict["source"] != ONPAGE:
        return record
    base = {k: v for k, v in record.items() if k != "script_classification"}
    return {**base, "classification": verdict,
            "results": [_result_row(r, c) for r, c in zip(snapshot.organic, classes, strict=True)]}


def _apply_override(record: dict, override: dict | None, niche: Niche) -> dict:
    """The record with a recorded agent/human classification on top of what the script measured."""
    measured = record.get("script_classification") or record["classification"]
    base = {k: v for k, v in record.items() if k != "script_classification"}
    if not override:
        return {**base, "classification": measured}
    content_type, content_format = override["content_type"], override.get("content_format")
    by = override.get("by") or AGENT
    settled = {
        **measured,
        "content_type": content_type, "content_format": content_format,
        "content_angle": override.get("content_angle") or measured.get("content_angle"),
        "intent": tx.intent_for(content_type, content_format or "", niche.custom_intents),
        "status": CLEAR, "source": AGENT if by == AGENT else "human",
        "reasons": [*measured.get("reasons", []), f"override by {by}: {override.get('reason', '')}"],
    }
    return {**base, "classification": settled, "script_classification": measured}


def _flags(record: dict, fit: bool, niche: Niche) -> list[str]:
    flags = []
    volume, found = record["search_volume"], record["classification"]
    if volume is None:
        flags.append("volume_unknown")
    elif volume < niche.thresholds.min_search_volume:
        flags.append("low_volume")
    if found.get("format_split"):
        flags.append("format_split")
    if found["status"] == CLEAR and not fit and found["content_type"] not in tx.OBSERVED_ONLY_TYPES:
        flags.append("not_supported")
    if record.get("fetch_error"):
        flags.append(f"fetch_error: {record['fetch_error']}")
    return flags


def _head_suggestion(record: dict, niche: Niche) -> str:
    """The plan's decision for a keyword that leads its own group (rules in order)."""
    found, volume = record["classification"], record["search_volume"]
    if found["status"] == NO_SERP:
        return ""
    if volume is not None and volume < niche.thresholds.min_search_volume:
        return decisions.DROP_NO_VOLUME
    if found["status"] != CLEAR:
        return decisions.MIXED_SUGGESTION
    if found["content_type"] in tx.OBSERVED_ONLY_TYPES:
        return decisions.DROP_WRONG_INTENT
    if not record["fit"]:
        return "not a fit"
    if found["content_type"] != niche.default_content_type:
        return "different page type"
    return "separate page" if record["input_type"] == "secondary" else "keep"


def _group_item(record: dict) -> group.Item:
    found = record["classification"]
    kind = (found["content_type"], found["content_format"]) if found["status"] == CLEAR else None
    urls = frozenset(normalize_url(row["url"]) for row in record["results"] if row.get("url"))
    return group.Item(record["keyword"], record["search_volume"], record["input_type"], urls, kind)


def _anchor_item(anchor: dict) -> group.Item:
    """A page that already exists: it can lead a group, it is never a row of the decision file."""
    urls = frozenset(normalize_url(url) for url in anchor.get("urls") or [] if url)
    kind = (anchor["content_type"], anchor.get("content_format"))
    return group.Item(anchor["keyword"], anchor.get("search_volume"), EXISTING_PAGE, urls, kind)


def _placed(niche: Niche, settled: list[dict], existing: list[group.Item]) -> list[dict]:
    """Every record with its group (led by a keyword of the run or by an existing page) and its fit."""
    items = [*existing, *(_group_item(r) for r in settled)]
    placements = group.group_keywords(items, niche.thresholds.min_shared_urls,
                                      fixed_heads=tuple(item.keyword for item in existing))
    near = group.nearest(items)
    placed = []
    for record in settled:
        place = placements[record["keyword"]]
        fit = niche.supports(record["classification"]["content_type"])
        neighbour = near.get(record["keyword"])
        placed.append({
            **record, "group": place.head, "shared_urls_with_head": place.shared_with_head,
            "nearest": {"keyword": neighbour[0], "shared_urls": neighbour[1]} if neighbour else None,
            "fit": fit, "flags": _flags(record, fit, niche),
        })
    return placed


def finalize(niche: Niche, records: list[dict], overrides: dict, anchors: Sequence[dict] = ()) -> list[dict]:
    """Apply overrides, group by SERP, check the fit and suggest one decision per keyword.

    `anchors` are the pages that already exist (keyword, search_volume, content_type, content_format,
    urls of its top 10): a keyword that shares one's SERP and page type is merged into that page.
    """
    settled = [_apply_override(r, overrides.get(_key(r["keyword"])), niche) for r in records]
    existing = [_anchor_item(anchor) for anchor in anchors]
    placed = _placed(niche, settled, existing)
    pages = {item.keyword for item in existing}
    heads = {r["keyword"]: _head_suggestion(r, niche) for r in placed if r["group"] == r["keyword"]}
    finished = []
    for record in placed:
        suggestion = heads.get(record["group"], "")
        joins_run_page = record["group"] != record["keyword"] and suggestion in PAGE_SUGGESTIONS
        if record["group"] in pages or joins_run_page:
            suggestion = f"merge → {record['group']}"
        finished.append({**record, "suggested_decision": suggestion})
    return finished


def state_path(niche: Niche, target: Target = VALIDATION) -> Path:
    return niche.paths.runs / target.gate / "records.json"


def _overrides_path(niche: Niche, target: Target) -> Path:
    return niche.paths.runs / target.gate / "overrides.json"


def load_overrides(niche: Niche, target: Target = VALIDATION) -> dict:
    """The classifications an agent or a person recorded for this run, by normalized keyword."""
    return read_json(_overrides_path(niche, target), default={}) or {}


def load_state(niche: Niche, target: Target = VALIDATION) -> dict:
    state = read_json(state_path(niche, target))
    if not isinstance(state, dict) or "records" not in state:
        raise UserFixableError(f"No {target.gate} run found in this niche yet. Run it first: "
                               f"`content-agent {target.command} {target.run_action}`.")
    return state


def save_state(niche: Niche, target: Target, state: dict) -> dict:
    """Store a run and refresh everything people read from it (decision file and reports)."""
    write_json(state_path(niche, target), state)
    write_outputs(niche, state, target)
    return state


def _wants_candidates(item: InputKeyword) -> bool:
    """Imported main keywords (they have a page_ref) are checked for a better phrase; typed ones are not."""
    return item.input_type == "main" and bool(item.page_ref)


def _candidate_load(niche: Niche, fetcher: Fetcher, items: list[InputKeyword], refresh: bool) -> tuple[int, int]:
    """Extra (SERPs, volume keywords) candidates may need. Rows whose own SERP is cached are counted exactly;
    for the others the upper bound CANDIDATES_PER_KEYWORD is used, as their candidates are not known yet."""
    serps = volumes = 0
    for item in (i for i in items if _wants_candidates(i)):
        entry = None if refresh else fetcher.serp_entry(item.keyword)
        if entry is None:
            serps += candidates.CANDIDATES_PER_KEYWORD
            volumes += candidates.CANDIDATES_PER_KEYWORD
            continue
        phrases = candidates.propose(build_record(niche, item, {}, entry, None))
        serps += len(fetcher.missing_serps(phrases))
        volumes += len(fetcher.missing_overview(phrases))
    return serps, volumes


def _estimate(niche: Niche, fetcher: Fetcher, items: list[InputKeyword], refresh: bool) -> costs.CostPlan:
    serps, volumes = _candidate_load(niche, fetcher, items, refresh)
    return fetcher.estimate([item.keyword for item in items], refresh, serps, volumes)


def _with_candidates(niche: Niche, fetcher: Fetcher, items: list[InputKeyword], records: list[dict]) -> list[dict]:
    """Second pass: buy (or read from the cache) the SERPs and volumes of the phrases proposed for imported
    main keywords and record whether one of them should replace the sheet keyword."""
    proposed = {r["keyword"]: candidates.propose(r) for item, r in zip(items, records, strict=True)
                if _wants_candidates(item) and not r["fetch_error"]}
    phrases = list(dict.fromkeys(p for found in proposed.values() for p in found))
    metrics = fetcher.fetch_overview(phrases) if phrases else {}
    entries, errors = fetcher.fetch_serps(phrases) if phrases else ({}, {})
    fetcher.warnings.extend(f"candidate {p}: {why}" for p, why in errors.items())
    built = {p: build_record(niche, InputKeyword(p, "candidate"), metrics.get(p, {}), entries[p], None)
             for p in phrases if p in entries}
    min_shared = niche.thresholds.min_shared_urls
    out = []
    for record in records:
        if record["keyword"] not in proposed:
            out.append(record)
            continue
        checked = [candidates.decide(record, built[p], min_shared, group.VOLUME_TIE_RATIO)
                   for p in proposed[record["keyword"]] if p in built]
        out.append({**record, "main_keyword_candidate": candidates.best_replacement(checked),
                    "main_keyword_candidates_checked": checked})
    return out


def _left_out(niche: Niche, target: Target, items: list[InputKeyword]) -> list[dict]:
    """The last run's records of the keywords a `--limit` run leaves out, so their row in the decision file
    (with the person's decision and notes) and their suggestions stay. Their input cells follow the input."""
    if not items:
        return []
    path = state_path(niche, target)
    try:
        stored = read_json(path, default={})
    except ValueError as exc:
        raise UserFixableError(f"{path.name} of the last run is not valid JSON ({exc}), so --limit cannot keep "
                               "the other keywords. Fix: run without --limit, which rebuilds it.") from exc
    previous = {_key(r["keyword"]): r for r in (stored.get("records") or [] if isinstance(stored, dict) else [])}
    kept = []
    for item in items:
        record = previous.get(_key(item.keyword))
        if record is not None:
            base = {k: v for k, v in record.items() if k not in DERIVED_FIELDS}
            kept.append({**base, "input_type": item.input_type, "notes": item.notes, "page_ref": item.page_ref})
    return kept


def run(niche: Niche, fetcher: Fetcher, approve_cost: bool = False, refresh: bool = False,
        limit: int | None = None, target: Target = VALIDATION) -> dict:
    """Validate the keywords and write the state, the decision file and the reports. With `limit` only the
    first keywords are fetched; the others keep their record from the last run (nothing a person wrote is lost)."""
    inputs = read_inputs(niche)
    items = inputs[:limit]
    kept = _left_out(niche, target, inputs[len(items):])  # read before anything is spent
    keywords = [item.keyword for item in items]
    plan = _estimate(niche, fetcher, items, refresh)
    costs.ensure_approved(plan, approve_cost, niche.thresholds.approval_request_threshold)
    metrics = fetcher.fetch_overview(keywords, refresh)
    entries, errors = fetcher.fetch_serps(keywords, refresh)
    records = [build_record(niche, item, metrics.get(item.keyword, {}), entries.get(item.keyword),
                            errors.get(item.keyword), fetcher.page_signals) for item in items]
    records = _with_candidates(niche, fetcher, items, records)
    state = {
        "generated_at": now_iso(), "gate": target.gate, "location_code": niche.location_code,
        "language_code": niche.language_code, "device": niche.device,
        "estimate": {"requests": plan.requests, "usd": plan.usd, "detail": plan.detail},
        "errors": errors, "warnings": list(fetcher.warnings),
        "records": finalize(niche, [*records, *kept], load_overrides(niche, target)),
        "kept_from_last_run": [record["keyword"] for record in kept],
    }
    return save_state(niche, target, state)


def estimate(niche: Niche, fetcher: Fetcher, refresh: bool = False,
             limit: int | None = None) -> tuple[int, costs.CostPlan]:
    """How many keywords a run would cover and what it would request (nothing is spent)."""
    items = read_inputs(niche)[:limit]
    return len(items), _estimate(niche, fetcher, items, refresh)


def classify_keyword(niche: Niche, fetcher: Fetcher, keyword: str, refresh: bool = False) -> dict:
    """Label one keyword from its SERP (one request unless it is cached). Nothing is saved."""
    cleaned = " ".join(keyword.split())
    if not cleaned:
        raise UserFixableError("Give the keyword to classify.")
    entries, errors = fetcher.fetch_serps([cleaned], refresh)
    return build_record(niche, InputKeyword(cleaned, "manual"), {}, entries.get(cleaned), errors.get(cleaned))


def _family(suggestion: str) -> str:
    if not suggestion:
        return "none"
    if suggestion == decisions.MIXED_SUGGESTION:
        return "mixed"
    return "merge" if suggestion.startswith("merge") else suggestion


def summarize(state: dict, target: Target = VALIDATION) -> dict:
    """The outcome of a run in a few numbers, for the command line and for agents."""
    records = state["records"]
    suggested: dict[str, int] = {}
    for record in records:
        family = _family(record["suggested_decision"])
        suggested[family] = suggested.get(family, 0) + 1
    files = {"decisions": f"decisions/{target.gate}.csv", "report": f"reports/{target.report}",
             "classification": f"reports/{target.classification_report}"}
    if target.suggestions:
        files["suggestions"] = f"decisions/{SUGGESTIONS_FILE}"
    kept = len(state.get("kept_from_last_run") or [])
    return {
        "keywords": len(records) - kept, "kept_from_last_run": kept, "suggested": suggested,
        "needs_review": [r["keyword"] for r in records if r["classification"]["status"] in REVIEW_STATUSES],
        "errors": state.get("errors") or {}, "warnings": state.get("warnings") or [],
        "estimate": state.get("estimate") or {}, "files": files,
    }


def groups(state: dict) -> list[dict]:
    """Every page with the keywords that share it: first the pages of the map that keywords of this
    run join, then the group heads of the run."""
    members: dict[str, list[dict]] = {}
    for record in state["records"]:
        if record["group"] != record["keyword"]:
            members.setdefault(record["group"], []).append(
                {"keyword": record["keyword"], "shared_urls": record["shared_urls_with_head"]})
    existing = [
        {"head": anchor["keyword"], "search_volume": anchor.get("search_volume"),
         "content_type": anchor["content_type"], "content_format": anchor["content_format"],
         "suggested_decision": "", "existing_page": True, "members": members[anchor["keyword"]]}
        for anchor in state.get("anchors") or [] if anchor["keyword"] in members
    ]
    heads = [
        {"head": r["keyword"], "search_volume": r["search_volume"],
         "content_type": r["classification"]["content_type"], "content_format": r["classification"]["content_format"],
         "suggested_decision": r["suggested_decision"], "existing_page": False,
         "members": members.get(r["keyword"], [])}
        for r in state["records"] if r["group"] == r["keyword"]
    ]
    return [*existing, *heads]


def rebuild(niche: Niche, target: Target = VALIDATION) -> dict:
    """Recompute groups, suggestions and files from the stored records (nothing is fetched)."""
    state = load_state(niche, target)
    raw = [{k: v for k, v in record.items() if k not in DERIVED_FIELDS} for record in state["records"]]
    records = finalize(niche, raw, load_overrides(niche, target), state.get("anchors") or ())
    return save_state(niche, target, {**state, "records": records})


def onpage_urls(state: dict, top: int) -> list[str]:
    """Pages worth reading: weakly labelled results in the top `top` of keywords still unsettled."""
    urls = []
    for record in state["records"]:
        if record["classification"]["status"] not in ONPAGE_STATUSES:
            continue
        urls.extend(row["url"] for row in record["results"]
                    if row["position"] <= top and row["evidence"] != EVIDENCE_STRONG and row.get("url"))
    return list(dict.fromkeys(urls))


def run_onpage(niche: Niche, fetcher: Fetcher, approve_cost: bool = False,
               loader: Callable[[str], str | None] | None = None, target: Target = VALIDATION) -> dict:
    """Tier C (plan §5.3-C): read the top pages of unsettled keywords and decide those again."""
    state = load_state(niche, target)
    urls = onpage_urls(state, niche.thresholds.onpage_top_pages)
    todo = onpage.missing(fetcher, urls)
    costs.ensure_approved(costs.estimate_pages(len(todo)), approve_cost, niche.thresholds.approval_request_threshold)
    onpage.collect(fetcher, urls, loader)
    before = len(review_queue(state))
    decided = [_reclassified(record, niche, fetcher.page_signals) for record in state["records"]]
    raw = [{k: v for k, v in record.items() if k not in DERIVED_FIELDS} for record in decided]
    records = finalize(niche, raw, load_overrides(niche, target), state.get("anchors") or ())
    after = sum(1 for r in records if r["classification"]["status"] in REVIEW_STATUSES)
    summary = {"pages_read": len(todo), "settled": before - after, "at": now_iso()}
    updated = {**state, "records": records, "warnings": list(fetcher.warnings), "onpage": summary}
    return save_state(niche, target, updated)


def _checked_format(niche: Niche, content_type: str, content_format: str | None) -> str | None:
    """The format an override may carry for this page type (raises when either is unknown)."""
    if content_type not in niche.known_types | set(tx.OBSERVED_ONLY_TYPES):
        raise UserFixableError(f"Unknown page type '{content_type}'. Known: {', '.join(sorted(niche.known_types))}")
    if content_type not in tx.TYPES_WITH_FORMATS:
        return None
    chosen = content_format or tx.DEFAULT_FORMAT
    if chosen not in tx.CONTENT_FORMATS:
        raise UserFixableError(f"Unknown format '{chosen}'. Known: {', '.join(tx.CONTENT_FORMATS)}")
    return chosen


def set_override(niche: Niche, keyword: str, content_type: str, content_format: str | None,
                 content_angle: str | None, by: str, reason: str, target: Target = VALIDATION) -> dict:
    """Record an agent's or a person's classification for a keyword the script was unsure about."""
    state = load_state(niche, target)
    if _key(keyword) not in {_key(record["keyword"]) for record in state["records"]}:
        raise UserFixableError(f"'{keyword}' is not in the last run. Check the spelling against the report.")
    chosen_format = _checked_format(niche, content_type, content_format)
    if not (reason or "").strip():
        raise UserFixableError("An override needs a reason (--reason) so the decision can be reviewed later.")
    entry = {"keyword": keyword, "content_type": content_type, "content_format": chosen_format,
             "content_angle": content_angle, "by": by, "reason": reason.strip(), "at": now_iso()}
    write_json(_overrides_path(niche, target), {**load_overrides(niche, target), _key(keyword): entry})
    return rebuild(niche, target)


def review_queue(state: dict) -> list[dict]:
    """The keywords the script could not settle, with the evidence an agent needs to judge them."""
    return [
        {"keyword": r["keyword"], "status": r["classification"]["status"],
         "type_shares": r["classification"]["type_shares"], "alternatives": r["classification"]["alternatives"],
         "top3_type": r["classification"]["top3_type"], "reasons": r["classification"]["reasons"],
         "serp_features": r["classification"]["serp_features"], "results": r["results"]}
        for r in state["records"] if r["classification"]["status"] in REVIEW_STATUSES
    ]


def promote_suggestions(niche: Niche) -> list[str]:
    """Suggestions a human marked `new` are appended to keywords-input.csv as secondary keywords."""
    path = niche.paths.decisions / SUGGESTIONS_FILE
    if not path.exists():
        raise UserFixableError(f"{SUGGESTIONS_FILE} does not exist yet. Run the validation first.")
    current = read_csv(niche.paths.keywords_input)
    known = {_key(row.get("keyword", "")) for row in current}
    added = []
    for row in read_csv(path):
        accepted = (row.get("decision") or "").strip().lower() == ACCEPTED
        if not accepted or _key(row.get("keyword", "")) in known:
            continue
        known.add(_key(row["keyword"]))
        added.append({"keyword": row["keyword"], "type": "secondary",
                      "notes": f"from {row.get('source', '')}: {row.get('from_keywords', '')}"})
    if added:
        rows = [{column: row.get(column, "") for column in INPUT_COLUMNS} for row in current] + added
        write_csv(niche.paths.keywords_input, rows, INPUT_COLUMNS)
    return [row["keyword"] for row in added]
