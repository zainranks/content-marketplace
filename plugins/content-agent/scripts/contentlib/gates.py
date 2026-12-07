"""Human approval gates (the ✋ steps in the plan).

An approval is tied to the exact content of the file that was approved: if the decision file
changes afterwards, the approval no longer counts and the next stage refuses to run. Line endings are
not content: an approval made on one machine holds on another whose git checks files out with CRLF.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from contentlib.errors import GateNotApproved, UserFixableError
from contentlib.niche import Niche, NichePaths, checked_page_id
from contentlib.store import content_digest, now_iso, read_json, write_json

FILE_GATES = ("validation", "map", "gap")
BRIEF_PREFIX = "brief:"
TEMPLATE_PREFIX = "template:"
INTERVIEW_PREFIX = "interview:"
ALL_PENDING = "all-pending"  # `interview:all-pending` is a request to approve several pages, never a gate
ANSWERS_SUFFIX = ".answers.json"
# files besides the decision file that a gate's follow-up reads: an approval records their digests so a
# script that builds on the approval can tell the inputs changed afterwards (`inputs_changed`)
VALIDATION_INPUTS = {"imports/mastersheet.json": lambda paths: paths.import_json,
                     "runs/validation/records.json": lambda paths: paths.runs / "validation" / "records.json"}

# gate name (the part before ':') -> check that raises UserFixableError when the file is not
# ready to be approved. Owners register theirs when their command module is imported.
_PRECHECKS: dict[str, Callable[[Niche, str], None]] = {}


def register_precheck(gate_name: str, check: Callable[[Niche, str], None]) -> None:
    _PRECHECKS[gate_name] = check


def run_precheck(niche: Niche, gate: str) -> None:
    check = _PRECHECKS.get(gate.split(":", 1)[0])
    if check is not None:
        check(niche, gate)


def gate_file(paths: NichePaths, gate: str) -> Path:
    """The file a human approves for this gate."""
    if gate in FILE_GATES:
        return paths.decisions / f"{gate}.csv"
    if gate.startswith(BRIEF_PREFIX) and gate[len(BRIEF_PREFIX):]:
        return paths.brief_json(gate[len(BRIEF_PREFIX):])
    if gate.startswith(TEMPLATE_PREFIX) and gate[len(TEMPLATE_PREFIX):]:
        return paths.template(gate[len(TEMPLATE_PREFIX):])
    if gate == f"{INTERVIEW_PREFIX}{ALL_PENDING}":
        raise UserFixableError(f"'{gate}' is not one gate: it approves every page with pending answers, one by one")
    if gate.startswith(INTERVIEW_PREFIX) and gate[len(INTERVIEW_PREFIX):]:
        return paths.answers(gate[len(INTERVIEW_PREFIX):])
    raise UserFixableError(
        f"Unknown gate '{gate}'. Use one of: {', '.join(FILE_GATES)}, brief:<page-id>, interview:<page-id> "
        f"(or interview:{ALL_PENDING}) or template:<name>"
    )


def _records(paths: NichePaths) -> dict:
    return read_json(paths.approvals, default={}) or {}


def _input_digests(paths: NichePaths, gate: str) -> dict:
    """{"inputs": {name: digest}} of the extra files that exist for `validation`; nothing for other gates."""
    if gate != "validation":
        return {}
    found = {name: content_digest(where(paths)) for name, where in VALIDATION_INPUTS.items() if where(paths).exists()}
    return {"inputs": found} if found else {}


def inputs_changed(paths: NichePaths, gate: str) -> list[str]:
    """Names of the input files that differ from what the approval of `gate` saw (new, changed or gone)."""
    recorded = (_records(paths).get(gate) or {}).get("inputs") or {}
    current = {name: content_digest(where(paths)) for name, where in VALIDATION_INPUTS.items()
               if gate == "validation" and where(paths).exists()}
    return sorted(name for name in {*recorded, *current} if recorded.get(name) != current.get(name))


def approve(paths: NichePaths, gate: str, by: str, note: str = "") -> dict:
    target = gate_file(paths, gate)
    if not by or not by.strip():
        raise UserFixableError("An approval needs the approver's name: pass --by \"<name>\"")
    if not target.exists():
        raise UserFixableError(f"Nothing to approve for '{gate}': {target.name} does not exist yet")
    record = {"by": by.strip(), "at": now_iso(), "note": note, "file": target.name, "sha256": content_digest(target),
              **_input_digests(paths, gate)}
    write_json(paths.approvals, {**_records(paths), gate: record})
    return record


def record_auto(paths: NichePaths, gate: str, by_reason: str, expected_sha256: str | None = None,
                requires: dict[str, str] | None = None) -> dict:
    """An approval a script records because an earlier human approval covers it (same shape, `auto`: true).
    It is tied to the file's hash like a human one, so editing the file afterwards invalidates it.
    `expected_sha256`: the digest of the file the script checked; refused if the file differs now.
    `requires`: {gate: sha256 of that gate's approved file}; the approval stops counting when that approval
    is gone or its file changed."""
    target = gate_file(paths, gate)
    if not target.exists():
        raise UserFixableError(f"Nothing to approve for '{gate}': {target.name} does not exist yet")
    digest = content_digest(target)
    if expected_sha256 is not None and digest != expected_sha256:
        raise UserFixableError(f"{target.name} changed while it was being checked, so '{gate}' was not approved: "
                               "run the command again.")
    record = {"by": by_reason, "at": now_iso(), "note": "", "file": target.name, "sha256": digest, "auto": True,
              **({"requires": dict(requires)} if requires else {})}
    write_json(paths.approvals, {**_records(paths), gate: record})
    return record


def approval(paths: NichePaths, gate: str) -> dict | None:
    """The approval record, or None when there is none, the approved file changed since, or (automatic
    approvals) an approval it depends on is gone or changed."""
    target = gate_file(paths, gate)
    record = _records(paths).get(gate)
    if not record or not target.exists() or record.get("sha256") != content_digest(target):
        return None
    for dependency, digest in (record.get("requires") or {}).items():
        covering = approval(paths, dependency)
        if covering is None or covering.get("sha256") != digest:
            return None
    return record


def require(paths: NichePaths, gate: str) -> None:
    if approval(paths, gate) is None:
        target = gate_file(paths, gate)
        raise GateNotApproved(
            f"The '{gate}' gate is not approved (or {target.name} changed after approval). "
            f"A human must review {target.name}, then run: content-agent approve {gate} --by \"<name>\""
        )


def revoke(paths: NichePaths, gate: str) -> None:
    gate_file(paths, gate)
    write_json(paths.approvals, {name: rec for name, rec in _records(paths).items() if name != gate})


def all_approvals(paths: NichePaths) -> dict:
    """Current state of every gate: the valid record, or None."""
    state: dict[str, dict | None] = {gate: approval(paths, gate) for gate in FILE_GATES}
    for gate in _records(paths):
        if gate.startswith((BRIEF_PREFIX, TEMPLATE_PREFIX, INTERVIEW_PREFIX)):
            state[gate] = approval(paths, gate)
    return state


def pending_interviews(paths: NichePaths) -> list[str]:
    """Page ids that have an answers file and no valid `interview:` approval, sorted."""
    found = (name[:-len(ANSWERS_SUFFIX)] for name in sorted(p.name for p in paths.briefs.glob(f"*{ANSWERS_SUFFIX}")))
    return [page for page in found if _is_page_id(page) and approval(paths, f"{INTERVIEW_PREFIX}{page}") is None]


def _is_page_id(name: str) -> bool:
    try:
        checked_page_id(name)
    except UserFixableError:
        return False
    return name != ALL_PENDING
