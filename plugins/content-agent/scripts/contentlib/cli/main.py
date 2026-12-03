"""Entry point: `content-agent [--niche DIR] <command> ...`.

Exit codes: 0 ok · 1 unexpected error · 2 fix the input and retry · 3 cost approval needed ·
4 DataForSEO account problem · 5 a human approval gate is still open.
"""
from __future__ import annotations

import argparse
import sys

from contentlib.cli import (
    brief_cmd,
    calibrate_cmd,
    coverage_cmd,
    doctor_cmd,
    evals_cmd,
    factcheck_cmd,
    gap_cmd,
    gates_cmd,
    inventory_cmd,
    map_cmd,
    niche_cmd,
    publish_cmd,
    review_cmd,
    status_cmd,
    validate_cmd,
)
from contentlib.errors import ContentError

COMMAND_MODULES = (
    niche_cmd, doctor_cmd, inventory_cmd, validate_cmd, calibrate_cmd, gates_cmd, map_cmd, gap_cmd,
    brief_cmd, review_cmd, factcheck_cmd, publish_cmd, coverage_cmd, status_cmd, evals_cmd,
)
USAGE_EXIT_CODE = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="content-agent",
        description="Content Agent: SERP-driven keyword validation, topical map, briefs and review scoring.",
    )
    parser.add_argument("--niche", help="niche folder (default: nearest folder above the current one with niche.md)")
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")
    for module in COMMAND_MODULES:
        module.register(subparsers)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return USAGE_EXIT_CODE
    try:
        return handler(args) or 0
    except ContentError as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return exc.exit_code
