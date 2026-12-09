"""`validate` commands: keyword validation and SERP classification (plan §4-B, §5).

The commands that work on a stored run (onpage, queue, set, groups, report) are shared with the
content gap, whose candidates take the same road: see `add_review_commands`.
"""
from __future__ import annotations

import argparse
import dataclasses

from contentlib import calibrate, competitors, decisions, gates, ideas, validate
from contentlib.cli import common
from contentlib.cli.common import emit, emit_json, niche_from_args, warn
from contentlib.costs import CostPlan
from contentlib.textutils import normalize_text
from contentlib.validate_report import VALIDATION, Target

IDEAS_TARGET = dataclasses.replace(VALIDATION, run_action="ideas")  # what `show_estimate` names as the run

PERCENT = 100
CALIBRATION_NOTE = ("Advice (plan 5.7): these labels have not been compared with a person's yet — "
                    "label a sample by hand first: content-agent calibrate init")

gates.register_precheck("validation", decisions.precheck)


def approve_hint(target: Target) -> str:
    return (f"a person reviews decisions/{target.gate}.csv, then types: "
            f'! content-agent approve {target.gate} --by "<name>"')


def _kind(found: dict) -> str:
    return found["content_type"] + (f" / {found['content_format']}" if found.get("content_format") else "")


def _counts(counts: dict[str, int]) -> str:
    return " · ".join(f"{name}: {total}" for name, total in counts.items()) or "none"


def show_estimate(args: argparse.Namespace, counted: tuple[str, int], plan: CostPlan, target: Target) -> int:
    """Print what a run would request. `counted` is what the run works on, e.g. ("keywords", 40)."""
    name, count = counted
    threshold = niche_from_args(args).thresholds.approval_request_threshold
    needs_approval = plan.requests > threshold
    if args.json:
        emit_json({name: count, "requests": plan.requests, "usd": plan.usd, "detail": plan.detail,
                   "threshold": threshold, "needs_approval": needs_approval})
        return 0
    run = f"{target.command} {target.run_action}"
    emit(f"{count} {name}: {plan.requests} requests, about ${plan.usd:.2f} ({plan.detail}).")
    emit(f"Over the {threshold}-request limit, so the user must agree before `{run} --approve-cost`."
         if needs_approval else f"Under the {threshold}-request limit: `{run}` can start.")
    return 0


