"""`map build`: turn the approved decisions/map.csv into topical-map.json (plan 4-C).

The draft side lives in mapdraft.py and the row checks in maprows.py; they are re-exported here
so callers use one module.
"""
from __future__ import annotations

from contentlib import decisions, gates, links, mapio, priority, reading
from contentlib import taxonomy as tx
from contentlib.errors import UserFixableError
from contentlib.mapdraft import DraftSummary, draft_rows, write_draft
from contentlib.maprows import (
    HUB,
    IMPORT_SOURCE,
    MAP_COLUMNS,
    cell,
    check_rows,
    kept_rows,
    map_csv_path,
    number_or_none,
    precheck,
    split_cell,
)
from contentlib.niche import Niche
from contentlib.store import read_csv, today_iso
from contentlib.textutils import normalize_text

__all__ = [
    "MAP_COLUMNS", "DraftSummary", "build_map", "check_rows", "draft_rows", "precheck", "write_draft",
]

REMOVABLE_STATUSES = ("proposed", "planned")
NEW_STATUS = "planned"
REWRITE_STATUS = "needs_rewrite"
BRIEFED_STATUSES = ("briefed", "written")  # a brief (and maybe a draft) exists for the page's keyword
PROPOSED_STATUS = "proposed"  # a page `gap promote` added: it becomes planned once its row is approved
MANUAL_CONFIDENCE = 0
SNIPPET_NONE = "none"
KEPT_FROM_EXISTING = ("status", "url", "history", "title")


def _reading(plan: dict | None, existing: dict | None) -> dict | None:
    """The newest SERP reading known for this page: the one already in the map (a brief re-check or a
    coverage audit may have refreshed it) or the approved plan's. None for a page a person added by
    hand that was never set against a SERP."""
    known = [found for found in ((existing or {}).get("classification"), (plan or {}).get("classification"))
             if found and not reading.never_measured(found)]
    return max(known, key=lambda found: found.get("classified_at") or "", default=None)


def _classification(row: dict, plan: dict | None, existing: dict | None, niche: Niche) -> dict:
    """The row decides the kind of page; the newest reading supplies what the SERP showed."""
    content_type = cell(row, "content_type")
    content_format = (cell(row, "content_format") or None) if content_type in tx.TYPES_WITH_FORMATS else None
    if content_type in tx.TYPES_WITH_FORMATS and content_format is None:
        content_format = tx.DEFAULT_FORMAT
    intent = tx.intent_for(content_type, content_format or "", niche.custom_intents)
    base = {"content_type": content_type, "content_format": content_format,
            "content_angle": cell(row, "content_angle") or None}
    found = _reading(plan, existing)
    if found is None:  # a page the human added by hand: nothing was measured for it
        given = cell(row, "intent")
        return {**base, "intent": given if given in tx.INTENTS else intent, "confidence": MANUAL_CONFIDENCE,
                "serp_features": [], "classified_at": today_iso(), reading.OBSERVED_KEY: None}
    unchanged = (found["content_type"], found["content_format"]) == (content_type, content_format)
    return {**base, "intent": found["intent"] if unchanged else intent, "confidence": found["confidence"],
            "serp_features": list(found["serp_features"]),
            "featured_snippet": found.get("featured_snippet") or SNIPPET_NONE,
            "classified_at": found["classified_at"], reading.OBSERVED_KEY: reading.observed_before(found)}


def _import_fields(row: dict) -> dict:
    """What a mastersheet page adds: its role, URLs and references; a live one (existing_url) is to be rewritten."""
    extra = {"page_role": cell(row, "page_role"), "planned_url": cell(row, "planned_url"),
             "client_doc": cell(row, "client_doc"), "references": split_cell(row.get("references"))}
    fields = {key: value for key, value in extra.items() if value}
    if cell(row, "source") == IMPORT_SOURCE and cell(row, "existing_url"):
        return {**fields, "status": REWRITE_STATUS, "url": cell(row, "existing_url")}
    return fields


def _keyword_moved_under_brief(page: dict, existing: dict | None) -> bool:
    """A page with a brief or a draft whose main keyword changed (sheet rename or accepted candidate):
    both were written for the old keyword."""
    return bool(existing) and page["status"] in BRIEFED_STATUSES and (
        normalize_text(existing.get("main_keyword", "")) != normalize_text(page["main_keyword"]))


def _back_to_start(page: dict, start: str, old_keyword: str, by: str) -> dict:
    """The page sent back to be briefed again for its new main keyword."""
    moved = {"at": today_iso(), "from": page["status"], "to": start, "by": by,
             "note": f"main keyword changed from {old_keyword}: brief it again"}
    return {**page, "status": start, "history": [*page["history"], moved]}


