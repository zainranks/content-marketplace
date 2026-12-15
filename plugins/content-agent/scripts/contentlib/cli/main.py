"""Entry point: `content-agent [--niche DIR] <command> ...`.

Exit codes: 0 ok · 1 unexpected error · 2 fix the input and retry · 3 cost approval needed ·
4 DataForSEO account problem · 5 a human approval gate is still open.
"""
from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from contentlib.cli import (
    brief_cmd,
    calibrate_cmd,
    coverage_cmd,
    doctor_cmd,
    evals_cmd,
    factcheck_cmd,
    gap_cmd,
    gates_cmd,
    import_cmd,
    inventory_cmd,
    map_cmd,
    niche_cmd,
    pack_cmd,
    publish_cmd,
    review_cmd,
    status_cmd,
    template_cmd,
    validate_cmd,
)
from contentlib.errors import ContentError

COMMAND_MODULES = (
    niche_cmd, doctor_cmd, inventory_cmd, validate_cmd, calibrate_cmd, gates_cmd, map_cmd, gap_cmd,
    brief_cmd, review_cmd, factcheck_cmd, publish_cmd, coverage_cmd, status_cmd, evals_cmd, import_cmd,
    template_cmd, pack_cmd,
)
USAGE_EXIT_CODE = 2
NICHE_OPTION = "--niche"


class Parser(argparse.ArgumentParser):
    """A parser that reads every option exactly as it is written.

    argparse accepts any unambiguous prefix of a long option (`--nic` for `--niche`) unless told not
    to. The plugin's guard reads a command line before it runs, so both must agree on what was typed.
    The sub-parsers are built from this class too, so the rule holds at every level.
    """

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **{**kwargs, "allow_abbrev": False})


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(
        prog="content-agent",
        description="Content Agent: SERP-driven keyword validation, topical map, briefs and review scoring.",
    )
    parser.add_argument(NICHE_OPTION,
                        help="niche folder (default: nearest folder above the current one with niche.md)")
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")
    for module in COMMAND_MODULES:
        module.register(subparsers)
    return parser


def _force_utf8(stream: object) -> None:
    """Keywords and reports are Arabic: the output must not depend on the terminal's locale
    (a Windows code page or LANG=C would make every command fail on the first Arabic word)."""
    encoding = (getattr(stream, "encoding", "") or "").lower().replace("-", "").replace("_", "")
    reconfigure = getattr(stream, "reconfigure", None)
    if encoding != "utf8" and callable(reconfigure):
        reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _force_utf8(sys.stdout)
    _force_utf8(sys.stderr)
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


def main_for(command: Sequence[str], argv: Sequence[str]) -> int:
    """Run one fixed command for a script that wraps it: `--niche DIR` may come anywhere in `argv`."""
    front: list[str] = []
    rest: list[str] = []
    items = list(argv)
    while items:
        item = items.pop(0)
        if item == NICHE_OPTION and items:
            front += [item, items.pop(0)]
        elif item.startswith(f"{NICHE_OPTION}="):
            front.append(item)
        else:
            rest.append(item)
    return main([*front, *command, *rest])
