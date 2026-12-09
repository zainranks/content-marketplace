"""`import mastersheet`: read the agency keyword mastersheet into keywords-input.csv (free)."""
from __future__ import annotations

import argparse

from contentlib import importer
from contentlib.cli.common import emit, emit_json, niche_from_args, split_csv_arg


def _mastersheet(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    summary = importer.run(niche, args.source, tuple(split_csv_arg(args.tabs)), replace=args.replace)
    if args.json:
        emit_json(summary)
        return 0
    for tab, count in summary["per_tab"].items():
        emit(f"{tab}: {count} pages")
    skipped = len(summary["skipped_urls"]) + len(summary["notes"])
    emit(f"Imported {summary['pages']} pages into {niche.paths.keywords_input.name}; "
         f"{skipped} skipped or merged, {len(summary['unknown_roles'])} with no page role. "
         f"Report: {summary['report']}")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("import", help="import a keyword mastersheet into the niche")
    commands = group.add_subparsers(dest="import_command", metavar="<import command>", required=True)
    sheet = commands.add_parser("mastersheet", help="xlsx path, Google Sheets link or URL -> keywords-input.csv")
    sheet.add_argument("source", help="an .xlsx file, or a Google Sheets / .xlsx link")
    sheet.add_argument("--tabs", help="only these tabs, comma separated (default: every tab not skipped)")
    sheet.add_argument("--replace", action="store_true",
                       help="overwrite keywords-input.csv even if it holds rows typed by hand")
    sheet.add_argument("--json", action="store_true", help="print the summary as JSON")
    sheet.set_defaults(handler=_mastersheet)
