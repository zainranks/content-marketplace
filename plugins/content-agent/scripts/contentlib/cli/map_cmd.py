"""`map` commands: draft, build, validate, show, next, set-status (plan 4-C)."""
from __future__ import annotations

import argparse

from contentlib import applied, gates, mapbuild, mapimport, mapio, priority
from contentlib.cli.common import emit, emit_json, niche_from_args
from contentlib.errors import UserFixableError
from contentlib.maprows import map_csv_path
from contentlib.niche import Niche
from contentlib.store import read_csv

gates.register_precheck("map", mapbuild.precheck)


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" + ("" if number == 1 else "s")


def _load(niche: Niche) -> dict:
    return mapio.load_map(niche.paths.topical_map)


def _draft(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    summary = mapbuild.write_draft(niche)
    applied.record(niche, "map_draft")
    emit(
        f"Drafted {_count(summary.rows, 'row')} in {_count(summary.pillars, 'pillar')} -> {map_csv_path(niche)} "
        f"({_count(summary.placeholder_hubs, 'placeholder hub')}, "
        f"{_count(summary.with_existing_url, 'row')} matched to an existing page)."
    )
    if summary.kept_edits:
        emit("Your earlier edits in map.csv were kept; new pages were added and unapproved ones removed.")
    emit("Next: review decisions/map.csv (pillars, clusters, roles, hubs, related_pages), then a human runs "
         "`content-agent approve map --by \"<name>\"` and you run `content-agent map build`.")
    return 0


def _build(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    before = mapio.page_ids(_load(niche)) if niche.paths.topical_map.exists() else set()
    data = mapbuild.build_map(niche, allow_remove=args.allow_remove)
    mapio.save_map(niche.paths.topical_map, data, known_types=niche.known_types)
    applied.record(niche, "map_build")
    after = mapio.page_ids(data)
    emit(f"Built topical-map.json: {_count(len(after), 'page')} in {_count(len(data['pillars']), 'pillar')}.")
    if before - after:
        emit("removed: " + ", ".join(sorted(before - after)))
    emit("Next: `content-agent map next` shows the page to brief first.")
    return 0


def _from_import(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    summary = mapimport.run(niche, replace=args.replace)
    if args.json:
        emit_json(summary)
        return 0
    emit(f"Built topical-map.json from the imported sheet: {_count(summary['pages'], 'page')} in "
         f"{_count(summary['pillars'], 'pillar')} ({summary['rewrites']} live, to rewrite). "
         f"decisions/{summary['map_csv']} was written and approved automatically.")
    for move in summary["redirects"]:
        emit(f"suggested redirect: {move['from']} -> {move['to']}")
    emit("Next: `content-agent map next` shows the page to brief first.")
    return 0


def _validate(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    csv_path, problems, checked = map_csv_path(niche), [], []
    if csv_path.exists():
        rows = read_csv(csv_path)
        problems += [f"map.csv: {p}" for p in mapbuild.check_rows(rows, niche)]
        checked.append(f"map.csv ({_count(len(rows), 'row')})")
    if niche.paths.topical_map.exists():
        data = mapio.load_map(niche.paths.topical_map)
        problems += [f"topical-map.json: {p}" for p in mapio.validate_map(data, niche.known_types)]
        checked.append(f"topical-map.json ({_count(len(mapio.page_ids(data)), 'page')})")
    if not checked:
        raise UserFixableError("Nothing to validate yet: run `content-agent map draft` first.")
    if problems:
        raise UserFixableError("Problems found:\n  - " + "\n  - ".join(problems))
    emit("No problems in " + " and ".join(checked) + ".")
    return 0


def _line(page: dict) -> str:
    info = page["classification"]
    kind = info["content_type"] + (f"/{info['content_format']}" if info.get("content_format") else "")
    volume = "-" if page.get("search_volume") is None else str(page["search_volume"])
    return f"{page['priority']:>3}  {page['id']}  {page['status']}  {kind}  {volume}  {page['main_keyword']}"


def _show(args: argparse.Namespace) -> int:
    pages = priority.ordered_pages(_load(niche_from_args(args)), status=args.status, pillar=args.pillar)
    if args.json:
        emit_json(pages)
    elif not pages:
        emit("No pages match.")
    for page in [] if args.json else pages:
        emit(_line(page))
    return 0


def _next(args: argparse.Namespace) -> int:
    best = priority.next_page(_load(niche_from_args(args)))
    if args.json:
        emit_json(best)
    elif best is None:
        emit("No page is waiting for a brief: nothing is planned or needs_rewrite.")
    else:
        emit(f"Next: {best['id']} - {best['main_keyword']} (priority {best['priority']}, {best['status']}, "
             f"{best['classification']['content_type']})")
    return 0


def _set_status(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    data = _load(niche)
    page = mapio.find_page(data, args.page)
    previous = page["status"] if page else "?"
    updated = mapio.set_status(data, args.page, args.status, by=args.by, note=args.note or "", url=args.url)
    mapio.save_map(niche.paths.topical_map, updated, known_types=niche.known_types)
    emit(f"{args.page}: {previous} -> {args.status} (by {args.by})")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("map", help="topical map: draft, build, from-import, validate, show, next, set-status"
    )
    commands = group.add_subparsers(dest="map_command", metavar="<map command>", required=True)

    commands.add_parser("draft", help="propose decisions/map.csv from the approved keywords").set_defaults(
        handler=_draft)
    build = commands.add_parser("build", help="build topical-map.json from the approved map.csv")
    build.add_argument("--allow-remove", action="store_true", help="also delete in-progress or live pages")
    build.set_defaults(handler=_build)
    imported = commands.add_parser("from-import", help="build the map from the approved imported mastersheet")
    imported.add_argument("--json", action="store_true")
    imported.add_argument("--replace", action="store_true",
                          help="overwrite a map.csv a person edited or approved (the person's choice)")
    imported.set_defaults(handler=_from_import)
    commands.add_parser("validate", help="check map.csv and topical-map.json").set_defaults(handler=_validate)

    show = commands.add_parser("show", help="list pages by priority")
    show.add_argument("--json", action="store_true")
    show.add_argument("--status", help="only pages with this status")
    show.add_argument("--pillar", help="only pages of this pillar id")
    show.set_defaults(handler=_show)

    following = commands.add_parser("next", help="the best page to brief next")
    following.add_argument("--json", action="store_true")
    following.set_defaults(handler=_next)

    status = commands.add_parser("set-status", help="move a page to a new status")
    status.add_argument("page")
    status.add_argument("status")
    status.add_argument("--by", required=True, help="who made the change")
    status.add_argument("--note", help="why")
    status.add_argument("--url", help="live URL (needed for published / needs_rewrite)")
    status.set_defaults(handler=_set_status)
