"""`approve <gate> --by NAME` and `gates`: the human approval steps.

Before an approval is recorded, the module that owns the gate checks that the file is complete
(see gates.register_precheck). Approving a brief also moves its page to `briefed`.
"""
from __future__ import annotations

import argparse

from contentlib import gates, mapio
from contentlib.cli.common import emit, emit_json, niche_from_args
from contentlib.niche import Niche

STATUSES_READY_FOR_BRIEF = ("planned", "needs_rewrite")


def _mark_briefed(niche: Niche, gate: str, by: str) -> None:
    page_id = gate[len(gates.BRIEF_PREFIX):]
    data = mapio.load_map(niche.paths.topical_map)
    page = mapio.find_page(data, page_id)
    if page is not None and page["status"] in STATUSES_READY_FOR_BRIEF:
        briefed = mapio.set_status(data, page_id, "briefed", by=by, note="brief approved")
        mapio.save_map(niche.paths.topical_map, briefed)


def _approve(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    gates.gate_file(niche.paths, args.gate)
    gates.run_precheck(niche, args.gate)
    record = gates.approve(niche.paths, args.gate, by=args.by, note=args.note or "")
    if args.gate.startswith(gates.BRIEF_PREFIX) and niche.paths.topical_map.exists():
        _mark_briefed(niche, args.gate, record["by"])
    emit(f"Approved '{args.gate}' by {record['by']} at {record['at']} ({record['file']})")
    return 0


def _gates(args: argparse.Namespace) -> int:
    state = gates.all_approvals(niche_from_args(args).paths)
    if args.json:
        emit_json(state)
        return 0
    for gate, record in state.items():
        emit(f"{gate}: " + (f"approved by {record['by']} at {record['at']}" if record else "NOT approved"))
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    approve = subparsers.add_parser("approve", help="record a human approval for a gate")
    approve.add_argument("gate", help="validation | map | gap | brief:<page-id> | template:<name>")
    approve.add_argument("--by", required=True, help="name of the person approving")
    approve.add_argument("--note", help="optional note")
    approve.set_defaults(handler=_approve)

    listing = subparsers.add_parser("gates", help="show which approval gates are open")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(handler=_gates)