def _page(row: dict, plan: dict | None, existing: dict | None, niche: Niche, approver: str) -> dict:
    page = {
        "id": cell(row, "page_id"), "main_keyword": cell(row, "main_keyword"),
        "secondary_keywords": split_cell(row.get("secondary_keywords")),
        "search_volume": number_or_none(cell(row, "search_volume")),
        "keyword_difficulty": number_or_none(cell(row, "keyword_difficulty")),
        "classification": _classification(row, plan, existing, niche), "role": cell(row, "role"), "priority": 1,
        "links_to": list((existing or {}).get("links_to", [])),
        "status": NEW_STATUS, "url": None, "history": [],
        "existing_url": cell(row, "existing_url") or None, "source": cell(row, "source") or "manual",
        "notes": cell(row, "notes"),
    }
    page = {**page, **_import_fields(row)}
    kept = {**page, **{k: existing[k] for k in KEPT_FROM_EXISTING if existing and k in existing}}
    if _keyword_moved_under_brief(kept, existing):
        return _back_to_start(kept, page["status"], existing["main_keyword"], approver)  # type: ignore[index]
    if kept["status"] != PROPOSED_STATUS:
        return kept
    accepted = {"at": today_iso(), "from": PROPOSED_STATUS, "to": NEW_STATUS, "by": approver,
                "note": "kept in the approved map"}
    return {**kept, "status": NEW_STATUS, "history": [*kept["history"], accepted]}


def _assemble(kept: list[dict], pages: dict[str, dict]) -> list[dict]:
    """Pillars and clusters in file order; each pillar's hub (and its cluster) comes first."""
    pillars: dict[str, dict] = {}
    for row in sorted(kept, key=lambda r: cell(r, "role") != HUB):
        pillar = pillars.setdefault(cell(row, "pillar_id"), {"id": cell(row, "pillar_id"), "title": "",
                                                              "hub_page": "", "clusters": {}})
        pillar["title"] = pillar["title"] or cell(row, "pillar_title")
        if cell(row, "role") == HUB:
            pillar["hub_page"] = cell(row, "page_id")
        group = pillar["clusters"].setdefault(cell(row, "cluster_id"), {
            "id": cell(row, "cluster_id"), "title": cell(row, "cluster_title"), "pages": []})
        group["pages"].append(pages[cell(row, "page_id")])
    order = list(dict.fromkeys(cell(r, "pillar_id") for r in kept))
    return [{**pillars[pid], "clusters": list(pillars[pid]["clusters"].values())} for pid in order]


def _guard_removals(current: dict | None, kept_ids: set[str], allow_remove: bool) -> None:
    if current is None:
        return
    blocked = [p for _, _, p in mapio.iter_pages(current)
               if p["id"] not in kept_ids and p["status"] not in REMOVABLE_STATUSES]
    if blocked and not allow_remove:
        listing = ", ".join(f"{p['id']} ({p['status']})" for p in blocked)
        raise UserFixableError(
            f"These pages are already in progress or live but are missing from map.csv: {listing}. "
            "Put them back (decision keep) or rerun with --allow-remove to delete them from the map."
        )


def build_map(niche: Niche, allow_remove: bool = False) -> dict:
    """The topical map built from the kept rows of the approved map.csv (the caller saves it)."""
    gates.require(niche.paths, "map")
    rows = read_csv(map_csv_path(niche))
    problems = check_rows(rows, niche)
    if problems:
        raise UserFixableError("map.csv has problems:\n  - " + "\n  - ".join(problems))
    plans = {normalize_text(p["main_keyword"]): p for p in decisions.approved_pages(niche)}
    current = mapio.load_map(niche.paths.topical_map) if niche.paths.topical_map.exists() else None
    existing = {p["id"]: p for _, _, p in mapio.iter_pages(current)} if current else {}
    kept = kept_rows(rows)
    approver = (gates.approval(niche.paths, "map") or {}).get("by", "")
    pages = {cell(r, "page_id"): _page(r, plans.get(normalize_text(cell(r, "main_keyword"))),
                                        existing.get(cell(r, "page_id")), niche, approver) for r in kept}
    _guard_removals(current, set(pages), allow_remove)
    data = {"niche": niche.name, "updated_at": today_iso(), "pillars": _assemble(kept, pages)}
    related = {cell(r, "page_id"): split_cell(r.get("related_pages")) for r in kept}
    built = links.compute_links(priority.apply_priorities(data), related=related)
    invalid = mapio.validate_map(built, niche.known_types)
    if invalid:
        raise UserFixableError("The map built from map.csv is invalid:\n  - " + "\n  - ".join(invalid))
    return built
