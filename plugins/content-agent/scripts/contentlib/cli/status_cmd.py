"""`status`: the dashboard an agent or a person reads to know where the niche stands."""
from __future__ import annotations

import argparse

from contentlib import status
from contentlib.cli.common import emit, emit_json, niche_from_args


def _gate_line(gates: dict) -> str:
    parts = [f"{name} {'approved' if state['approved'] else 'open'}" for name, state in gates.items()]
    return "Gates: " + " · ".join(parts)


def _pages_line(pages: dict) -> str:
    shown = " · ".join(f"{name} {count}" for name, count in pages["by_status"].items() if count)
    return f"Pages: {pages['total']}" + (f" ({shown})" if shown else "")


def _calibration_line(calibration: dict) -> str:
    if not calibration["done"]:
        return "Calibration: not scored yet"
    agreement = calibration["agreement"]
    shown = "no agreement figure" if agreement is None else f"agreement {round(agreement * 100)}%"
    return f"Calibration: {'passed' if calibration['passed'] else 'not passed'}, {shown}"


def _status(args: argparse.Namespace) -> int:
    found = status.build_status(niche_from_args(args))
    if args.json:
        emit_json(found)
        return 0
    emit(f"Niche: {found['niche']}")
    emit(_pages_line(found["pages"]))
    emit(_gate_line(found["gates"]))
    if found["briefs_waiting_approval"]:
        emit("Briefs waiting for approval: " + ", ".join(found["briefs_waiting_approval"]))
    emit(_calibration_line(found["calibration"]))
    spent = found["spend"]
    emit(f"Spend: ${spent['total_cost']:.2f} in {spent['total_calls']} paid call(s)")
    if not found["next"]:
        emit("Next: nothing pending.")
        return 0
    emit("Next:")
    for number, item in enumerate(found["next"], start=1):
        emit(f"  {number}. {item['action']}: {item['command']}")
        emit(f"     why: {item['why']}")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("status", help="dashboard: statuses, gates, spend, next actions")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(handler=_status)
