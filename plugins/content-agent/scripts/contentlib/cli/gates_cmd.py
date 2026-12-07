"""`approve <gate> --by NAME` and `gates`: the human approval steps.

Before an approval is recorded, the module that owns the gate checks that the file is complete
(see gates.register_precheck). Approving a brief also moves its page to `briefed`.
"""
from __future__ import annotations

import argparse

from contentlib import gates, interview
from contentlib.cli.common import emit, emit_json, niche_from_args

gates.register_precheck(interview.GATE, interview.precheck)
ALL_PENDING_GATE = f"{gates.INTERVIEW_PREFIX}{gates.ALL_PENDING}"


def _approve_all_pending(args: argparse.Namespace) -> int:
    approved = interview.approve_all_pending(niche_from_args(args), args.by, args.note or "")
    if not approved:
        emit("No pending interview answers: every page with an answers file is already approved.")
        return 0
    emit(f"Approved the answers of {len(approved)} page(s) by {args.by.strip()}: {', '.join(approved)}")
    return 0


def _approve(args: argparse.Namespace) -> int:
    if args.gate == ALL_PENDING_GATE:
        return _approve_all_pending(args)
    niche = niche_from_args(args)
    gates.gate_file(niche.paths, args.gate)
    gates.run_precheck(niche, args.gate)
    if args.gate.startswith(gates.INTERVIEW_PREFIX):
        record = interview.approve_interview(niche, args.gate[len(gates.INTERVIEW_PREFIX):], args.by,
                                             args.note or "")
    else:
        record = gates.approve(niche.paths, args.gate, by=args.by, note=args.note or "")
    if args.gate.startswith(gates.BRIEF_PREFIX):
        interview.mark_briefed(niche, args.gate[len(gates.BRIEF_PREFIX):], record["by"])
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
    approve.add_argument("gate", help="validation | map | gap | brief:<page-id> | interview:<page-id> | "
                         "interview:all-pending | template:<name>")
    approve.add_argument("--by", required=True, help="name of the person approving")
    approve.add_argument("--note", help="optional note")
    approve.set_defaults(handler=_approve)

    listing = subparsers.add_parser("gates", help="show which approval gates are open")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(handler=_gates)
