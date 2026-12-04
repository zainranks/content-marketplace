"""The human side of the content gap (plan §4-D): checking decisions/gap.csv before its approval and
applying it afterwards.

New pages enter topical-map.json as `proposed` and are mirrored into decisions/map.csv, which reopens
the `map` gate: the next approved `map build` keeps them and moves them to `planned`. Everything is
derived from the approved file and the files as they are now, so running `promote` again changes
nothing, and a run that stopped halfway is completed by the next one.
"""
from __future__ import annotations

import copy
from pathlib import Path

from contentlib import applied, decisions, gap, gates, inventory, links, mapio, priority
from contentlib.errors import UserFixableError
from contentlib.mapdraft import unique_id
from contentlib.maprows import KEEP, MAP_COLUMNS, cell, is_slug, join_cell, map_csv_path, split_cell
from contentlib.niche import Niche
from contentlib.store import now_iso, read_csv, read_json, today_iso, write_csv, write_json
from contentlib.textutils import normalize_text, slugify_ascii

ROLE = "supporting"
STATUS = "proposed"
SOURCE = "gap"
SNIPPET_NONE = "none"
FALLBACK_SLUG = "page"
PLACEMENTS_FILE = "placements.json"  # who gave each new page its place, and why


def _keywords_of(data: dict) -> frozenset[str]:
    return frozenset(normalize_text(page["main_keyword"]) for _, _, page in mapio.iter_pages(data))


def _is_new_page(row: dict) -> bool:
    try:
        decision = decisions.parse_decision(row.get("decision"))
    except UserFixableError:
        return False  # an unreadable decision is reported by decisions.check_rows
    return decision is not None and decision.kind in decisions.PAGE_KINDS


def _misplaced(pillar_id: str, cluster_id: str, pillars: list[str], owners: dict[str, str]) -> list[str]:
    """What is wrong with a place in the map: the pillar must exist, the cluster be its own or a new id."""
    problems = []
    if pillar_id not in pillars:
        problems.append(f"pillar_id '{pillar_id}' is not a pillar of the map (pillars: {', '.join(pillars)})")
    if not is_slug(cluster_id):
        problems.append(f"cluster_id '{cluster_id}' must be lowercase letters, digits and hyphens")
    elif owners.get(cluster_id, pillar_id) != pillar_id:
        problems.append(f"cluster '{cluster_id}' belongs to pillar '{owners[cluster_id]}', not to '{pillar_id}'")
    return problems


def _reviewed_places(rows: list[dict], data: dict) -> tuple[list[str], dict[str, str]]:
    """(what is wrong with the places of the new pages, the pillar of every cluster once they are in)."""
    pillars = sorted(pillar["id"] for pillar in data["pillars"])
    owners = {cluster["id"]: pillar["id"] for pillar in data["pillars"] for cluster in pillar["clusters"]}
    problems: list[str] = []
    for row in rows:
        if not _is_new_page(row):
            continue
        pillar_id, cluster_id = cell(row, "pillar_id"), cell(row, "cluster_id")
        issues = _misplaced(pillar_id, cluster_id, pillars, owners)
        problems += [f"'{cell(row, 'keyword')}': {issue}" for issue in issues]
        if not issues:
            owners = {**owners, cluster_id: pillar_id}  # the first row that names a new cluster claims it
    return problems, owners


def _placement_problems(rows: list[dict], data: dict) -> list[str]:
    """Every new page needs an existing pillar and a cluster of that pillar (an existing one or a new id)."""
    return _reviewed_places(rows, data)[0]


def _gap_file(niche: Niche, gate: str = gap.GAP.gate) -> Path:
    path = gates.gate_file(niche.paths, gate)
    if not path.exists():
        raise UserFixableError(f"{path.name} does not exist yet. Run `content-agent gap fetch` first.")
    return path


def precheck(niche: Niche, gate: str) -> None:
    """Refuse the `gap` approval while gap.csv has open decisions or new pages without a place in the map."""
    path = _gap_file(niche, gate)
    rows, data = read_csv(path), mapio.load_map(niche.paths.topical_map)
    problems = [*decisions.check_rows(rows, niche.known_types, _keywords_of(data)), *_placement_problems(rows, data)]
    if problems:
        raise UserFixableError(f"{path.name} is not ready to approve:\n  - " + "\n  - ".join(problems))


def unplaced(niche: Niche) -> list[str]:
    """The keywords of gap.csv that become pages and have no pillar or no cluster yet, in file order."""
    rows = read_csv(gates.gate_file(niche.paths, gap.GAP.gate))
    return [cell(row, "keyword") for row in rows
            if _is_new_page(row) and not (cell(row, "pillar_id") and cell(row, "cluster_id"))]


