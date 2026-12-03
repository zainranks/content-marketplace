"""`gap` commands: the content gap against the competitors in niche.md (plan §4-D).

fetch finds and validates the candidates, the review commands shared with `validate` settle the
unclear ones, place gives a new page its pillar and cluster, and promote applies the approved file.
"""
from __future__ import annotations

import argparse

from contentlib import gap, gap_promote, gates, validate
from contentlib.cli import common, validate_cmd
from contentlib.cli.common import emit, emit_json, niche_from_args

gates.register_precheck(gap.GAP.gate, gap_promote.precheck)

PLACE_HINT = ('Give each one a place: content-agent gap place "<keyword>" --pillar <pillar_id> '
              '--cluster <cluster_id> --by agent --reason "..."')
PROMOTE_HINT = 'content-agent gap promote --by "<name>" (the new pages enter the map as proposed)'
MAP_HINT = ('decisions/map.csv has the change, so the map needs a new approval: a person reviews it, then types: '
            '! content-agent approve map --by "<name>" — after that: content-agent map build')


def _estimate(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    plan = gap.estimate(niche, common.make_fetcher(niche), args.refresh, args.limit)
    return validate_cmd.show_estimate(args, ("competitors", len(niche.competitors)), plan, gap.GAP)


def _emit_unplaced(waiting: list[str]) -> None:
    if not waiting:
        emit("Every new page has a place in the map.")
        return
    emit(f"{len(waiting)} new page(s) still without a place in the map (pillar_id / cluster_id): "
         f"{', '.join(waiting)}")
    emit(PLACE_HINT)


def _fetch(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    state = gap.fetch(niche, common.make_fetcher(niche), approve_cost=args.approve_cost, refresh=args.refresh,
                      limit=args.limit)
    summary = {**validate.summarize(state, gap.GAP), "competitors": state["competitors"], "found": state["found"],
               "unplaced": gap_promote.unplaced(niche)}
    if args.json:
        emit_json(summary)
        return 0
    found = summary["found"]
    emit(f"Compared with {len(summary['competitors'])} competitor(s): {', '.join(summary['competitors'])}.")
    emit(f"{found['competitor_keywords']} keyword(s) they rank for and the site does not — left out: "
         f"already covered: {found['already_covered']} · brand: {found['brand']} · "
         f"low volume: {found['low_volume']} · over the cap: {found['over_cap']}")
    validate_cmd.print_summary(summary, gap.GAP)
    _emit_unplaced(summary["unplaced"])
    emit(f"Next: {validate_cmd.approve_hint(gap.GAP)}")
    emit(f"Then: {PROMOTE_HINT}")
    return 0


def _place(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    row = gap_promote.place(niche, args.keyword, args.pillar, args.cluster, by=args.by, reason=args.reason)
    emit(f"{row['keyword']} → {row['pillar_id']} / {row['cluster_id']} (by {args.by}).")
    waiting = gap_promote.unplaced(niche)
    _emit_unplaced(waiting)
    if not waiting:
        emit(f"Next: {validate_cmd.approve_hint(gap.GAP)}")
    return 0


def _promote(args: argparse.Namespace) -> int:
    outcome = gap_promote.promote(niche_from_args(args), by=args.by)
    if args.json:
        emit_json(outcome)
        return 0
    if not any(outcome.values()):
        emit("Nothing new: the approved gap decisions are already in the map.")
        return 0
    if outcome["added"]:
        emit(f"{len(outcome['added'])} new page(s) entered the map as proposed: {', '.join(outcome['added'])}")
    for page_id, keywords in outcome["joined"].items():
        emit(f"{page_id} gained {len(keywords)} secondary keyword(s): {', '.join(keywords)}")
    if outcome["dismissed"]:
        emit(f"{len(outcome['dismissed'])} keyword(s) dismissed (they are not proposed again): "
             f"{', '.join(outcome['dismissed'])}")
    if outcome["added"] or outcome["joined"]:
        emit(MAP_HINT)
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("gap", help="content gap against the competitors in niche.md")
    commands = group.add_subparsers(dest="gap_command", metavar="<action>")
    limit_help = "keywords to ask for per competitor (default 200)"

    estimate = commands.add_parser("estimate", help="what a run would request and cost")
    validate_cmd.add_run_options(estimate, limit_help)
    estimate.set_defaults(handler=_estimate)

    fetch = commands.add_parser("fetch", help="competitor keywords the map lacks, validated against the map")
    validate_cmd.add_run_options(fetch, limit_help)
    fetch.add_argument("--approve-cost", action="store_true", help="the user agreed to the estimated cost")
    fetch.set_defaults(handler=_fetch)

    validate_cmd.add_review_commands(commands, gap.GAP)

    place = commands.add_parser("place", help="give a new page its pillar and cluster in decisions/gap.csv")
    place.add_argument("keyword")
    place.add_argument("--pillar", required=True, help="id of an existing pillar")
    place.add_argument("--cluster", required=True, help="id of a cluster of that pillar, or a new cluster id")
    place.add_argument("--by", required=True, help="'agent' or the person's name")
    place.add_argument("--reason", required=True, help="why it belongs there, in one sentence")
    place.set_defaults(handler=_place)

    promote = commands.add_parser("promote", help="apply the approved gap.csv: new pages enter the map as proposed")
    promote.add_argument("--by", required=True, help="name of the person applying the gap")
    promote.add_argument("--json", action="store_true")
    promote.set_defaults(handler=_promote)
