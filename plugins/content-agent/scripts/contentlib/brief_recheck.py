"""Step 1 of a brief (plan §4-E): is the page's classification still what the SERP shows?

`classification_check` compares a fresh reading with the stored one (see `reading`). When they
agree the map is stamped with the new date. When they do not, nothing changes until a person
decides: `reclassify` adopts what the SERP shows, `keep` stays with the planned kind. Either way
the reading is recorded, so the same SERP is not reported again.
"""
from __future__ import annotations

from contentlib import mapio, reading, store
from contentlib import taxonomy as tx
from contentlib.errors import UserFixableError
from contentlib.maprows import MAP_COLUMNS, cell, map_csv_path
from contentlib.niche import Niche

REASON_REFRESH = "refresh"
REASON_STALE = "stale"
REASON_REWRITE = "needs_rewrite"
REASON_UNMEASURED = "unmeasured"  # the kind was typed in by hand: no SERP reading stands behind it yet
REASON_FRESH = "fresh"
RECLASSIFY, KEEP = "reclassify", "keep"
NO_SNIPPET = "none"
CLASSIFICATION_KEYS = ("intent", "content_type", "content_format", "content_angle", "confidence",
                       "serp_features", "featured_snippet", "classified_at")
SNAPSHOT_KEYS = ("intent", "content_type", "content_format", "content_angle", "confidence", "classified_at",
                 reading.OBSERVED_KEY)


def recheck_reason(page: dict, refresh: bool, max_age_days: int, today: str | None = None) -> str:
    """Why the SERP must be looked at again, or `fresh` when the stored classification still stands."""
    if refresh:
        return REASON_REFRESH
    if page["status"] == "needs_rewrite":
        return REASON_REWRITE
    if reading.never_measured(page["classification"]):
        return REASON_UNMEASURED
    try:
        age = store.days_since(page["classification"]["classified_at"], today)
    except (KeyError, ValueError):
        return REASON_STALE
    return REASON_STALE if age > max_age_days else REASON_FRESH


def _snapshot(classification: dict) -> dict:
    return {key: classification.get(key) for key in SNAPSHOT_KEYS}


def classification_check(page: dict, record: dict, reason: str) -> dict:
    """The `classification_check` block of data.json (nothing is written here)."""
    previous = page["classification"]
    if reason == REASON_FRESH:
        return {"checked": False, "reason": reason, "checked_at": None, "outcome": reading.SAME, "changed": False,
                "needs_human": False, "map_updated": False, "previous": _snapshot(previous),
                "current": _snapshot(previous)}
    found = record["classification"]
    outcome = reading.compare(previous, found)
    return {"checked": True, "reason": reason, "checked_at": store.now_iso(), "outcome": outcome,
            "changed": outcome == reading.CHANGED,
            "needs_human": outcome in (reading.CHANGED, reading.UNSETTLED), "map_updated": False,
            "previous": _snapshot(previous),
            "current": {**{key: found.get(key) for key in CLASSIFICATION_KEYS}, "status": found["status"]}}


def apply_fresh_classification(niche: Niche, map_data: dict, page_id: str, record: dict, check: dict,
                               today: str | None = None) -> dict:
    """Nothing for a person to decide: record the fresh reading in the map. Otherwise leave the map
    alone. Returns the check with `map_updated` filled in."""
    if not check["checked"] or check["needs_human"]:
        return check
    page = mapio.find_page(map_data, page_id)
    stamped = reading.stamped(page["classification"], record["classification"], today or store.today_iso())
    updated = mapio.update_page(map_data, page_id, {"classification": stamped})
    mapio.save_map(niche.paths.topical_map, updated, known_types=niche.known_types)
    return {**check, "map_updated": True}


def _shown(found: dict) -> str:
    return tx.page_kind(found.get("content_type") or "?", found.get("content_format"))


def needs_decision(check: dict) -> bool:
    """True when the check found something a person must settle and nobody has yet."""
    return bool(check.get("needs_human")) and not check.get("resolved")


def warnings_for(check: dict, page_id: str = "<page>") -> list[str]:
    """What a person must decide after the re-check, as one message (empty when there is nothing)."""
    if not needs_decision(check):
        return []
    now, before = check.get("current") or {}, check.get("previous") or {}
    keep = f"`content-agent brief keep {page_id} --by NAME` stays with the planned kind"
    if check.get("changed"):
        expected = before.get(reading.OBSERVED_KEY) or _shown(before)
        return [f"classification check: the SERP now shows {_shown(now)} (it showed {expected}; the map plans "
                f"{_shown(before)}). The map was NOT changed. A person must decide: `content-agent brief "
                f"reclassify {page_id} --by NAME` adopts what the SERP shows, {keep}."]
    return [f"classification check: the SERP is no longer clear ({now.get('status')}). The map was NOT changed. "
            f"A person must decide: {keep} (or look again later with `content-agent brief data {page_id} "
            "--refresh`)."]