def place(niche: Niche, keyword: str, pillar_id: str, cluster_id: str, by: str, reason: str) -> dict:
    """Write the place of a new page into gap.csv, where a person reviews it before approving the file,
    and log who chose it and why. Returns the row as it now stands."""
    actor, why = (by or "").strip(), (reason or "").strip()
    if not actor:
        raise UserFixableError('a place records who chose it: pass --by agent or --by "<name>"')
    if not why:
        raise UserFixableError("a place needs a reason (--reason), so the person approving the file can judge it")
    path = _gap_file(niche)
    rows, data = read_csv(path), mapio.load_map(niche.paths.topical_map)
    wanted = normalize_text(keyword)
    index = next((i for i, row in enumerate(rows) if normalize_text(cell(row, "keyword")) == wanted), None)
    if index is None:
        raise UserFixableError(f"'{keyword}' is not in decisions/{path.name}. Check the spelling against the file.")
    pillar, cluster = (pillar_id or "").strip(), (cluster_id or "").strip()
    _, owners = _reviewed_places([row for i, row in enumerate(rows) if i != index], data)
    problems = _misplaced(pillar, cluster, sorted(entry["id"] for entry in data["pillars"]), owners)
    if problems:
        raise UserFixableError(f"'{keyword}' cannot go there: " + "; ".join(problems))
    placed = {**rows[index], "pillar_id": pillar, "cluster_id": cluster}
    write_csv(path, [*rows[:index], placed, *rows[index + 1:]], list(rows[index]))
    log_path = niche.paths.runs / gap.GAP.gate / PLACEMENTS_FILE
    entry = {"keyword": cell(placed, "keyword"), "pillar_id": pillar, "cluster_id": cluster, "by": actor,
             "reason": why, "at": now_iso()}
    write_json(log_path, [*(read_json(log_path, default=[]) or []), entry])
    return placed


def _map_rows(niche: Niche) -> list[dict]:
    path = map_csv_path(niche)
    if not path.exists():
        raise UserFixableError(
            f"decisions/{path.name} is missing. The map is rebuilt from that file, so the new pages must be "
            "written into it too: restore it or run `content-agent map draft`, then promote again.")
    return read_csv(path)


def _new_page(plan: dict, row: dict, page_id: str, existing_url: str | None, by: str) -> dict:
    found = plan["classification"]
    note = f"content gap ({cell(row, 'competitors') or 'competitors'})"
    return {
        "id": page_id, "main_keyword": plan["main_keyword"], "secondary_keywords": list(plan["secondary_keywords"]),
        "search_volume": plan["search_volume"], "keyword_difficulty": plan["keyword_difficulty"],
        "classification": {**found, "featured_snippet": found.get("featured_snippet") or SNIPPET_NONE},
        "role": ROLE, "priority": 1, "links_to": [], "status": STATUS, "url": None, "existing_url": existing_url,
        "source": SOURCE, "notes": plan["notes"],
        "history": [{"at": today_iso(), "from": "", "to": STATUS, "by": by, "note": note}],
    }


def _insert(data: dict, page: dict, pillar_id: str, cluster_id: str) -> None:
    """Put a page into its cluster, opening the cluster at the end of its pillar when it is new.
    Changes `data` in place: callers pass their own copy."""
    pillar = next(entry for entry in data["pillars"] if entry["id"] == pillar_id)
    cluster = next((entry for entry in pillar["clusters"] if entry["id"] == cluster_id), None)
    if cluster is None:
        cluster = {"id": cluster_id, "title": page["main_keyword"], "pages": []}
        pillar["clusters"].append(cluster)
    cluster["pages"].append(page)


def _with_pages(niche: Niche, data: dict, plans: list[dict], gap_rows: list[dict], map_rows: list[dict],
                by: str) -> tuple[dict, list[str]]:
    """A new map with the approved pages that neither the map nor map.csv knows yet, and their ids."""
    updated = copy.deepcopy(data)
    rows = {normalize_text(cell(row, "keyword")): row for row in gap_rows}
    handled = _keywords_of(data) | {normalize_text(cell(row, "main_keyword")) for row in map_rows}
    taken = mapio.page_ids(data) | {cell(row, "page_id") for row in map_rows}
    site_pages = inventory.load_inventory(niche)
    added = []
    for plan in plans:
        key = normalize_text(plan["main_keyword"])
        if key in handled:
            continue
        page_id = unique_id(slugify_ascii(plan["main_keyword"]) or FALLBACK_SLUG, taken)
        match = inventory.match_pages([{"page_id": page_id, "main_keyword": plan["main_keyword"]}], site_pages)
        page = _new_page(plan, rows[key], page_id, match[0]["url"] if match else None, by)
        _insert(updated, page, cell(rows[key], "pillar_id"), cell(rows[key], "cluster_id"))
        added.append(page_id)
    return updated, added


