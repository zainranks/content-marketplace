"""`map draft`: the proposal written to decisions/map.csv from the approved keyword decisions.

Deterministic first draft; a human and an agent refine it in the CSV. Running it again keeps the
human's edits (pillar, cluster, role, related pages, existing URL, notes, decision), the rows added by
hand or by `gap promote`, and the keywords the gap merged into existing pages.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass

from contentlib import decisions, inventory, mapgroup, mapio
from contentlib import taxonomy as tx
from contentlib.maprows import (
    HUB,
    KEEP,
    MAP_COLUMNS,
    cell,
    join_cell,
    kept_rows,
    map_csv_path,
    split_cell,
)
from contentlib.niche import Niche
from contentlib.store import read_csv, write_csv
from contentlib.textutils import normalize_text, slugify_ascii

IMPORT_BLANKS = {"page_role": "", "planned_url": "", "client_doc": "", "references": ""}  # set by `map from-import`
GENERAL_ID, GENERAL_TITLE = "general", "General"
MISC_TITLE = "misc"
MAIN_CLUSTER, MAIN_TITLE = "main", "main"
FALLBACK_SLUG = "page"
PLACEHOLDER_NOTES = (
    "Placeholder hub page: its keyword (the pillar title) still has to be validated "
    "(add it to keywords-input.csv and run `validate run`) before the page is written."
)
EDIT_FIELDS = ("pillar_id", "pillar_title", "cluster_id", "cluster_title", "role", "related_pages", "notes")
CARRIED_SOURCES = ("manual", "gap")  # rows the validation decisions do not produce: kept from the last file


@dataclass(frozen=True)
class DraftSummary:
    rows: int
    pillars: int
    placeholder_hubs: int
    with_existing_url: int
    kept_edits: bool


def unique_id(base: str, used: set[str]) -> str:
    candidate, number = base, 1
    while candidate in used:
        number += 1
        candidate = f"{base}-{number}"
    used.add(candidate)
    return candidate


def _known_ids(niche: Niche, old_rows: list[dict]) -> dict[str, str]:
    """Page ids that already exist, by normalized main keyword (the CSV wins over the map)."""
    known: dict[str, str] = {}
    if niche.paths.topical_map.exists():
        data = mapio.load_map(niche.paths.topical_map)
        known = {normalize_text(p["main_keyword"]): p["id"] for _, _, p in mapio.iter_pages(data)}
    return {**known, **{normalize_text(cell(r, "main_keyword")): cell(r, "page_id")
                        for r in old_rows if cell(r, "page_id")}}


def _page_ids(plans: list[dict], known: dict[str, str], reserved: set[str]) -> list[str]:
    ids = [known.get(normalize_text(p["main_keyword"])) for p in plans]
    used = {*reserved, *(i for i in ids if i)}
    return [
        i or unique_id(slugify_ascii(plan["main_keyword"]) or FALLBACK_SLUG, used)
        for i, plan in zip(ids, plans, strict=True)
    ]


def _type_cells(niche: Niche) -> tuple[str, str]:
    """(content_type, content_format) for a placeholder hub."""
    content_type = "hub" if niche.supports("hub") else niche.default_content_type
    return content_type, (tx.DEFAULT_FORMAT if content_type in tx.TYPES_WITH_FORMATS else "")


def _plan_row(plan: dict, page_id: str, url: str) -> dict:
    info = plan["classification"]
    volume, difficulty = plan.get("search_volume"), plan.get("keyword_difficulty")
    return {
        "page_id": page_id, "main_keyword": plan["main_keyword"],
        "secondary_keywords": join_cell(plan["secondary_keywords"]),
        "search_volume": "" if volume is None else str(volume),
        "keyword_difficulty": "" if difficulty is None else str(difficulty),
        "content_type": info["content_type"], "content_format": info["content_format"] or "",
        "content_angle": info["content_angle"] or "", "intent": info["intent"],
        "confidence": str(info["confidence"]), "related_pages": "", "existing_url": url,
        "source": plan["source"], "notes": plan["notes"], "decision": KEEP, **IMPORT_BLANKS,
    }


def _pillar_names(groups, plans, old_by_kw) -> list[tuple[str, str]]:
    """(pillar_id, pillar_title) per group: the human's names when a member is already in map.csv."""
    used: set[str] = set()
    adopted = []
    for group in groups:
        old = next((old_by_kw[k] for k in (normalize_text(plans[i]["main_keyword"]) for i in group.members)
                    if k in old_by_kw and cell(old_by_kw[k], "pillar_id")), None)
        adopted.append((cell(old, "pillar_id"), cell(old, "pillar_title")) if old else ("", ""))
        used.update(pid for pid, _ in adopted if pid)
    names = []
    for group, (pid, title) in zip(groups, adopted, strict=True):
        if not pid:
            pid = GENERAL_ID if not group.phrase else slugify_ascii(group.title) or "pillar"
            pid = unique_id(pid, used)
        names.append((pid, title or (group.title if group.phrase else GENERAL_TITLE)))
    return names


def _cluster(group, keyword: str, pillar_id: str, seen: dict[str, tuple[str, str]], used: set[str]):
    """(cluster_id, cluster_title); the same word always gives the same cluster inside a pillar."""
    if not group.phrase:
        return f"{pillar_id}-misc", MISC_TITLE
    key, word = mapgroup.cluster_of(keyword, group.phrase)
    if key not in seen:
        base = f"{pillar_id}-{(slugify_ascii(word) or 'x') if key else MAIN_CLUSTER}"
        seen[key] = (unique_id(base, used), word or MAIN_TITLE)
    return seen[key]


