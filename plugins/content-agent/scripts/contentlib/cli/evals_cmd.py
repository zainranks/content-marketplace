"""`eval blind-pack` / `eval blind-score`: a person rates articles without knowing who wrote them."""
from __future__ import annotations

import argparse

from contentlib import evals, evals_score
from contentlib.cli.common import emit, niche_from_args, warn

SCORE_LABELS = (("accuracy", "accuracy"), ("usefulness", "usefulness"), ("natural_language", "natural_language"))


def _pack(args: argparse.Namespace) -> int:
    summary = evals.blind_pack(niche_from_args(args), count=args.count)
    emit(f"Packed {summary['items']} items ({summary['agent']} agent, {summary['human']} human), shuffled.")
    for page_id in summary["skipped"]:
        warn(f"{page_id} is written or published but has no draft file; skipped.")
    if not summary["human"]:
        warn("No human-written articles in evals/reference/*.md, so the score cannot compare agent and human.")
    emit(f"Files: {summary['files']['items']}item-NN.md, {summary['files']['sheet']} (rating sheet). "
         "The key is sealed in runs/evals/key.json: do not open it before rating.")
    emit("Next: a person reads each item and fills the rating columns (1-5, would_publish yes/no), "
         "then run `content-agent eval blind-score`.")
    return 0


def _source_line(name: str, stats: dict) -> str:
    scores = ", ".join(f"{label} {stats[key]:g}" for key, label in SCORE_LABELS if stats[key] is not None)
    publish = "" if stats["publish_rate"] is None else f", would publish {round(stats['publish_rate'] * 100)}%"
    return f"{name}: {stats['rated']} rated of {stats['items']}" + (f" - {scores}{publish}" if scores else "")


def _score(args: argparse.Namespace) -> int:
    result = evals_score.blind_score(niche_from_args(args))
    for name, stats in result["sources"].items():
        emit(_source_line(name, stats))
    gap = result["gap"]
    if gap is None:
        emit("No agent-vs-human comparison: both sources need rated articles.")
    else:
        parts = ", ".join(f"{name} {gap[name]:+g}" for name in (*(key for key, _ in SCORE_LABELS), "publish_rate"))
        emit(f"gap (agent - human): {parts}")
    if result["unrated"]:
        warn(f"{len(result['unrated'])} item(s) are not rated yet: {', '.join(result['unrated'])}")
    emit("Files: reports/blind-eval.md, runs/evals/result.json")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("eval", help="blind quality check of drafts against human articles")
    commands = group.add_subparsers(dest="eval_command", metavar="<action>")
    pack = commands.add_parser("blind-pack", help="anonymise and shuffle drafts and reference articles")
    pack.add_argument("--count", type=int, default=evals.DEFAULT_COUNT,
                      help=f"most agent drafts to include (default {evals.DEFAULT_COUNT})")
    pack.set_defaults(handler=_pack)
    commands.add_parser("blind-score", help="score the filled rating sheet").set_defaults(handler=_score)
