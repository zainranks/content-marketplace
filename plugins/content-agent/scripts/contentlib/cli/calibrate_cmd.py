"""`calibrate` commands: script against human labels before the automation is trusted (plan §5.7)."""
from __future__ import annotations

import argparse

from contentlib import calibrate
from contentlib.cli.common import emit, emit_json, niche_from_args
from contentlib.config import CALIBRATION_KEYWORDS


def _percent(share: float | None) -> str:
    return "n/a" if share is None else f"{round(share * 100)}%"


def _init(args: argparse.Namespace) -> int:
    summary = calibrate.init(niche_from_args(args), args.count)
    emit(f"Calibration sheet for {summary['keywords']} keywords: {summary['file']} "
         "(a person fills human_type, and human_format for blog_post).")
    emit(f"SERPs to label from, without the script's answers: {summary['serps']}")
    emit("When the sheet is filled: content-agent calibrate score")
    return 0


def _score(args: argparse.Namespace) -> int:
    result = calibrate.score(niche_from_args(args))
    if args.json:
        emit_json(result)
        return 0
    emit(f"Agreement on the keywords the script settled: {_percent(result['overall_agreement'])} "
         f"(type {_percent(result['type_agreement'])}, format {_percent(result['format_agreement'])}) — "
         f"target {_percent(result['target'])}: {'passed' if result['passed'] else 'NOT passed'}.")
    emit(f"Labelled {result['labelled']} keyword(s), {result['unlabelled']} still empty; the script settled "
         f"{result['settled']} ({_percent(result['settled_share'])}) and left the rest to a person.")
    emit(f"{len(result['disagreements'])} disagreement(s). Details and other weight settings: reports/calibration.md")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("calibrate", help="compare the script's labels with hand labels (plan 5.7)")
    commands = group.add_subparsers(dest="calibrate_command", metavar="<action>")

    init = commands.add_parser("init", help="write the blind labelling sheet and the SERPs to judge from")
    init.add_argument("--count", type=int, default=CALIBRATION_KEYWORDS, help="how many keywords to label")
    init.set_defaults(handler=_init)

    score = commands.add_parser("score", help="agreement between the script and the hand labels")
    score.add_argument("--json", action="store_true")
    score.set_defaults(handler=_score)
