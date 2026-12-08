"""`brief` commands: research, the SERP decision (reclassify / keep), check and render (plan §4-E).

Approving a brief is a human step (`content-agent approve brief:<id> --by NAME`); the completeness
check that runs before it is registered here.
"""
from __future__ import annotations

import argparse

from contentlib import brief, brief_recheck, briefdata, gates, interview, mapio, questions, reading, store
from contentlib import taxonomy as tx
from contentlib.cli import common
from contentlib.cli.common import emit, emit_json, niche_from_args, warn
from contentlib.errors import UserFixableError

gates.register_precheck("brief", brief.precheck)

SUMMARY_HEADINGS = 5


def _data_summary(data: dict) -> None:
    page_id, length = data["page_id"], data["length"]
    emit(f"Researched '{page_id}': {len(data['pages_read'])} page(s) read, "
         + (f"median length {length['median']} words ({length['min']}-{length['max']})."
            if length["pages"] else "no length data."))
    check = data["classification_check"]
    emit("Classification: " + (f"re-checked ({check['reason']}), "
                               + ("the map has the new reading." if check["map_updated"]
                                  else "map left as it was: a person decides.")
                               if check["checked"] else "still fresh, not re-checked."))
    for item in data["common_headings"][:SUMMARY_HEADINGS]:
        emit(f"  shared heading ({item['pages']} pages): {item['text']}")
    emit(f"{len(data['questions'])} question(s), {len(data['terms'])} term candidate(s), "
         f"snippet target {data['snippet_target']['target']} ({data['snippet_target']['source']}).")
    emit(f"File: briefs/{page_id}.data.json")
    emit(f"Next: write briefs/{page_id}.brief.json ({brief.BRIEF_FIELDS_DOC}) after asking the human the "
         f"fixed questions, then `content-agent brief check {page_id}`.")


