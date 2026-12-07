"""`coverage` commands: the audit of plan stage H (coverage per pillar, missing pages, internal
links, Intent Shift) and a person's answer to an Intent Shift finding."""
from __future__ import annotations

import argparse

from contentlib import coverage_decide, coverage_run, reading
from contentlib.cli import common
from contentlib.cli.common import emit, emit_json, niche_from_args
from contentlib.coverage_intent import MOVED

REPORT_PATH = "reports/coverage.md"
AUDIT_PATH = "runs/coverage/audit.json"
MAX_SHIFTS_SHOWN = 5


def _shift_lines(section: dict) -> list[str]:
    if not section["checked"]:
        due = section["due"]
        if not due:
            return ["Intent Shift: no page is due for a re-check (every SERP was read within the SERP cache's life)."]
        pages = "1 page is" if due == 1 else f"{due} pages are"
        return [f"Intent Shift not checked: {pages} due for a re-check. Run `{section['command']}` "
                "(paid; it asks for cost approval above the request limit)."]
    lines = [f"Intent Shift (re-checked {section.get('checked_at', '?')}): {len(section['shifted'])} page(s) "
             f"changed type, {len(section['unsettled'])} unsettled, {len(section['errors'])} error(s), "
             f"{section['unchanged']} unchanged."]
    for item in section["shifted"][:MAX_SHIFTS_SHOWN]:
        moved = "moved to needs_rewrite" if item["action"] == MOVED else "reported only"
        lines.append(f"  {item['id']}: {item['old']} -> {item['new']} ({moved})")
    return lines


def _next_step(audit: dict, waiting: list[dict]) -> str:
    summary = audit["summary"]
    if waiting:
        ids = ", ".join(finding["id"] for finding in waiting[:MAX_SHIFTS_SHOWN])
        return (f"Next: a person answers {len(waiting)} SERP finding(s) ({ids}): rewrite the page "
                "(`content-agent brief data <id> --refresh`) or keep it as it is "
                "(`content-agent coverage keep <id> --by NAME`).")
    if summary["broken_links"] or summary["missing_links"]:
        return "Next: fix the broken or missing internal links listed in the report."
    return "Next: build the missing pages by priority (`content-agent map next`)."


def _links_line(summary: dict, enabled: bool) -> str:
    if not enabled:
        return "Internal links: off for this niche, so they are not audited."
    return (f"Internal links: {summary['broken_links']} broken, {summary['missing_links']} missing, "
            f"{summary['waiting_links']} waiting, {summary['orphans']} orphan page(s).")


def _audit(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    fetcher = common.make_fetcher(niche) if args.recheck_serp else None
    audit = coverage_run.run_audit(niche, fetcher, approve_cost=args.approve_cost)
    if args.json:
        emit_json(audit)
        return 0
    summary = audit["summary"]
    emit(f"{summary['pages']} pages: {round(summary['written_share'] * 100)}% written, "
         f"{round(summary['published_share'] * 100)}% published, {summary['missing_pages']} missing.")
    emit(f"{_links_line(summary, audit['links'].get('enabled', True))} "
         f"Stale classifications: {summary['stale_classifications']}.")
    for line in _shift_lines(audit["intent_shift"]):
        emit(line)
    emit(f"Files: {REPORT_PATH}, {AUDIT_PATH}")
    emit(_next_step(audit, coverage_decide.open_findings(niche)))
    return 0


def _keep(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    result = coverage_decide.keep(niche, args.page, args.by, args.note or "")
    kept = result["classification"]
    emit(f"'{args.page}' stays {reading.kind_of(kept)} and is {result['status']} "
         f"(decided by {args.by}). The SERP reading is on record, so this is not reported again "
         "while the SERP stays as it is.")
    left = coverage_decide.open_findings(niche)
    emit(f"Open SERP findings left: {len(left)}" + (f" ({', '.join(f['id'] for f in left[:MAX_SHIFTS_SHOWN])})"
                                                    if left else "") + ".")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    group = subparsers.add_parser("coverage", help="coverage audit of the topical map (plan stage H)")
    commands = group.add_subparsers(dest="coverage_command", metavar="<action>")
    audit = commands.add_parser("audit", help="coverage, missing pages, internal links, Intent Shift")
    audit.add_argument("--recheck-serp", action="store_true",
                       help="re-classify published and written pages from a fresh SERP (paid)")
    audit.add_argument("--approve-cost", action="store_true", help="the user agreed to the estimated cost")
    audit.add_argument("--json", action="store_true")
    audit.set_defaults(handler=_audit)

    keep = commands.add_parser("keep", help="a person decides: the page stays as it is although the SERP changed")
    keep.add_argument("page", help="page id of an open Intent Shift finding")
    keep.add_argument("--by", required=True, help="the person who decided")
    keep.add_argument("--note", help="why")
    keep.set_defaults(handler=_keep)
