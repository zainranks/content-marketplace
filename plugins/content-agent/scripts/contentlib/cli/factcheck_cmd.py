"""`factcheck PAGE [--json]`: verify a draft's quotes, citations and source rules."""
from __future__ import annotations

import argparse
from pathlib import Path

from contentlib.cli.common import emit, emit_json, niche_from_args
from contentlib.errors import UserFixableError
from contentlib.factcheck import run_factcheck
from contentlib.factcheck_config import parse_fact_check


def _draft_path(page: str, draft: Path) -> Path:
    if not page or Path(page).name != page or page in (".", ".."):
        raise UserFixableError(f"'{page}' is not a page id; pass the id only (for example: factcheck my-page)")
    if not draft.exists():
        raise UserFixableError(f"Draft not found: {draft}. Write drafts/{page}.md first.")
    return draft


def _print_issue(issue: dict) -> None:
    emit(f"{issue['severity'].upper()} {issue['kind']} [{issue['id']}]: {issue['message']}")
    if issue["quote"]:
        emit(f"  quote: {issue['quote']}")
    if issue["suggestion"]:
        emit(f"  suggestion: {issue['suggestion']}")


def _summary(issues: list[dict]) -> str:
    errors = sum(1 for i in issues if i["severity"] == "error")
    return f"{len(issues)} issue(s): {errors} error(s), {len(issues) - errors} warning(s)"


def _factcheck(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    path = _draft_path(args.page, niche.paths.draft(args.page))
    issues = run_factcheck(niche, path.read_text(encoding="utf-8"))
    if args.json:
        emit_json(issues)
        return 0
    if parse_fact_check(niche.fact_check).is_empty:
        emit("fact_check is not configured in niche.md, so nothing was checked.")
        return 0
    for issue in issues:
        _print_issue(issue)
    emit(_summary(issues) if issues else "No fact-check issues found.")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("factcheck", help="check a draft's quotes, citations and source rules")
    parser.add_argument("page", help="page id (reads drafts/<PAGE>.md of the niche)")
    parser.add_argument("--json", action="store_true", help="print the issue list as JSON")
    parser.set_defaults(handler=_factcheck)