def _data(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    data = briefdata.run(niche, common.make_fetcher(niche), args.page, approve_cost=args.approve_cost,
                         refresh=args.refresh)
    for message in [*brief_recheck.warnings_for(data["classification_check"], args.page), *data["warnings"]]:
        warn(message)
    if args.json:
        emit_json(data)
    else:
        _data_summary(data)
    return 0


def _kind(classification: dict) -> str:
    return tx.page_kind(classification["content_type"], classification["content_format"]).replace("/", " / ")


def _reclassify(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    result = brief_recheck.reclassify(niche, args.page, args.by, args.note or "")
    emit(f"'{args.page}' is now {_kind(result['classification'])} in the map (by {args.by}).")
    if result["map_csv_updated"]:
        emit("Its row in decisions/map.csv has the new type too, so that file's approval is open again: "
             "a person approves the map again before the next `map build`.")
    emit(f"Next: `content-agent brief data {args.page}` again, because the format may have changed.")
    return 0


def _keep(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    kept = brief_recheck.keep(niche, args.page, args.by, args.note or "")
    seen = kept[reading.OBSERVED_KEY]
    emit(f"'{args.page}' stays {_kind(kept)} (decided by {args.by}); the SERP reading on record is "
         + (seen.replace("/", " / ") if seen else "no clear kind") + ".")
    emit(f"Next: go on with the brief (`content-agent brief check {args.page}`).")
    return 0


def _check(args: argparse.Namespace) -> int:
    result = brief.check(niche_from_args(args), args.page)
    if args.json:
        emit_json(result)
        return 0
    emit(f"Brief '{args.page}': " + ("OK" if result["ok"] else f"{len(result['problems'])} problem(s)"))
    for problem in result["problems"]:
        emit(f"  PROBLEM: {problem}")
    for message in result["warnings"]:
        emit(f"  warning: {message}")
    if not result["ok"]:
        emit("Next: fix the problems in the brief json, then check again.")
    elif not result["rendered"]:
        emit(f"Next: `content-agent brief render {args.page}`, then a person approves it.")
    else:
        emit(f"Next: a person reads briefs/{args.page}.md, then types: "
             f"! content-agent approve brief:{args.page} --by \"<name>\"")
    return 0


def _read_data(niche, page_id: str) -> dict:
    path = niche.paths.brief_data(page_id)
    return questions.require_data(store.read_json(path) if path.exists() else None, page_id)


def _questions(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    map_data = mapio.load_map(niche.paths.topical_map)
    results = []
    for page_id in args.pages:
        page = mapio.find_page(map_data, page_id)
        if page is None:
            raise UserFixableError(f"Page '{page_id}' is not in the topical map (see `content-agent map show`)")
        results.append(questions.for_page(niche, page, _read_data(niche, page_id)))
    if args.json:
        emit_json(results)
        return 0
    for result in results:
        emit(f"{result['page_id']} ({result['page_role']}{', rewrite' if result['update'] else ''}):")
        for item in result["questions"]:
            suggestion = f" [{item['suggestion_source']}: {item['prefill']}]" if item["prefill"] else ""
            label = f" ({item['suggestion_label']})" if item.get("suggestion_label") else ""
            emit(f"  {item['id']}: {item['ask_ar']}{suggestion}{label}")
    return 0


def _render(args: argparse.Namespace) -> int:
    path = brief.render_to_file(niche_from_args(args), args.page)
    emit(f"Wrote {path.parent.name}/{path.name}")
    emit(f"Next: a person reads it, then types: ! content-agent approve brief:{args.page} --by \"<name>\"")
    return 0


def _finalize(args: argparse.Namespace) -> int:
    result = interview.finalize(niche_from_args(args), args.page)
    if args.json:
        emit_json(result)
        return 0
    emit(f"Brief '{args.page}' approved automatically: it matches the answers {result['interview_by']} approved.")
    emit(f"Rendered {result['brief_md']}; the page is briefed. Next: `content-agent review run {args.page}` "
         "once the draft is written.")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("brief", help="research, check and render a page brief")
    commands = group.add_subparsers(dest="brief_command", metavar="<action>")

    data = commands.add_parser("data", help="SERP, shared headings, terms and questions for one page")
    data.add_argument("page", help="page id from the topical map")
    data.add_argument("--approve-cost", action="store_true", help="the user agreed to the estimated cost")
    data.add_argument("--refresh", action="store_true", help="look at the SERP again and re-check the classification")
    data.add_argument("--json", action="store_true")
    data.set_defaults(handler=_data)

    reclassify = commands.add_parser("reclassify", help="accept the new classification the SERP check found")
    reclassify.add_argument("page")
    reclassify.add_argument("--by", required=True, help="the person who decided")
    reclassify.add_argument("--note", help="why")
    reclassify.set_defaults(handler=_reclassify)

    keep = commands.add_parser("keep", help="stay with the planned type although the SERP shows another")
    keep.add_argument("page")
    keep.add_argument("--by", required=True, help="the person who decided")
    keep.add_argument("--note", help="why")
    keep.set_defaults(handler=_keep)

    check = commands.add_parser("check", help="validate briefs/<id>.brief.json")
    check.add_argument("page")
    check.add_argument("--json", action="store_true")
    check.set_defaults(handler=_check)

    render = commands.add_parser("render", help="write briefs/<id>.md for a person to approve")
    render.add_argument("page")
    render.set_defaults(handler=_render)

    ask = commands.add_parser("questions", help="every question a person answers for one or more pages (free)")
    ask.add_argument("pages", nargs="+", metavar="page", help="page ids from the topical map; `brief data` done")
    ask.add_argument("--json", action="store_true")
    ask.set_defaults(handler=_questions)

    finalize = commands.add_parser("finalize", help="check the brief against the approved interview answers and "
                                                    "approve it")
    finalize.add_argument("page")
    finalize.add_argument("--json", action="store_true")
    finalize.set_defaults(handler=_finalize)
