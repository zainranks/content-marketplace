"""`status`: where the niche stands, read from its files (nothing is fetched or written)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from contentlib import applied, calibrate, coverage, coverage_decide, gap_promote, gates, mapio, spend, validate
from contentlib import taxonomy as tx
from contentlib.niche import Niche
from contentlib.status_next import BRIEF_STATUSES, Facts, next_actions
from contentlib.store import days_since, read_json, today_iso

BRIEFING_STATUSES = (*BRIEF_STATUSES, "briefed")
TIMESTAMP_KEYS = ("generated_at", "fetched_at", "at")
GAP_RECORDS = ("gap", "records.json")
COVERAGE_AUDIT = ("coverage", "audit.json")


def _gate_state(niche: Niche, gate: str) -> dict:
    record = gates.approval(niche.paths, gate)
    return {"exists": gates.gate_file(niche.paths, gate).exists(), "approved": record is not None,
            "by": record["by"] if record else None, "at": record["at"] if record else None}


def _gates(niche: Niche) -> dict:
    names = [*gates.FILE_GATES, *(g for g in gates.all_approvals(niche.paths) if g.startswith(gates.BRIEF_PREFIX))]
    return {name: _gate_state(niche, name) for name in names}


def _pages(data: dict | None) -> dict:
    if data is None:
        return {"total": 0, "by_status": {}}
    pages = [page for _, _, page in mapio.iter_pages(data)]
    return {"total": len(pages), "by_status": {s: sum(1 for p in pages if p["status"] == s) for s in tx.STATUSES}}


def _brief_pages(niche: Niche, data: dict | None) -> tuple[frozenset[str], list[str]]:
    """(pages that have a brief json, those among them whose brief is not approved)."""
    if data is None:
        return frozenset(), []
    open_pages = [p for _, _, p in mapio.iter_pages(data) if p["status"] in BRIEFING_STATUSES]
    with_brief = [p["id"] for p in open_pages if niche.paths.brief_json(p["id"]).exists()]
    waiting = [page_id for page_id in with_brief
               if gates.approval(niche.paths, f"{gates.BRIEF_PREFIX}{page_id}") is None]
    return frozenset(with_brief), waiting


def _run_age(path: Path, today: str) -> int | None:
    """Days since a run file was produced: its own timestamp, else the file's modification date."""
    if not path.exists():
        return None
    payload = read_json(path)
    stamp = next((payload[k] for k in TIMESTAMP_KEYS if isinstance(payload, dict) and payload.get(k)), None)
    stamp = stamp or datetime.fromtimestamp(path.stat().st_mtime).date().isoformat()
    return max(days_since(str(stamp), today), 0)


def _load_map(niche: Niche) -> dict | None:
    return mapio.load_map(niche.paths.topical_map) if niche.paths.topical_map.exists() else None


def _pages_in(data: dict, status: str) -> list[dict]:
    return [page for _, _, page in mapio.iter_pages(data) if page["status"] == status]


def _stale_live(niche: Niche, data: dict | None, today: str, open_ids: tuple[str, ...]) -> int:
    """Published / written pages whose SERP reading is too old, apart from those a person must answer first."""
    if data is None:
        return 0
    live = {page["id"] for page in coverage.recheck_candidates(data, today, min_age_days=0)} - set(open_ids)
    return sum(1 for stale in coverage.stale_classifications(niche, data, today) if stale["id"] in live)


def _unplaced(niche: Niche, data: dict | None) -> tuple[str, ...]:
    if data is None or not gates.gate_file(niche.paths, "gap").exists():
        return ()
    return tuple(gap_promote.unplaced(niche))


def gather_facts(niche: Niche, today: str, data: dict | None, calibration: dict) -> Facts:
    paths = niche.paths
    brief_files, waiting = _brief_pages(niche, data)
    open_ids = tuple(finding["id"] for finding in coverage_decide.open_findings(niche))
    return Facts(
        niche=niche, keywords=paths.keywords_input.exists(),
        validation_run=validate.state_path(niche).exists(),
        validation_approved=gates.approval(paths, "validation") is not None,
        calibration=calibration, calibration_sheet=calibrate.sheet_path(niche).exists(),
        map_csv=gates.gate_file(paths, "map").exists(), map_approved=gates.approval(paths, "map") is not None,
        data=data, briefs_waiting=waiting, brief_files=brief_files,
        gap_file=gates.gate_file(paths, "gap").exists(), gap_approved=gates.approval(paths, "gap") is not None,
        gap_promote_due=data is not None and applied.is_due(niche, "gap_promote"),
        map_draft_due=gates.gate_file(paths, "map").exists() and applied.is_due(niche, "map_draft"),
        map_build_due=data is not None and applied.is_due(niche, "map_build"),
        gap_unplaced=_unplaced(niche, data), open_findings=open_ids,
        stale_live=_stale_live(niche, data, today, open_ids),
        proposed=0 if data is None else len(_pages_in(data, "proposed")),
        gap_age=_run_age(paths.runs.joinpath(*GAP_RECORDS), today),
        coverage_age=_run_age(paths.runs.joinpath(*COVERAGE_AUDIT), today),
    )


def build_status(niche: Niche, today: str | None = None) -> dict:
    """The dashboard as a plain dict."""
    day = today or today_iso()
    data = _load_map(niche)
    calibration = calibrate.standing(niche)
    facts = gather_facts(niche, day, data, calibration)
    return {
        "niche": niche.name, "pages": _pages(data), "gates": _gates(niche),
        "briefs_waiting_approval": facts.briefs_waiting, "calibration": calibration,
        "spend": spend.summary(niche.paths.spend), "next": next_actions(facts),
    }
