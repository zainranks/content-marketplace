"""Which approved file a step last ran on, so `status` can tell what still waits to be applied.

Three steps turn an approved decision file into something else: `map draft` (validation.csv),
`map build` (map.csv) and `gap promote` (gap.csv). Each records the digest of the approved file when
it finishes. The step is due again when its gate is approved for other content.
"""
from __future__ import annotations

from pathlib import Path

from contentlib import gates
from contentlib.niche import Niche
from contentlib.store import now_iso, read_json, write_json

STEP_GATES = {"map_draft": "validation", "map_build": "map", "gap_promote": "gap"}
RECORD_FILE = "applied.json"


def _path(niche: Niche) -> Path:
    return niche.paths.runs / RECORD_FILE


def _approval(niche: Niche, step: str) -> dict | None:
    if step not in STEP_GATES:
        raise ValueError(f"unknown step '{step}' (known: {', '.join(STEP_GATES)})")
    return gates.approval(niche.paths, STEP_GATES[step])


def record(niche: Niche, step: str) -> None:
    """Remember that `step` just ran on the approved content of its file."""
    approval = _approval(niche, step)
    if approval is None:
        return
    done = {"gate": STEP_GATES[step], "sha256": approval["sha256"], "at": now_iso()}
    write_json(_path(niche), {**(read_json(_path(niche), default={}) or {}), step: done})


def is_due(niche: Niche, step: str) -> bool:
    """True when the step's file is approved and the step has not run on that content yet."""
    approval = _approval(niche, step)
    if approval is None:
        return False
    done = (read_json(_path(niche), default={}) or {}).get(step) or {}
    return done.get("sha256") != approval["sha256"]
