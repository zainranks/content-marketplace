"""`validate` commands: keyword validation and SERP classification (plan §4-B, §5)."""
from __future__ import annotations

import argparse

from contentlib import decisions, gates, validate
from contentlib.cli import common
from contentlib.cli.common import emit, emit_json, niche_from_args, warn
from contentlib.textutils import normalize_text

gates.register_precheck("validation", decisions.precheck)

APPROVE_HINT = 'a person reviews decisions/validation.csv, then types: ! content-agent approve validation --by "<name>"'


def _kind(found: dict) -> str:
    return found["content_type"] + (f" / {found['content_format']}" if found.get("content_format") else "")


def _counts(counts: dict[str, int]) -> str:
    return " · ".join(f"{name}: {total}" for name, total in counts.items()) or "none"


def _estimate(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    keywords, plan = validate.estimate(niche, common.make_fetcher(niche), args.refresh, args.limit)
    threshold = niche.thresholds.approval_request_threshold
    needs_approval = plan.requests > threshold
    if args.json:
        emit_json({"keywords": keywords, "requests": plan.requests, "usd": plan.usd, "detail": plan.detail,
                   "threshold": threshold, "needs_approval": needs_approval})
        return 0
    emit(f"{keywords} keywords: {plan.requests} requests, about ${plan.usd:.2f} ({plan.detail}).")
    emit(f"Over the {threshold}-request limit, so the user must agree before `validate run --approve-cost`."
         if needs_approval else f"Under the {threshold}-request limit: `validate run` can start.")
    return 0


def _print_summary(summary: dict) -> None:
    estimate = summary["estimate"]
    emit(f"Validated {summary['keywords']} keywords "
         f"({estimate.get('requests', 0)} new requests, about ${estimate.get('usd', 0):.2f}).")
    emit(f"Suggested decisions — {_counts(summary['suggested'])}")
    if summary["needs_review"]:
        emit(f"{len(summary['needs_review'])} keyword(s) need a review (mixed or uncertain SERP): "
             "see `content-agent validate queue`.")
    for keyword, message in summary["errors"].items():
        warn(f"SERP not fetched for '{keyword}': {message}")
    for message in summary["warnings"]:
        warn(message)
    emit("Files: " + ", ".join(summary["files"].values()))
    emit(f"Next: {APPROVE_HINT}")


def _run(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    state = validate.run(niche, common.make_fetcher(niche), approve_cost=args.approve_cost,
                         refresh=args.refresh, limit=args.limit)
    summary = validate.summarize(state)
    if args.json:
        emit_json(summary)
    else:
        _print_summary(summary)
    return 0


def _onpage(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    state = validate.run_onpage(niche, common.make_fetcher(niche), approve_cost=args.approve_cost)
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
        emit("An agent or a person settles the rest: `content-agent validate queue`.")
    return 0


def _print_results(results: list[dict]) -> None:
    for row in results:
        emit(f"  {row['position']:>2}. {row['domain']} — {_kind(row)} ({row['evidence']}) — {row['title']}")
        emit(f"      {row['url']}")
        emit(f"      signals: {'; '.join(row['signals'])}")


def _queue(args: argparse.Namespace) -> int:
    queue = validate.review_queue(validate.load_state(niche_from_args(args)))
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
    emit(f"{len(queue)} keyword(s). Settle each with: content-agent validate set \"<keyword>\" --type T "
         "[--format F] [--angle A] --by agent --reason \"...\"")
    return 0


def _set(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    state = validate.set_override(niche, args.keyword, args.type, args.format, args.angle, by=args.by,
                                  reason=args.reason)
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
    found = validate.groups(validate.load_state(niche_from_args(args)))
    if args.json:
        emit_json(found)
        return 0
    for entry in found:
        emit(f"- {entry['head']} ({entry['search_volume']}) [{_kind(entry)}] {entry['suggested_decision']}")
        for member in entry["members"]:
            emit(f"    + {member['keyword']} ({member['shared_urls']} shared URLs)")
    return 0


def _report(args: argparse.Namespace) -> int:
    summary = validate.summarize(validate.rebuild(niche_from_args(args)))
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


def _add_run_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--refresh", action="store_true", help="ignore cached SERPs and fetch them again")
    parser.add_argument("--limit", type=int, help="only the first N keywords (for a trial run)")
    parser.add_argument("--json", action="store_true")


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("validate", help="keyword validation and SERP classification")
    commands = group.add_subparsers(dest="validate_command", metavar="<action>")

    estimate = commands.add_parser("estimate", help="what a run would request and cost")
    _add_run_options(estimate)
    estimate.set_defaults(handler=_estimate)

    run = commands.add_parser("run", help="volume, SERP, classification, grouping, suggested decisions")
    _add_run_options(run)
    run.add_argument("--approve-cost", action="store_true", help="the user agreed to the estimated cost")
    run.set_defaults(handler=_run)

    pages = commands.add_parser("onpage", help="read the top pages of unsettled keywords (plan 5.3-C)")
    pages.add_argument("--approve-cost", action="store_true", help="the user agreed to the estimated cost")
    pages.add_argument("--json", action="store_true")
    pages.set_defaults(handler=_onpage)

    queue = commands.add_parser("queue", help="keywords the script could not settle")
    queue.add_argument("--json", action="store_true")
    queue.set_defaults(handler=_queue)

    setter = commands.add_parser("set", help="record a classification for a keyword in the queue")
    setter.add_argument("keyword")
    setter.add_argument("--type", required=True, help="page type, e.g. blog_post")
    setter.add_argument("--format", help="article format, e.g. how_to (blog_post only)")
    setter.add_argument("--angle", help="content angle, free text")
    setter.add_argument("--by", required=True, help="'agent' or the person's name")
    setter.add_argument("--reason", required=True, help="why, in one sentence")
    setter.set_defaults(handler=_set)

    classify = commands.add_parser("classify", help="classify one keyword from its SERP")
    classify.add_argument("keyword")
    classify.add_argument("--refresh", action="store_true")
    classify.add_argument("--json", action="store_true")
    classify.set_defaults(handler=_classify)

    grouping = commands.add_parser("groups", help="which keywords share a page")
    grouping.add_argument("--json", action="store_true")
    grouping.set_defaults(handler=_groups)

    commands.add_parser("report", help="rebuild the decision file and reports from the last run").set_defaults(
        handler=_report)
    commands.add_parser("promote-suggestions", help="add accepted PAA/related suggestions to the input").set_defaults(
        handler=_promote)
