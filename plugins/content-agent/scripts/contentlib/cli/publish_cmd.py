"""`export PAGE` and `publish PAGE --url URL --by NAME`."""
from __future__ import annotations

import argparse

from contentlib import export
from contentlib.cli.common import emit, niche_from_args, warn


def _export(args: argparse.Namespace) -> int:
    path, unresolved = export.export_page(niche_from_args(args), args.page)
    emit(f"Exported {path}")
    if unresolved:
        emit("Links to pages that are not published yet (kept as plain text): " + ", ".join(unresolved))
    return 0


def _publish(args: argparse.Namespace) -> int:
    result = export.publish(niche_from_args(args), args.page, args.url, by=args.by)
    emit(f"{result['page_id']} is published at {result['url']}")
    emit("Re-exported: " + ", ".join(result["reexported"]))
    if result["warning"]:
        warn(result["warning"])
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    exporter = subparsers.add_parser("export", help="write the publish-ready file of a reviewed page")
    exporter.add_argument("page", help="page id")
    exporter.set_defaults(handler=_export)

    publisher = subparsers.add_parser("publish", help="record the live URL of a page")
    publisher.add_argument("page", help="page id")
    publisher.add_argument("--url", required=True, help="the live address of the page")
    publisher.add_argument("--by", required=True, help="who published it")
    publisher.set_defaults(handler=_publish)
