"""`inventory` commands: fetch (sitemap), import (CSV export) and match (existing pages vs the plan)."""
from __future__ import annotations

import argparse
from pathlib import Path

from contentlib import inventory
from contentlib.cli.common import emit, niche_from_args
from contentlib.errors import UserFixableError
from contentlib.store import write_text

# Replaced in tests; the real download happens only here.
FETCH = inventory.default_fetch
REPORT_NAME = "inventory-match.md"


def _saved(niche, rows: list[dict]) -> int:
    inventory.save_inventory(niche, rows)
    emit(f"Saved {len(rows)} pages to {niche.paths.inventory.name}. Next: `content-agent inventory match`.")
    return 0


def _fetch(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    url = args.sitemap or f"https://{niche.domain}/sitemap.xml"
    return _saved(niche, inventory.fetch_sitemap(url, FETCH))


def _import(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    return _saved(niche, inventory.import_csv(Path(args.file)))


def _match(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    pages = inventory.planned_pages(niche)
    rows = inventory.load_inventory(niche)
    if not rows:
        raise UserFixableError("No inventory yet. Run `content-agent inventory fetch` or `inventory import FILE`.")
    matches = inventory.match_pages(pages, rows)
    write_text(niche.paths.reports / REPORT_NAME, inventory.match_report(matches, len(pages)))
    for match in matches:
        emit(f"{match['page_id']}  {match['url']}  (score {match['score']})  {match['main_keyword']}")
    emit(f"{len(matches)} of {len(pages)} planned pages already exist. Report: reports/{REPORT_NAME}")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("inventory", help="existing site pages: fetch, import, match")
    commands = group.add_subparsers(dest="inventory_command", metavar="<inventory command>", required=True)

    fetch = commands.add_parser("fetch", help="read the sitemap into inventory.csv")
    fetch.add_argument("--sitemap", help="sitemap URL (default: https://<niche domain>/sitemap.xml)")
    fetch.set_defaults(handler=_fetch)

    imported = commands.add_parser("import", help="read a crawler / WordPress CSV export into inventory.csv")
    imported.add_argument("file", help="CSV with a url (or Address) column and optionally a title column")
    imported.set_defaults(handler=_import)

    commands.add_parser("match", help="match planned pages to existing ones").set_defaults(handler=_match)
