"""A person's answer to an Intent Shift finding (plan 5.6): the page stays as it is.

The other answer is a new brief (`brief data`, then `brief reclassify` or `brief keep`). Whichever
is given ends up in the page's classification, so a finding is open exactly while the map still
disagrees with the reading the audit took: nothing else has to be kept in step.
"""
from __future__ import annotations

from contentlib import mapio, reading
from contentlib.coverage import RECHECK_COMMAND
from contentlib.coverage_intent import MOVED
from contentlib.coverage_report import render_report
from contentlib.coverage_run import REPORT_FILE, audit_path, last_recheck, stored_audit
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.store import today_iso, write_json, write_text

KEEP = "keep"
OPEN_OUTCOMES = (reading.CHANGED, reading.UNSETTLED)


def _still_open(data: dict, finding: dict) -> bool:
    page = mapio.find_page(data, finding["id"])
    return page is not None and reading.compare(page["classification"], finding["reading"]) in OPEN_OUTCOMES


def open_findings(niche: Niche) -> list[dict]:
    """The findings of the last SERP re-check that no person has answered yet."""
    section = last_recheck(niche)
    if section is None or not niche.paths.topical_map.exists():
        return []
    data = mapio.load_map(niche.paths.topical_map)
    return [finding for finding in [*section["shifted"], *section["unsettled"]] if _still_open(data, finding)]


def _remember(niche: Niche, page_id: str, decision: dict) -> None:
    """Show the decision in the audit file and its report (the map already holds its effect)."""
    audit = stored_audit(niche)
    section = audit["intent_shift"]
    updated = {**audit, "intent_shift": {**section, "decided": {**section.get("decided", {}), page_id: decision}}}
    write_json(audit_path(niche), updated)
    write_text(niche.paths.reports / REPORT_FILE, render_report(updated))


def keep(niche: Niche, page_id: str, by: str, note: str = "", today: str | None = None) -> dict:
    """The page stays the kind it is although the SERP shows something else. The reading is recorded,
    so the same SERP is not reported again; a page the audit moved to `needs_rewrite` is published
    again. Returns {"status", "classification"}."""
    actor = (by or "").strip()
    if not actor:
        raise UserFixableError('This decision is recorded under a name: pass --by "<name>"')
    if last_recheck(niche) is None:
        raise UserFixableError("No SERP re-check has been run yet, so there is nothing to decide. "
                               f"Run: {RECHECK_COMMAND}")
    finding = next((found for found in open_findings(niche) if found["id"] == page_id), None)
    if finding is None:
        raise UserFixableError(f"Nothing to decide for '{page_id}': the last SERP re-check has no open finding "
                               "for it (see reports/coverage.md).")
    day = today or today_iso()
    data = mapio.load_map(niche.paths.topical_map)
    page = mapio.find_page(data, page_id)
    stamped = reading.stamped(page["classification"], finding["reading"], day)
    seen = stamped[reading.OBSERVED_KEY] or f"no clear kind ({finding['reading'].get('status')})"
    summary = f"kept {reading.kind_of(stamped)} although the SERP shows {seen}. {note}".strip()
    updated = mapio.update_page(data, page_id, {"classification": stamped})
    if finding.get("action") == MOVED and page["status"] == MOVED:
        updated = mapio.set_status(updated, page_id, "published", by=actor, note=summary, today=day)
    else:
        updated = mapio.add_note(updated, page_id, by=actor, note=summary, today=day)
    saved = mapio.save_map(niche.paths.topical_map, updated, known_types=niche.known_types)
    _remember(niche, page_id, {"decision": KEEP, "by": actor, "at": day, "note": note})
    return {"status": mapio.find_page(saved, page_id)["status"], "classification": stamped}
