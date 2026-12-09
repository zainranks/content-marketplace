"""The decision files a human approves (plan §4-B): tokens, checks, and the approved page plans.

`decisions/validation.csv` and `decisions/gap.csv` share one format. The script prefills
`decision` with its suggestion; a human edits it and may override the page type/format/angle.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from contentlib import gates
from contentlib import taxonomy as tx
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.store import read_csv, read_json, today_iso
from contentlib.textutils import normalize_text

VALIDATION_COLUMNS = [
    "keyword", "input_type", "search_volume", "keyword_difficulty", "intent", "content_type",
    "content_format", "content_angle", "confidence", "status", "group", "shared_urls_with_head",
    "flags", "needs_review", "review_reason", "suggested_decision", "decision", "final_type", "final_format",
    "final_angle", "reviewer_notes",
]
GAP_EXTRA_COLUMNS = ["competitors", "best_rank", "pillar_id", "cluster_id"]

KEEP, MERGE, SEPARATE, DIFFERENT_TYPE = "keep", "merge", "separate", "different_type"
NOT_FIT, DROP, NEW = "not_fit", "drop", "new"
PAGE_KINDS = (KEEP, SEPARATE, DIFFERENT_TYPE)
MIXED_SUGGESTION = "mixed → ✋"
DROP_NO_VOLUME = "drop (no volume)"
DROP_WRONG_INTENT = "drop (wrong intent)"
STATUSES_NEEDING_HUMAN_TYPE = ("mixed", "mixed_two", "uncertain", "no_serp")
CLEAR_STATUS = "clear"
INPUT_SOURCES = {"main": "input", "secondary": "input"}

REVIEW_KEYWORD_CHANGED = "main_keyword_changed"
REVIEW_ROLE_MISMATCH = "role_vs_serp"
REVIEW_MERGE = "shares_serp_with"
REVIEW_MIXED = "mixed_serp"
REVIEW_ROLE_UNKNOWN = "role_unknown"
REVIEW_ALSO_SECONDARY = "also_secondary_of"  # the sheet also lists this main keyword under another page
REVIEW_SEPARATOR = "; "
MIXED_STATUSES = ("mixed", "mixed_two")
ROLE_INTENTS = {
    "money": ("commercial", "transactional"),
    "informational": ("informational",),
}

_FIXED_TOKENS = {
    "keep": KEEP, "separate page": SEPARATE, "different page type": DIFFERENT_TYPE,
    "not a fit": NOT_FIT, "new": NEW,
}
_LABELS = {kind: token for token, kind in _FIXED_TOKENS.items()}
_MERGE = re.compile(r"^merge\s*(?:→|->|:|\s)\s*(.*)$", re.I)
_DROP = re.compile(r"^drop\s*(?:\(\s*(.*?)\s*\))?$", re.I)


@dataclass(frozen=True)
class Decision:
    kind: str
    target: str = ""  # merge: the keyword of the page this one joins
    reason: str = ""  # drop: "no volume" or "wrong intent"


def parse_decision(text: str | None) -> Decision | None:
    """Read one `decision` cell. Empty → None. Anything unreadable raises with the fix."""
    value = " ".join((text or "").split())
    if not value:
        return None
    lowered = value.lower()
    if lowered in _FIXED_TOKENS:
        return Decision(_FIXED_TOKENS[lowered])
    if lowered.startswith("mixed"):
        raise UserFixableError(
            f"'{value}' is not a final decision: a mixed SERP needs a human choice "
            "(keep / separate page / different page type / not a fit / drop)"
        )
    merge = _MERGE.match(value)
    if merge:
        if not merge.group(1).strip():
            raise UserFixableError("A merge needs its target page: write 'merge → <keyword of the page>'")
        return Decision(MERGE, target=merge.group(1).strip())
    drop = _DROP.match(value)
    if drop:
        return Decision(DROP, reason=(drop.group(1) or "").lower())
    raise UserFixableError(
        f"Unknown decision '{value}'. Use: keep · merge → <keyword> · separate page · "
        "different page type · not a fit · drop (no volume) · drop (wrong intent)"
    )


def format_decision(decision: Decision) -> str:
    if decision.kind == MERGE:
        return f"merge → {decision.target}"
    if decision.kind == DROP:
        return f"drop ({decision.reason})" if decision.reason else "drop"
    return _LABELS[decision.kind]


def review_reasons(row: dict, import_page: dict | None) -> list[str]:
    """Why a person has to decide this row of an imported mastersheet (spec §6.2); [] = a quick look is enough.

    Only the main row of an imported page can have reasons. `row` carries the record's `intent`, `status`,
    `suggested_decision`, `main_keyword_candidate`, `shared_with` (the other imported pages whose
    main keyword shares this SERP, as "keyword (page_ref)") and `secondary_of` (the page_refs of the other
    imported pages that list this main keyword as a secondary). Reasons with a detail read `id:detail`.
    """
    if import_page is None or row.get("input_type") != "main":
        return []
    reasons = []
    candidate = row.get("main_keyword_candidate")
    if candidate:
        reasons.append(f"{REVIEW_KEYWORD_CHANGED}:{candidate.get('candidate', '')}")
    role = import_page.get("page_role")
    intent = (row.get("intent") or "").strip()
    if role is None:
        reasons.append(REVIEW_ROLE_UNKNOWN)
    elif intent and role in ROLE_INTENTS and intent not in ROLE_INTENTS[role]:
        reasons.append(f"{REVIEW_ROLE_MISMATCH}:{role}/{intent}")
    for other in row.get("shared_with") or []:
        reasons.append(f"{REVIEW_MERGE}:{other}")
    if row.get("suggested_decision") == MIXED_SUGGESTION or (row.get("status") or "") in MIXED_STATUSES:
        reasons.append(REVIEW_MIXED)
    reasons.extend(f"{REVIEW_ALSO_SECONDARY}:{ref}" for ref in row.get("secondary_of") or [])
    return reasons


def _parsed(rows: list[dict]) -> tuple[list[Decision | None], list[str]]:
    parsed: list[Decision | None] = []
    problems: list[str] = []
    for row in rows:
        try:
            parsed.append(parse_decision(row.get("decision")))
        except UserFixableError as exc:
            parsed.append(None)
            problems.append(f"'{row.get('keyword', '')}': {exc}")
            continue
        if parsed[-1] is None:
            problems.append(f"'{row.get('keyword', '')}': decision is empty")
    return parsed, problems


def _override_problems(row: dict, decision: Decision, known_types: set[str]) -> list[str]:
    keyword = row.get("keyword", "")
    final_type = (row.get("final_type") or "").strip()
    final_format = (row.get("final_format") or "").strip()
    problems = []
    if final_type and final_type not in known_types:
        problems.append(f"'{keyword}': final_type '{final_type}' is not a known page type")
    if final_format and final_format not in tx.CONTENT_FORMATS:
        problems.append(f"'{keyword}': final_format '{final_format}' is not a known format")
    needs_human_type = (row.get("status") or "").strip() in STATUSES_NEEDING_HUMAN_TYPE
    if decision.kind in PAGE_KINDS and needs_human_type and not final_type:
        problems.append(
            f"'{keyword}': the SERP was {row.get('status')}, so fill final_type (and final_format) "
            "with the page type you chose"
        )
    return problems


def check_rows(rows: list[dict], known_types: set[str], existing: frozenset[str] = frozenset()) -> list[str]:
    """Everything that stops a decisions file from being approved, one line per problem.

    `existing` holds the normalized main keywords of pages that already exist outside the file
    (the topical map, for gap decisions): a merge may point at one of them.
    """
    parsed, problems = _parsed(rows)
    keys = [normalize_text(row.get("keyword", "")) for row in rows]
    pairs = zip(keys, parsed, strict=True)
    page_keys = {key for key, decision in pairs if decision and decision.kind in PAGE_KINDS}
    seen: set[str] = set()
    for row, key, decision in zip(rows, keys, parsed, strict=True):
        if key in seen:
            problems.append(f"'{row.get('keyword', '')}' is listed more than once")
        seen.add(key)
        if decision is None:
            continue
        problems.extend(_override_problems(row, decision, known_types))
        if decision.kind != MERGE:
            continue
        target = normalize_text(decision.target)
        if target == key:
            problems.append(f"'{row['keyword']}': cannot merge into itself")
        elif target in existing and target not in page_keys:
            continue
        elif target not in keys:
            problems.append(f"'{row['keyword']}': merge target '{decision.target}' is not in the file")
        elif target not in page_keys:
            problems.append(
                f"'{row['keyword']}': merge target '{decision.target}' is not a page "
                "(its own decision must be keep / separate page / different page type)"
            )
    return problems


def _decision_rows(niche: Niche, gate: str) -> list[dict]:
    path = gates.gate_file(niche.paths, gate)
    if not path.exists():
        raise UserFixableError(f"{path.name} does not exist yet. Run the validation first.")
    return read_csv(path)


def precheck(niche: Niche, gate: str) -> None:
    """Refuse an approval while the decisions file still has open or invalid rows."""
    problems = check_rows(_decision_rows(niche, gate), niche.known_types)
    if problems:
        listing = "\n  - ".join(problems)
        raise UserFixableError(f"{gate}.csv is not ready to approve:\n  - {listing}")


def _number(cell: str | None) -> int | None:
    text = (cell or "").strip()
    try:
        return int(float(text)) if text else None
    except ValueError:
        return None


def _confidence(cell: str | None) -> float:
    try:
        return round(float((cell or "").strip() or 0), 2)
    except ValueError:
        return 0.0


def _observed(row: dict) -> str | None:
    """The kind the SERP itself showed (the measured cells, not the person's choice), when it was clear."""
    measured_type = (row.get("content_type") or "").strip()
    if (row.get("status") or "").strip() != CLEAR_STATUS or not measured_type:
        return None
    return tx.page_kind(measured_type, (row.get("content_format") or "").strip() or None)


def _classification(row: dict, record: dict, niche: Niche) -> dict:
    content_type = (row.get("final_type") or row.get("content_type") or "").strip()
    content_format = (row.get("final_format") or row.get("content_format") or "").strip() or None
    if content_type not in tx.TYPES_WITH_FORMATS:
        content_format = None
    elif content_format is None:
        content_format = tx.DEFAULT_FORMAT
    measured = record.get("classification") or {}
    return {
        "intent": tx.intent_for(content_type, content_format or "", niche.custom_intents),
        "content_type": content_type,
        "content_format": content_format,
        "content_angle": (row.get("final_angle") or row.get("content_angle") or "").strip() or None,
        "confidence": _confidence(row.get("confidence")),
        "serp_features": list(measured.get("serp_features") or []),
        "featured_snippet": measured.get("featured_snippet"),
        "classified_at": measured.get("classified_at") or today_iso(),
        "serp_observed": _observed(row),
    }


def _page_plan(row: dict, record: dict, niche: Niche) -> dict:
    input_type = (row.get("input_type") or "manual").strip()
    return {
        "main_keyword": row["keyword"].strip(),
        "secondary_keywords": [],
        "search_volume": _number(row.get("search_volume")),
        "keyword_difficulty": _number(row.get("keyword_difficulty")),
        "source": INPUT_SOURCES.get(input_type, input_type),
        "notes": (row.get("reviewer_notes") or "").strip(),
        "classification": _classification(row, record, niche),
    }


@dataclass(frozen=True)
class ApprovedPlan:
    pages: list[dict]  # new pages, merges folded into their secondary keywords
    joined: dict[str, list[str]]  # main keyword of a page that already exists -> keywords merged into it
    dismissed: list[str]  # keywords a human dropped or marked as not a fit


def _records_by_keyword(records: list[dict]) -> dict[str, dict]:
    """normalized keyword -> record; a record is also found under its suggested main keyword, which a person
    writes in the keyword cell to accept it (a record's own keyword always wins)."""
    found = {normalize_text(r.get("keyword", "")): r for r in records}
    accepted = {normalize_text((r.get("main_keyword_candidate") or {}).get("candidate") or ""): r for r in records}
    return {**{key: r for key, r in accepted.items() if key}, **found}


def approved_plan(niche: Niche, gate: str = "validation", existing: frozenset[str] = frozenset()) -> ApprovedPlan:
    """What a human approved in a decisions file, overrides applied (see `check_rows` for `existing`)."""
    gates.require(niche.paths, gate)
    rows = _decision_rows(niche, gate)
    problems = check_rows(rows, niche.known_types, existing)
    if problems:
        raise UserFixableError(f"{gate}.csv has problems:\n  - " + "\n  - ".join(problems))
    state = read_json(niche.paths.runs / gate / "records.json", default={}) or {}
    records = _records_by_keyword(state.get("records") or [])
    parsed = [parse_decision(row.get("decision")) for row in rows]
    pages: dict[str, dict] = {}
    for row, decision in zip(rows, parsed, strict=True):
        if decision.kind in PAGE_KINDS:
            key = normalize_text(row["keyword"])
            pages[key] = _page_plan(row, records.get(key, {}), niche)
    joined: dict[str, list[str]] = {}
    for row, decision in zip(rows, parsed, strict=True):
        if decision.kind != MERGE:
            continue
        target = pages.get(normalize_text(decision.target))
        if target is None:
            joined.setdefault(decision.target, []).append(row["keyword"].strip())
        else:
            target["secondary_keywords"] = [*target["secondary_keywords"], row["keyword"].strip()]
    dismissed = [row["keyword"].strip() for row, decision in zip(rows, parsed, strict=True)
                 if decision.kind in (DROP, NOT_FIT)]
    return ApprovedPlan(list(pages.values()), joined, dismissed)


def approved_pages(niche: Niche, gate: str = "validation") -> list[dict]:
    """The pages a human approved: merges folded into secondary keywords, overrides applied."""
    return approved_plan(niche, gate).pages