def _group_rows(group, names, plans, ids, urls, cluster_used: set[str]) -> list[dict]:
    pillar_id, pillar_title = names
    volumes = [plans[i].get("search_volume") or 0 for i in group.members]
    median = statistics.median(volumes) if volumes else 0
    seen: dict[str, tuple[str, str]] = {}
    rows = []
    for index in group.members:
        plan = plans[index]
        cluster_id, cluster_title = _cluster(group, plan["main_keyword"], pillar_id, seen, cluster_used)
        is_hub = index == group.hub
        role = HUB if is_hub else ("core" if (plan.get("search_volume") or 0) >= median else "supporting")
        rows.append({**_plan_row(plan, ids[index], urls.get(ids[index], "")), "pillar_id": pillar_id,
                     "pillar_title": pillar_title, "cluster_id": cluster_id, "cluster_title": cluster_title,
                     "role": role})
    return rows


def _overlay(row: dict, old: dict | None, claimed: set[str]) -> dict:
    """The fresh row with the human's edits from the previous map.csv applied. Secondary keywords the
    row gained since (gap merges) stay, unless one now belongs to a page of the plan (`claimed`)."""
    if old is None:
        return row
    merged = {**row, **{f: cell(old, f) for f in EDIT_FIELDS if cell(old, f) or f in ("related_pages", "notes")}}
    merged["existing_url"] = cell(old, "existing_url") or row["existing_url"]
    merged["decision"] = cell(old, "decision").lower() or KEEP
    gained = [k for k in split_cell(old.get("secondary_keywords")) if normalize_text(k) not in claimed]
    merged["secondary_keywords"] = join_cell([*split_cell(row["secondary_keywords"]), *gained])
    return merged


def _placeholder(niche: Niche, pillar_id: str, title: str, used: set[str]) -> dict:
    content_type, content_format = _type_cells(niche)
    return {
        "page_id": unique_id(f"{pillar_id}-hub", used), "main_keyword": title, "secondary_keywords": "",
        "search_volume": "", "keyword_difficulty": "", "content_type": content_type,
        "content_format": content_format, "content_angle": "",
        "intent": tx.intent_for(content_type, content_format, niche.custom_intents), "confidence": "0",
        "pillar_id": pillar_id, "pillar_title": title, "cluster_id": f"{pillar_id}-{MAIN_CLUSTER}",
        "cluster_title": MAIN_TITLE, "role": HUB, "related_pages": "", "existing_url": "", "source": "manual",
        "notes": PLACEHOLDER_NOTES, "decision": KEEP, **IMPORT_BLANKS,
    }


def _is_placeholder(row: dict) -> bool:
    return cell(row, "source") == "manual" and cell(row, "page_id") == f"{cell(row, 'pillar_id')}-hub"


def _ensure_hubs(rows: list[dict], niche: Niche) -> list[dict]:
    """Exactly one kept hub per pillar: add a placeholder when missing, drop a placeholder that a real hub replaced."""
    used = {cell(r, "page_id") for r in rows}
    result = list(rows)
    for pillar_id in dict.fromkeys(cell(r, "pillar_id") for r in rows):
        members = [r for r in kept_rows(rows) if cell(r, "pillar_id") == pillar_id]
        hubs = [r for r in members if cell(r, "role") == HUB]
        if members and not hubs:
            title = next((cell(r, "pillar_title") for r in members if cell(r, "pillar_title")), pillar_id)
            first = next(i for i, r in enumerate(result) if cell(r, "pillar_id") == pillar_id)
            result.insert(first, _placeholder(niche, pillar_id, title, used))
        elif len(hubs) > 1:
            result = [r for r in result if not (r in hubs and _is_placeholder(r))]
    return result


def draft_rows(niche: Niche) -> list[dict]:
    """The proposed decisions/map.csv rows for the approved validation decisions."""
    plans = decisions.approved_pages(niche)
    path = map_csv_path(niche)
    old_rows = read_csv(path)
    old_by_kw = {normalize_text(cell(r, "main_keyword")): r for r in old_rows}
    approved = {normalize_text(p["main_keyword"]) for p in plans}
    claimed = approved | {normalize_text(k) for p in plans for k in p["secondary_keywords"]}
    carried = [r for r in old_rows if cell(r, "source") in CARRIED_SOURCES and normalize_text(
        cell(r, "main_keyword")) not in approved]
    ids = _page_ids(plans, _known_ids(niche, old_rows), {cell(r, "page_id") for r in carried})
    pages = [{"page_id": i, "main_keyword": p["main_keyword"]} for i, p in zip(ids, plans, strict=True)]
    urls = {m["page_id"]: m["url"] for m in inventory.match_pages(pages, inventory.load_inventory(niche))}
    groups = mapgroup.group_pages(plans)
    rows, cluster_used = [], {cell(r, "cluster_id") for r in carried}
    for group, names in zip(groups, _pillar_names(groups, plans, old_by_kw), strict=True):
        rows += [_overlay(r, old_by_kw.get(normalize_text(r["main_keyword"])), claimed)
                 for r in _group_rows(group, names, plans, ids, urls, cluster_used)]
    return _ensure_hubs([*rows, *carried], niche)


def write_draft(niche: Niche) -> DraftSummary:
    """Write decisions/map.csv (keeping edits from an earlier draft) and count what it holds."""
    existed = map_csv_path(niche).exists()
    rows = draft_rows(niche)
    write_csv(map_csv_path(niche), rows, MAP_COLUMNS)
    return DraftSummary(
        rows=len(rows), pillars=len({cell(r, "pillar_id") for r in rows}),
        placeholder_hubs=sum(1 for r in rows if _is_placeholder(r)),
        with_existing_url=sum(1 for r in rows if cell(r, "existing_url")), kept_edits=existed,
    )