def _estimate(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    keywords, plan = validate.estimate(niche, common.make_fetcher(niche), args.refresh, args.limit)
    return show_estimate(args, ("keywords", keywords), plan, VALIDATION)


def print_summary(summary: dict, target: Target) -> None:
    """What a run decided and where its files are (the caller adds what comes next)."""
    estimate = summary["estimate"]
    emit(f"Validated {summary['keywords']} keywords "
         f"({estimate.get('requests', 0)} new requests, about ${estimate.get('usd', 0):.2f}).")
    if summary.get("kept_from_last_run"):
        emit(f"Kept {summary['kept_from_last_run']} keyword(s) that --limit left out as they were in the last run "
             "(their decisions and notes stay in the decision file).")
    emit(f"Suggested decisions — {_counts(summary['suggested'])}")
    if summary["needs_review"]:
        emit(f"{len(summary['needs_review'])} keyword(s) need a review (mixed or uncertain SERP): "
             f"see `content-agent {target.command} queue`.")
    for keyword, message in summary["errors"].items():
        warn(f"SERP not fetched for '{keyword}': {message}")
    for message in summary["warnings"]:
        warn(message)
    emit("Files: " + ", ".join(summary["files"].values()))


def _run(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    state = validate.run(niche, common.make_fetcher(niche), approve_cost=args.approve_cost,
                         refresh=args.refresh, limit=args.limit)
    summary = {**validate.summarize(state), "calibrated": calibrate.standing(niche)["passed"]}
    if args.json:
        emit_json(summary)
        return 0
    print_summary(summary, VALIDATION)
    if not summary["calibrated"]:
        emit(CALIBRATION_NOTE)
    emit(f"Next: {approve_hint(VALIDATION)}")
    return 0


def _onpage(args: argparse.Namespace) -> int:
    niche, target = niche_from_args(args), args.target
    state = validate.run_onpage(niche, common.make_fetcher(niche), approve_cost=args.approve_cost, target=target)
    outcome = state["onpage"]
    left = len(validate.review_queue(state))
    if args.json:
        emit_json({**outcome, "still_in_queue": left})
        return 0
    if not outcome["pages_read"]:
        emit(f"Nothing to read: no new pages for the unsettled keywords ({left} still in the queue).")
        return 0
    emit(f"Read {outcome['pages_read']} page(s): {outcome['settled']} keyword(s) settled, {left} still in the queue.")
    if left:
        emit(f"An agent or a person settles the rest: `content-agent {target.command} queue`.")
    return 0


def _print_results(results: list[dict]) -> None:
    for row in results:
        emit(f"  {row['position']:>2}. {row['domain']} — {_kind(row)} ({row['evidence']}) — {row['title']}")
        emit(f"      {row['url']}")
        emit(f"      signals: {'; '.join(row['signals'])}")


def _queue(args: argparse.Namespace) -> int:
    queue = validate.review_queue(validate.load_state(niche_from_args(args), args.target))
    if args.json:
        emit_json(queue)
        return 0
    if not queue:
        emit("Nothing needs a review: every keyword has a clear classification.")
        return 0
    for item in queue:
        shares = " · ".join(f"{name} {round(share * 100)}%" for name, share in item["type_shares"].items())
        emit(f"{item['keyword']} — {item['status']} — {shares or 'no labelled results'}")
        for reason in item["reasons"]:
            emit(f"  reason: {reason}")
        _print_results(item["results"])
    emit(f"{len(queue)} keyword(s). Settle each with: content-agent {args.target.command} set \"<keyword>\" "
         "--type T [--format F] [--angle A] --by agent --reason \"...\"")
    return 0


def _set(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    state = validate.set_override(niche, args.keyword, args.type, args.format, args.angle, by=args.by,
                                  reason=args.reason, target=args.target)
    wanted = normalize_text(args.keyword)
    record = next(r for r in state["records"] if normalize_text(r["keyword"]) == wanted)
    emit(f"{record['keyword']} → {_kind(record['classification'])} (by {args.by}). "
         f"Suggested decision: {record['suggested_decision'] or 'none'}")
    return 0


def _classify(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    record = validate.classify_keyword(niche, common.make_fetcher(niche), args.keyword, args.refresh)
    if args.json:
        emit_json(record)
        return 0
    found = record["classification"]
    emit(f"{record['keyword']}: {_kind(found)} · intent {found['intent'] or '-'} · confidence {found['confidence']} "
         f"· {found['status']} · angle {found['content_angle'] or '-'}")
    for reason in found["reasons"]:
        emit(f"  reason: {reason}")
    _print_results(record["results"])
    return 0


def _groups(args: argparse.Namespace) -> int:
    found = validate.groups(validate.load_state(niche_from_args(args), args.target))
    if args.json:
        emit_json(found)
        return 0
    for entry in found:
        outcome = "page in the map" if entry["existing_page"] else entry["suggested_decision"]
        emit(f"- {entry['head']} ({entry['search_volume']}) [{_kind(entry)}] {outcome}")
        for member in entry["members"]:
            emit(f"    + {member['keyword']} ({member['shared_urls']} shared URLs)")
    return 0


def _report(args: argparse.Namespace) -> int:
    summary = validate.summarize(validate.rebuild(niche_from_args(args), args.target), args.target)
    emit("Rebuilt from the last run (nothing was fetched): " + ", ".join(summary["files"].values()))
    return 0


def _promote(args: argparse.Namespace) -> int:
    added = validate.promote_suggestions(niche_from_args(args))
    if not added:
        emit("No accepted suggestions: write `new` in the decision column of decisions/suggestions.csv first.")
        return 0
    emit(f"Added {len(added)} keyword(s) to keywords-input.csv: {', '.join(added)}")
    emit("Run `content-agent validate run` again to validate them.")
    return 0


def _ideas(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    fetcher = common.make_fetcher(niche)
    if args.estimate:
        chosen = ideas.seeds(niche, args.seeds)
        plan = ideas.estimate(niche, fetcher, chosen, args.per_seed, args.refresh)
        return show_estimate(args, ("seed keywords", len(chosen)), plan, IDEAS_TARGET)
    summary = ideas.run(niche, fetcher, approve_cost=args.approve_cost, refresh=args.refresh,
                        limit=args.seeds, per_seed=args.per_seed)
    if args.json:
        emit_json(summary)
        return 0
    emit(f"{summary['ideas']} idea(s) from {summary['seeds']} seed keyword(s) are in {summary['file']}, "
         "beside the PAA and related searches.")
    emit("Next: a person writes `new` in the decision column of the ones to take, then "
         "`content-agent validate promote-suggestions` and `content-agent validate run`.")
    return 0


def _competitors(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    found = competitors.from_validation(niche, args.limit)
    if args.json:
        emit_json(found)
        return 0
    emit("Sites that hold the top results of this niche's keywords (strongest first):")
    for row in found:
        note = "  (already in niche.md)" if row["listed"] else ""
        emit(f"- {row['domain']}: {row['keywords']} keyword(s), {round(row['share'] * PERCENT)}% of the SERPs, "
             f"best position {row['best_position']}, mostly {row['main_type'] or '-'}{note}")
    emit("Next: put 3-5 real competitors (sites like yours, not video or forum platforms) in `competitors:` "
         "of niche.md; the content gap is measured against them.")
    return 0


def add_run_options(parser: argparse.ArgumentParser, limit_help: str) -> None:
    parser.add_argument("--refresh", action="store_true", help="ignore what is cached and fetch it again")
    parser.add_argument("--limit", type=int, help=limit_help)
    parser.add_argument("--json", action="store_true")


def add_review_commands(commands: argparse._SubParsersAction, target: Target) -> None:
    """The commands that work on the stored run of `target`: onpage, queue, set, groups, report."""
    pages = commands.add_parser("onpage", help="read the top pages of unsettled keywords (plan 5.3-C)")
    pages.add_argument("--approve-cost", action="store_true", help="the user agreed to the estimated cost")
    pages.add_argument("--json", action="store_true")
    pages.set_defaults(handler=_onpage, target=target)

    queue = commands.add_parser("queue", help="keywords the script could not settle")
    queue.add_argument("--json", action="store_true")
    queue.set_defaults(handler=_queue, target=target)

    setter = commands.add_parser("set", help="record a classification for a keyword in the queue")
    setter.add_argument("keyword")
    setter.add_argument("--type", required=True, help="page type, e.g. blog_post")
    setter.add_argument("--format", help="article format, e.g. how_to (blog_post only)")
    setter.add_argument("--angle", help="content angle, free text")
    setter.add_argument("--by", required=True, help="'agent' or the person's name")
    setter.add_argument("--reason", required=True, help="why, in one sentence")
    setter.set_defaults(handler=_set, target=target)

    grouping = commands.add_parser("groups", help="which keywords share a page")
    grouping.add_argument("--json", action="store_true")
    grouping.set_defaults(handler=_groups, target=target)

    commands.add_parser("report", help="rebuild the decision file and reports from the last run").set_defaults(
        handler=_report, target=target)


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("validate", help="keyword validation and SERP classification")
    commands = group.add_subparsers(dest="validate_command", metavar="<action>")
    limit_help = "only the first N keywords (for a trial run); the others keep their last result and decisions"

    estimate = commands.add_parser("estimate", help="what a run would request and cost")
    add_run_options(estimate, limit_help)
    estimate.set_defaults(handler=_estimate)

    run = commands.add_parser("run", help="volume, SERP, classification, grouping, suggested decisions")
    add_run_options(run, limit_help)
    run.add_argument("--approve-cost", action="store_true", help="the user agreed to the estimated cost")
    run.set_defaults(handler=_run)

    add_review_commands(commands, VALIDATION)

    classify = commands.add_parser("classify", help="classify one keyword from its SERP")
    classify.add_argument("keyword")
    classify.add_argument("--refresh", action="store_true")
    classify.add_argument("--json", action="store_true")
    classify.set_defaults(handler=_classify)

    commands.add_parser("promote-suggestions", help="add accepted PAA/related suggestions to the input").set_defaults(
        handler=_promote)

    finder = commands.add_parser("ideas", help="new keyword ideas around the main keywords (DataForSEO Labs, paid)")
    finder.add_argument("--seeds", type=int, help="only the first N main keywords")
    finder.add_argument("--per-seed", type=int, default=ideas.DEFAULT_PER_SEED, help="ideas asked from each source")
    finder.add_argument("--refresh", action="store_true", help="ignore what is cached and fetch it again")
    finder.add_argument("--estimate", action="store_true", help="only show what it would request and cost")
    finder.add_argument("--approve-cost", action="store_true", help="the user agreed to the estimated cost")
    finder.add_argument("--json", action="store_true")
    finder.set_defaults(handler=_ideas)

    rivals = commands.add_parser("competitors", help="the sites that rank for the niche's keywords (free)")
    rivals.add_argument("--limit", type=int, default=competitors.DEFAULT_LIMIT, help="how many sites to list")
    rivals.add_argument("--json", action="store_true")
    rivals.set_defaults(handler=_competitors)
