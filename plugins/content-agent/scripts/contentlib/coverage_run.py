"""`coverage audit` end to end: read the map and drafts, optionally re-check the SERPs, write the
report and the machine-readable audit."""
from __future__ import annotations

from pathlib import Path

from contentlib import mapio
from contentlib.coverage import build_audit
from contentlib.coverage_intent import recheck_intent
from contentlib.coverage_report import render_report
from contentlib.fetcher import Fetcher
from contentlib.niche import Niche
from contentlib.store import read_json, today_iso, write_json, write_text

REPORT_FILE = "coverage.md"


def audit_path(niche: Niche) -> Path:
    return niche.paths.runs / "coverage" / "audit.json"


def stored_audit(niche: Niche) -> dict | None:
    found = read_json(audit_path(niche), default=None)
    return found if isinstance(found, dict) else None


def last_recheck(niche: Niche) -> dict | None:
    """The intent-shift section of the last paid re-check: its findings stay on the table until the
    next re-check replaces them."""
    section = (stored_audit(niche) or {}).get("intent_shift")
    return section if section and section.get("checked") else None


def run_audit(niche: Niche, fetcher: Fetcher | None, approve_cost: bool = False, today: str | None = None) -> dict:
    """The audit dict. With a fetcher the SERPs are re-read (paid): readings are recorded in the map
    and shifted published pages are saved as `needs_rewrite`. Without one nothing is fetched and the
    last re-check's findings are carried over."""
    day = today or today_iso()
    data = mapio.load_map(niche.paths.topical_map)
    if fetcher is None:
        shift = last_recheck(niche)
    else:
        updated, shift = recheck_intent(niche, fetcher, data, approve_cost, day)
        if updated is not data:
            data = mapio.save_map(niche.paths.topical_map, updated, today=day, known_types=niche.known_types)
    audit = build_audit(niche, data, day, shift)
    write_json(audit_path(niche), audit)
    write_text(niche.paths.reports / REPORT_FILE, render_report(audit))
    return audit
