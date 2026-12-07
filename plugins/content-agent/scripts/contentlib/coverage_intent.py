"""Intent Shift (plan 5.6): re-read the SERP of published and written pages and compare what it
shows now with what it showed when the page was last read (see `reading`). Paid: the caller must
have the cost approved.

What happens to a page:
- the SERP shows the same kind     -> the fresh reading is recorded in the map
- the SERP shows another kind      -> a finding. A published page that had an earlier reading goes to
                                      `needs_rewrite`; a written page, or a kind nobody ever set
                                      against a SERP, is only reported
- the SERP shows no clear kind now -> a finding when it used to show one, otherwise only the date moves
A finding is never recorded as seen here: a person decides (`coverage keep`, or a new brief).
"""
from __future__ import annotations

from contentlib import costs, mapio, reading, validate
from contentlib.coverage import RECHECK_COMMAND, recheck_candidates
from contentlib.fetcher import Fetcher
from contentlib.niche import Niche

AUDITOR = "coverage-audit"
ERROR = "error"
MOVED, REPORTED = "needs_rewrite", "reported"
QUIET_OUTCOMES = (reading.SAME, reading.UNCLEAR)  # nothing for a person to decide


def _check_page(niche: Niche, fetcher: Fetcher, page: dict) -> dict:
    record = validate.classify_keyword(niche, fetcher, page["main_keyword"], refresh=True)
    stored, fresh = page["classification"], record["classification"]
    base = {"id": page["id"], "keyword": page["main_keyword"], "page_status": page["status"]}
    if record.get("fetch_error"):
        return {**base, "outcome": ERROR, "message": record["fetch_error"]}
    return {**base, "outcome": reading.compare(stored, fresh), "fresh": fresh,
            "old": reading.observed_before(stored) or reading.kind_of(stored),
            "new": reading.observed_now(fresh), "first_reading": reading.never_measured(stored)}


def _finding(result: dict) -> dict:
    """What the audit keeps about a page a person must look at, with the reading they decide on."""
    return {"id": result["id"], "keyword": result["keyword"], "page_status": result["page_status"],
            "reading": reading.snapshot(result["fresh"])}


def _moved(data: dict, result: dict, today: str) -> tuple[dict, str]:
    """A published page whose earlier reading changed goes to `needs_rewrite`; others are reported."""
    if result["page_status"] != "published" or result["first_reading"]:
        return data, REPORTED
    note = f"intent shift: {result['old']} -> {result['new']}"
    return mapio.set_status(data, result["id"], MOVED, by=AUDITOR, note=note, today=today), MOVED


def _recorded(data: dict, page: dict, fresh: dict, today: str) -> dict:
    stamped = reading.stamped(page["classification"], fresh, today)
    return mapio.update_page(data, page["id"], {"classification": stamped})


def recheck_intent(niche: Niche, fetcher: Fetcher, data: dict, approve_cost: bool, today: str) -> tuple[dict, dict]:
    """(a new map, the `intent_shift` section of the audit). Nothing is saved here."""
    pages = recheck_candidates(data, today, niche.thresholds.serp_cache_ttl_days)
    plan = costs.estimate_serps(len(pages))
    costs.ensure_approved(plan, approve_cost, niche.thresholds.approval_request_threshold)
    updated, shifted, unsettled, errors = data, [], [], {}
    quiet = dict.fromkeys(QUIET_OUTCOMES, 0)
    for page in pages:
        result = _check_page(niche, fetcher, page)
        outcome = result["outcome"]
        if outcome == ERROR:
            errors[result["keyword"]] = result["message"]
        elif outcome == reading.UNSETTLED:
            unsettled.append({**_finding(result), "status": result["fresh"]["status"]})
        elif outcome == reading.CHANGED:
            updated, action = _moved(updated, result, today)
            shifted.append({**_finding(result), "old": result["old"], "new": result["new"], "action": action,
                            "first_reading": result["first_reading"]})
        else:
            quiet[outcome] += 1
            updated = _recorded(updated, page, result["fresh"], today)
    section = {
        "checked": True, "checked_at": today, "due": len(pages), "unchanged": quiet[reading.SAME],
        "unclear": quiet[reading.UNCLEAR], "shifted": shifted, "unsettled": unsettled, "errors": errors,
        "command": RECHECK_COMMAND, "estimate": {"requests": plan.requests, "usd": plan.usd},
    }
    return updated, section