def _open_check(niche: Niche, page_id: str, by: str) -> tuple[dict, dict]:
    """(data.json, its unsettled classification check) for a decision by `by`."""
    if not by or not by.strip():
        raise UserFixableError('This decision is recorded under a name: pass --by "<name>"')
    data = store.read_json(niche.paths.brief_data(page_id))
    if not isinstance(data, dict) or "classification_check" not in data:
        raise UserFixableError(f"No research for '{page_id}': run `content-agent brief data {page_id}` first.")
    return data, data["classification_check"]


def _decided(niche: Niche, page_id: str, data: dict, decision: str, by: str, note: str, day: str) -> None:
    resolved = {"decision": decision, "by": by.strip(), "at": day, "note": note}
    check = {**data["classification_check"], "resolved": resolved, "map_updated": True}
    store.write_json(niche.paths.brief_data(page_id), {**data, "classification_check": check})


def _page_or_error(map_data: dict, page_id: str) -> dict:
    page = mapio.find_page(map_data, page_id)
    if page is None:
        raise UserFixableError(f"Page '{page_id}' is not in the topical map")
    return page


def _save_decision(niche: Niche, map_data: dict, page_id: str, classification: dict, by: str, summary: str,
                   day: str) -> None:
    """The page's classification after a person's decision, with the decision in its history."""
    updated = mapio.update_page(map_data, page_id, {"classification": classification})
    noted = mapio.add_note(updated, page_id, by=by.strip(), note=summary.strip(), today=day)
    mapio.save_map(niche.paths.topical_map, noted, known_types=niche.known_types)


def _mirror_kind(niche: Niche, page_id: str, new: dict) -> bool:
    """Write the new kind into the page's row of decisions/map.csv (the map is rebuilt from that file).
    The file changes, so its approval no longer counts and a person approves the map again."""
    path = map_csv_path(niche)
    rows = store.read_csv(path) if path.exists() else []
    if not any(cell(row, "page_id") == page_id for row in rows):
        return False
    changed = {"content_type": new["content_type"], "content_format": new["content_format"] or "",
               "content_angle": new["content_angle"] or "", "intent": new["intent"],
               "confidence": str(new["confidence"])}
    store.write_csv(path, [{**row, **changed} if cell(row, "page_id") == page_id else row for row in rows],
                    list(rows[0]) if rows else MAP_COLUMNS)
    return True


def reclassify(niche: Niche, page_id: str, by: str, note: str = "", today: str | None = None) -> dict:
    """Adopt the kind the SERP shows now: {"classification", "map_csv_updated"}."""
    data, check = _open_check(niche, page_id, by)
    if not check.get("changed") or check["current"].get("status") != reading.CLEAR_STATUS or check.get("resolved"):
        raise UserFixableError(
            f"Nothing to apply for '{page_id}': the check found no clear change of page type (or it was "
            "already settled). Run `brief data --refresh` to look at the SERP again.")
    map_data = mapio.load_map(niche.paths.topical_map)
    page = _page_or_error(map_data, page_id)
    current = check["current"]
    if not niche.supports(current["content_type"]):
        raise UserFixableError(
            f"This niche does not support '{current['content_type']}' pages (see supported_types in niche.md), "
            f"so the new classification cannot be applied. Keep the planned one (`content-agent brief keep "
            f"{page_id} --by NAME`) or change niche.md first.")
    day = today or store.today_iso()
    values = {key: current.get(key) for key in CLASSIFICATION_KEYS}
    new = {**values, "featured_snippet": values["featured_snippet"] or NO_SNIPPET,
           "serp_features": list(values["serp_features"] or []), "classified_at": day,
           reading.OBSERVED_KEY: _shown(current)}
    summary = f"reclassified {_shown(page['classification'])} -> {_shown(new)}. {note}"
    _save_decision(niche, map_data, page_id, new, by, summary, day)
    _decided(niche, page_id, data, RECLASSIFY, by, note, day)
    return {"classification": new, "map_csv_updated": _mirror_kind(niche, page_id, new)}


def keep(niche: Niche, page_id: str, by: str, note: str = "", today: str | None = None) -> dict:
    """Stay with the planned kind although the SERP shows something else; the reading is recorded so
    the same SERP is not reported again. Returns the page's classification."""
    data, check = _open_check(niche, page_id, by)
    if not needs_decision(check):
        raise UserFixableError(f"Nothing to decide for '{page_id}': the SERP check found nothing a person must "
                               "settle (or it was settled already).")
    map_data = mapio.load_map(niche.paths.topical_map)
    page = _page_or_error(map_data, page_id)
    day = today or store.today_iso()
    current = check["current"]
    stamped = reading.stamped(page["classification"], current, day)
    seen = stamped[reading.OBSERVED_KEY] or f"no clear kind ({current.get('status')})"
    summary = f"kept {_shown(page['classification'])} although the SERP shows {seen}. {note}"
    _save_decision(niche, map_data, page_id, stamped, by, summary, day)
    _decided(niche, page_id, data, KEEP, by, note, day)
    return stamped
