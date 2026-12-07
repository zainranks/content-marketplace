"""`template capture | list`: copy the sections of an existing page into a strict format template.

Reading the page is free: it is fetched directly (through `safefetch`), not through the paid content
parsing, because the template needs the page's HTML. Nothing here spends, so there is no --approve-cost.
"""
from __future__ import annotations

import argparse

from contentlib import gates, onpage, pagetemplate
from contentlib.cli.common import emit, niche_from_args
from contentlib.errors import UserFixableError
from contentlib.store import split_front_matter, write_text


def _capture(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    target = niche.paths.template(args.name)
    if target.exists():
        raise UserFixableError(
            f"{target} already exists. Choose another --name, or delete it first (a person's edits are in it)."
        )
    html = onpage.load_page(args.url)
    if not html:
        raise UserFixableError(
            f"could not read {args.url} as an HTML page (it is blocked, not a public http(s) address, or not HTML). "
            "Check the address and retry."
        )
    write_text(target, pagetemplate.capture(html, args.name))
    meta, _ = split_front_matter(target.read_text(encoding="utf-8"), target.name)
    emit(f"Captured {len(meta['sections'])} section(s) from {args.url} into formats/{target.name}.")
    emit(f"Next: edit the purposes in formats/{target.name}, map a URL prefix to '{args.name}' in niche.md "
         "(page_templates), then a person approves it:")
    emit(f'! content-agent approve template:{args.name} --by "<name>"')
    return 0


def _list(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    names = pagetemplate.template_names(niche)
    if not names:
        emit("No templates yet. Create one: content-agent template capture <url> --name <name>")
        return 0
    for name in names:
        meta, _ = split_front_matter(niche.paths.template(name).read_text(encoding="utf-8"), name)
        record = gates.approval(niche.paths, f"{gates.TEMPLATE_PREFIX}{name}")
        state = f"approved by {record['by']} at {record['at']}" if record else "NOT approved"
        emit(f"{name}: {len(meta['sections'])} sections, {state}")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    template = subparsers.add_parser("template", help="capture and list strict page templates for money pages")
    sub = template.add_subparsers(dest="template_command", metavar="<action>", required=True)
    capture = sub.add_parser("capture", help="copy the sections of an existing page into formats/<name>.md")
    capture.add_argument("url", help="the page whose sections to copy")
    capture.add_argument("--name", required=True, help="template name, for example course-page")
    capture.set_defaults(handler=_capture)
    listing = sub.add_parser("list", help="show the templates and whether a person approved them")
    listing.set_defaults(handler=_list)
