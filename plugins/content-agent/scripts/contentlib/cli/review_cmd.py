"""`review run | finalize | score`: plan section 4-G. Handlers are thin; the logic is in contentlib.review.

A `revise` or `escalate` verdict is data, not an error: the exit code stays 0.
"""
from __future__ import annotations

import argparse

from contentlib import review
from contentlib.checkresult import FAIL, NEEDS_JUDGMENT, score_text
from contentlib.cli.common import emit, emit_json, niche_from_args
from contentlib.niche import Niche


def _print_review(result: dict, niche: Niche) -> None:
    limit = niche.thresholds.max_review_rounds
    emit(f"Review of {result['page_id']}: round {result['round']} of {limit}, verdict: {result['verdict']}")
    for check in result["checks"]:
        emit(f"  {check['id']:<24} {check['status']:<15} score {score_text(check['id'], check['score']):>5} "
             f"threshold {score_text(check['id'], check['threshold']):>5}")
    open_checks = [c for c in result["checks"] if c["status"] in (FAIL, NEEDS_JUDGMENT)]
    for check in open_checks:
        for item in check["missing"] or check["details"]:
            emit(f"  - [{check['id']}] {item}")
    for item in result["needs_judgment"]:
        emit(f"  ? {item['id']} ({item['kind']}): {item['label']}")
    scripted = result.get("scripted_failures") or []
    if result["verdict"] == "pending" and scripted:
        emit("Scripted failures (no judgment can pass them): " + ", ".join(item["id"] for item in scripted))
    emit(_next_step(result))


def _next_step(result: dict) -> str:
    page_id, verdict = result["page_id"], result["verdict"]
    if verdict == "pending" and result.get("scripted_failures"):
        return (f"Next: send them back to the writer before the reviewer and the fact-checker run "
                f"(content-agent pack {page_id} --for writer holds the list), then run: "
                f"content-agent review run {page_id}")
    if verdict == "pending":
        return (f"Next: the content-reviewer agent writes reviews/{page_id}.judgments.json and the "
                f"fact-checker agent writes reviews/{page_id}.factcheck.json (both for draft_sha256 "
                f"{result['draft_sha256']}), then run: content-agent review finalize {page_id}")
    if verdict == "pass":
        return "Next: the draft passed; the page is now 'written'."
    if verdict == "escalate":
        return "Next: the round limit is reached; a human must review the draft."
    return f"Next: send the missing list to the writer, then run: content-agent review run {page_id}"


def _output(result: dict, niche: Niche, as_json: bool) -> None:
    if as_json:
        emit_json(result)
    else:
        _print_review(result, niche)


def _run(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    result = review.run_review(niche, args.page)
    _output(result, niche, args.json)
    return 0


def _finalize(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    result = review.finalize_review(niche, args.page, by=args.by)
    _output(result, niche, args.json)
    return 0


def _score(args: argparse.Namespace) -> int:
    report = review.score(niche_from_args(args), args.page)
    if args.json:
        emit_json(report)
        return 0
    emit(f"Semantic coverage of {args.page}: {report['covered']}/{report['total']} "
         f"({score_text('semantic_coverage', report['score'])}, "
         f"threshold {score_text('semantic_coverage', report['threshold'])}): {report['status']}")
    for item in report["missing"]:
        emit(f"  - missing {item}")
    for item in report["needs_judgment"]:
        emit(f"  ? {item['id']} ({item['kind']}) needs a reviewer's judgment: {item['label']}")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("review", help="review a draft: run checks, finalize with judgments, score")
    commands = group.add_subparsers(dest="review_command", metavar="<review-command>", required=True)

    run = commands.add_parser("run", help="run the deterministic checks and list what needs judgment")
    run.add_argument("page", help="page id")
    run.add_argument("--json", action="store_true")
    run.set_defaults(handler=_run)

    finalize = commands.add_parser("finalize", help="apply the reviewer's judgments and decide the verdict")
    finalize.add_argument("page", help="page id")
    finalize.add_argument("--json", action="store_true")
    finalize.add_argument("--by", default="review", help="who finalized the review (recorded in the map history)")
    finalize.set_defaults(handler=_finalize)

    score = commands.add_parser("score", help="semantic coverage only (no approval needed)")
    score.add_argument("page", help="page id")
    score.add_argument("--json", action="store_true")
    score.set_defaults(handler=_score)
