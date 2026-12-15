"""`pack <page> --for <role>`: one file (in parts when long) with every input of one agent."""
from __future__ import annotations

import argparse

from contentlib import packs
from contentlib.cli.common import emit, emit_json, niche_from_args


def _pack(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    paths = packs.build_pack(niche, args.page, args.role)
    chars = sum(len(path.read_text(encoding="utf-8")) for path in paths)
    if args.json:
        emit_json({"page_id": args.page, "role": args.role, "paths": [str(path) for path in paths], "chars": chars})
        return 0
    emit(f"Pack for the {args.role} of {args.page}: {len(paths)} part(s), {chars} characters.")
    for path in paths:
        emit(f"  {path}")
    emit("Give the agent these paths; it reads every part in one message.")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    command = subparsers.add_parser("pack", help="write one file with everything an agent reads for a page")
    command.add_argument("page", help="page id")
    command.add_argument("--for", dest="role", required=True, choices=packs.ROLES, help="the agent the pack is for")
    command.add_argument("--json", action="store_true")
    command.set_defaults(handler=_pack)