def _with_joins(data: dict, joined: dict[str, list[str]]) -> tuple[dict, dict[str, list[str]]]:
    """A new map in which the merged keywords are secondary keywords of their page, and what was added."""
    updated = copy.deepcopy(data)
    pages = {normalize_text(page["main_keyword"]): page for _, _, page in mapio.iter_pages(updated)}
    added: dict[str, list[str]] = {}
    for target, keywords in joined.items():
        page = pages.get(normalize_text(target))
        if page is None:
            raise UserFixableError(f"merge target '{target}' is not a page of the map any more")
        known = {normalize_text(keyword) for keyword in (page["main_keyword"], *page["secondary_keywords"])}
        fresh = [keyword for keyword in dict.fromkeys(keywords) if normalize_text(keyword) not in known]
        if fresh:
            page["secondary_keywords"] = [*page["secondary_keywords"], *fresh]
            added[page["id"]] = fresh
    return updated, added


def _text(value: object) -> str:
    return "" if value is None else str(value)


def _map_row(page: dict, pillar: dict, cluster: dict) -> dict:
    found = page["classification"]
    return {
        "page_id": page["id"], "main_keyword": page["main_keyword"],
        "secondary_keywords": join_cell(page["secondary_keywords"]),
        "search_volume": _text(page.get("search_volume")), "keyword_difficulty": _text(page.get("keyword_difficulty")),
        "content_type": found["content_type"], "content_format": found["content_format"] or "",
        "content_angle": found["content_angle"] or "", "intent": found["intent"],
        "confidence": str(found["confidence"]), "pillar_id": pillar["id"], "pillar_title": pillar["title"],
        "cluster_id": cluster["id"], "cluster_title": cluster.get("title") or "", "role": page.get("role") or ROLE,
        "related_pages": "", "existing_url": page.get("existing_url") or "", "source": page.get("source") or SOURCE,
        "notes": page.get("notes") or "", "decision": KEEP,
    }


def _mirrored(map_rows: list[dict], data: dict, plan: decisions.ApprovedPlan) -> list[dict]:
    """decisions/map.csv with a row for every approved gap page of the map and the merged keywords on
    their pages' rows."""
    located = {normalize_text(page["main_keyword"]): (pillar, cluster, page)
               for pillar, cluster, page in mapio.iter_pages(data)}
    rows = [dict(row) for row in map_rows]
    listed = {cell(row, "page_id") for row in rows} | {normalize_text(cell(row, "main_keyword")) for row in rows}
    for wanted in plan.pages:
        place = located.get(normalize_text(wanted["main_keyword"]))
        if place is not None and not {place[2]["id"], normalize_text(place[2]["main_keyword"])} & listed:
            rows.append(_map_row(place[2], place[0], place[1]))
    by_id = {cell(row, "page_id"): row for row in rows}
    for target, keywords in plan.joined.items():
        place = located.get(normalize_text(target))
        row = by_id.get(place[2]["id"]) if place else None
        if row is not None:
            current = split_cell(row.get("secondary_keywords"))
            known = {normalize_text(keyword) for keyword in current}
            fresh = [keyword for keyword in dict.fromkeys(keywords) if normalize_text(keyword) not in known]
            row["secondary_keywords"] = join_cell([*current, *fresh])
    return rows


def _remember_dismissed(niche: Niche, keywords: list[str]) -> None:
    known = gap.dismissed(niche)
    seen = {normalize_text(keyword) for keyword in known}
    fresh = [keyword for keyword in dict.fromkeys(keywords) if normalize_text(keyword) not in seen]
    if fresh:
        write_json(gap.dismissed_path(niche), [*known, *fresh])


def promote(niche: Niche, by: str) -> dict:
    """Apply the approved gap decisions: new pages enter the map as `proposed`, merged keywords join
    their page, dismissed keywords are remembered. Returns what this run added."""
    actor = (by or "").strip()
    if not actor:
        raise UserFixableError('promote records who applied the gap: pass --by "<name>"')
    data = mapio.load_map(niche.paths.topical_map)
    plan = decisions.approved_plan(niche, gap.GAP.gate, _keywords_of(data))
    gap_rows = read_csv(gates.gate_file(niche.paths, gap.GAP.gate))
    problems = _placement_problems(gap_rows, data)
    if problems:
        raise UserFixableError("gap.csv no longer fits the map:\n  - " + "\n  - ".join(problems))
    map_rows = _map_rows(niche)
    with_pages, added = _with_pages(niche, data, plan.pages, gap_rows, map_rows, actor)
    current, joined = _with_joins(with_pages, plan.joined)
    if added or joined:
        ranked = links.compute_links(priority.apply_priorities(current))
        current = mapio.save_map(niche.paths.topical_map, ranked, known_types=niche.known_types)
    mirrored = _mirrored(map_rows, current, plan)
    if mirrored != map_rows:
        write_csv(map_csv_path(niche), mirrored, MAP_COLUMNS)
    _remember_dismissed(niche, plan.dismissed)
    applied.record(niche, "gap_promote")
    return {"added": added, "joined": joined, "dismissed": list(plan.dismissed)}
