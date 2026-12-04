"""The ordered to-do list behind `status`: what to do next, derived only from the files.

Each item is {"action", "command", "why"}. Steps a human must do say so in `why`. Calibration is
advice and never blocks a later step.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from contentlib import priority, review
from contentlib.niche import Niche
from contentlib.store import read_json, read_text

GAP_MAX_AGE_DAYS = 30  # the plan runs gap analysis monthly
COVERAGE_MAX_AGE_DAYS = 30
MAX_PAGES_PER_STAGE = 3  # one item per page for the best-priority pages of a stage
BRIEF_STATUSES = ("planned", "needs_rewrite")
REWRITE_STATUS = "needs_rewrite"
APPROVE_VALIDATION = 'content-agent approve validation --by "<name>"'
APPROVE_MAP = 'content-agent approve map --by "<name>"'


@dataclass(frozen=True)
class Facts:
    """What the files say; everything `next_actions` needs and nothing else."""

    niche: Niche
    keywords: bool
    validation_run: bool
    validation_approved: bool
    calibration: dict
    calibration_sheet: bool
    map_csv: bool
    map_approved: bool
    data: dict | None
    briefs_waiting: list[str] = field(default_factory=list)
    brief_files: frozenset[str] = frozenset()
    gap_age: int | None = None
    coverage_age: int | None = None
    gap_file: bool = False
    gap_approved: bool = False
    gap_promote_due: bool = False  # gap.csv is approved and `gap promote` has not run on it
    map_draft_due: bool = False  # validation.csv was approved again after map.csv was drafted
    map_build_due: bool = False  # map.csv is approved and `map build` has not run on it
    proposed: int = 0
    gap_unplaced: tuple[str, ...] = ()  # new gap pages with no pillar/cluster yet
    open_findings: tuple[str, ...] = ()  # pages whose SERP finding (Intent Shift) no person answered yet
    stale_live: int = 0  # published / written pages whose SERP reading is older than the niche allows


def _item(action: str, command: str, why: str) -> dict:
    return {"action": action, "command": command, "why": why}


def _more(total: int, shown: int) -> str:
    return f" (+{total - shown} more in this stage)" if total > shown else ""


def _input_steps(facts: Facts) -> list[dict]:
    if not facts.keywords:
        return [_item("add_keywords", "write keywords-input.csv (columns: keyword,type,notes)",
                      "the team's keywords are the input of the whole pipeline")]
    if not facts.validation_run:
        return [_item("validate_estimate", "content-agent validate estimate",
                      "see the request count and cost before spending anything"),
                _item("validate_run", "content-agent validate run [--approve-cost]",
                      "classify every keyword from its SERP; needs the user's OK above the request limit")]
    steps = []
    if not facts.validation_approved:
        steps.append(_item("approve_validation", APPROVE_VALIDATION,
                           "a human reviews decisions/validation.csv first (human step)"))
    steps += _calibration_steps(facts)
    return steps


def _calibration_steps(facts: Facts) -> list[dict]:
    if facts.calibration["passed"]:
        return []
    if not facts.calibration_sheet:
        return [_item("calibrate_init", "content-agent calibrate init",
                      "advice: label the first keywords by hand before trusting the automation (plan 5.7)")]
    agreement = facts.calibration["agreement"]
    seen = "no score yet" if agreement is None else f"agreement {round(agreement * 100)}% is below the target"
    return [_item("calibrate_score", "content-agent calibrate score",
                  f"advice: {seen}; fill decisions/calibration.csv, then score it")]


def _map_setup_steps(facts: Facts) -> list[dict]:
    """The first map: draft, approval, build."""
    if facts.data is not None:
        return []
    if not facts.map_csv or facts.map_draft_due:
        return [_item("map_draft", "content-agent map draft", "validation is approved: draft decisions/map.csv")]
    if not facts.map_approved:
        return [_item("approve_map", APPROVE_MAP, "a human reviews decisions/map.csv first (human step)")]
    return [_item("map_build", "content-agent map build", "map.csv is approved: build topical-map.json")]


def _map_update_steps(facts: Facts) -> list[dict]:
    """A map that exists and whose inputs moved on: one step at a time, in pipeline order."""
    if facts.map_draft_due:
        return [_item("map_draft", "content-agent map draft",
                      "validation.csv was approved again after decisions/map.csv was drafted: redraft to bring "
                      "the new decisions in (your edits in map.csv are kept)")]
    if facts.map_csv and not facts.map_approved:
        reason = (f"{facts.proposed} proposed page(s) (from the gap) wait for the map approval" if facts.proposed
                  else "decisions/map.csv changed since it was approved")
        return [_item("approve_map", APPROVE_MAP, f"{reason}: a human reviews decisions/map.csv (human step)")]
    if facts.map_build_due:
        reason = (f"{facts.proposed} proposed page(s) become planned" if facts.proposed
                  else "topical-map.json is not built from it yet")
        return [_item("map_build", "content-agent map build", f"map.csv is approved: {reason}")]
    return []


def _pages(data: dict, status: str) -> list[dict]:
    return priority.ordered_pages(data, status=status)


def _rewrite_steps(facts: Facts, open_pages: list[dict]) -> list[dict]:
    """Pages that need a rewrite and still carry the brief they were written from."""
    pages = [p for p in open_pages if p["status"] == REWRITE_STATUS and p["id"] in facts.brief_files
             and p["id"] not in facts.briefs_waiting]
    steps = []
    for page in pages[:MAX_PAGES_PER_STAGE]:
        keep = (f"; or, if the page should stay as it is, a person types: content-agent coverage keep {page['id']} "
                '--by "<name>"' if page["id"] in facts.open_findings else "")
        steps.append(_item("rewrite_brief", f"content-agent brief data {page['id']} --refresh",
                           f"'{page['main_keyword']}' is needs_rewrite and its approved brief is the old one: look "
                           f"at the SERP again, update briefs/{page['id']}.brief.json, then render it and have a "
                           f"person approve it again{keep}" + _more(len(pages), MAX_PAGES_PER_STAGE)))
    return steps


def _brief_steps(facts: Facts, data: dict) -> list[dict]:
    steps = [_item("approve_brief", f'content-agent approve brief:{page_id} --by "<name>"',
                   f"brief for {page_id} is written; a human reviews it (human step)")
             for page_id in facts.briefs_waiting]
    open_pages = [p for status in BRIEF_STATUSES for p in _pages(data, status)]
    open_pages = sorted(open_pages, key=lambda p: (p["priority"], p["id"]))
    without_brief = [p for p in open_pages if p["id"] not in facts.brief_files]
    if without_brief:
        page = without_brief[0]
        steps.append(_item("brief_data", f"content-agent brief data {page['id']}",
                           f"best-priority page without a brief: '{page['main_keyword']}' ({page['status']})"
                           + _more(len(without_brief), 1)))
    return steps + _rewrite_steps(facts, open_pages)


def _review_state(facts: Facts, page_id: str, draft: str) -> dict:
    """The stored review when it is about this very draft, else {} (no review yet, or the draft changed)."""
    try:
        found = read_json(facts.niche.paths.review_json(page_id), default=None)
    except json.JSONDecodeError:
        return {}  # an unreadable file is replaced by the next `review run`
    current = isinstance(found, dict) and found.get("draft_sha256") == review.draft_digest(draft)
    return found if current else {}


def _draft_step(facts: Facts, page: dict, others: str) -> dict:
    """What a briefed page needs next: a draft, a review round, the reviewer, the writer or a person."""
    page_id, keyword = page["id"], page["main_keyword"]
    draft = read_text(facts.niche.paths.draft(page_id))
    if draft is None:
        return _item("write_draft", f"write drafts/{page_id}.md with the content-writer agent",
                     f"'{keyword}' has an approved brief and no draft" + others)
    found = _review_state(facts, page_id, draft)
    verdict, number = found.get("verdict"), found.get("round", 1)
    if verdict == "pending":
        return _item("review_finalize", f"content-agent review finalize {page_id}",
                     f"round {number} of '{keyword}' waits for its two reviewers: the content-reviewer agent "
                     f"writes reviews/{page_id}.judgments.json and the fact-checker agent writes "
                     f"reviews/{page_id}.factcheck.json first")
    if verdict == "revise":
        return _item("revise_draft", f"fix drafts/{page_id}.md with the content-writer agent "
                     f"(the list is in reviews/{page_id}.review.md)",
                     f"round {number} of '{keyword}' failed: fix what the review lists, then "
                     f"`content-agent review run {page_id}` again")
    if verdict == "escalate":
        return _item("review_escalated", f"a person reads reviews/{page_id}.review.md and decides",
                     f"'{keyword}' failed {number} review round(s), the limit: a person fixes the draft or the "
                     f"brief, then `content-agent review run {page_id}` (human step)")
    return _item("review_run", f"content-agent review run {page_id}",
                 f"draft of '{keyword}' exists: check it against the brief")


def _write_steps(facts: Facts, data: dict) -> list[dict]:
    pages = _pages(data, "briefed")
    return [_draft_step(facts, page, _more(len(pages), MAX_PAGES_PER_STAGE)) for page in pages[:MAX_PAGES_PER_STAGE]]


def _publish_steps(data: dict) -> list[dict]:
    pages = _pages(data, "written")
    return [_item("export_page", f"content-agent export {page['id']}",
                  f"'{page['main_keyword']}' passed review: export it, then `content-agent publish {page['id']} "
                  "--url <live url> --by <name>`" + _more(len(pages), MAX_PAGES_PER_STAGE))
            for page in pages[:MAX_PAGES_PER_STAGE]]


def _gap_steps(facts: Facts) -> list[dict]:
    if facts.gap_file and not facts.gap_approved:
        if facts.gap_unplaced:
            shown = ", ".join(facts.gap_unplaced[:MAX_PAGES_PER_STAGE])
            return [_item("gap_place", 'content-agent gap place "<keyword>" --pillar <id> --cluster <id> '
                          '--by agent --reason "<why>"',
                          f"{len(facts.gap_unplaced)} new page(s) in gap.csv have no place in the map "
                          f"(e.g. {shown}); the gap cannot be approved before that")]
        return [_item("approve_gap", 'content-agent approve gap --by "<name>"',
                      "a human reviews decisions/gap.csv first (human step)")]
    if facts.gap_promote_due:
        return [_item("gap_promote", 'content-agent gap promote --by "<name>"',
                      "gap.csv is approved: new pages enter the map as proposed (safe to rerun)")]
    if facts.gap_age is not None and facts.gap_age <= GAP_MAX_AGE_DAYS:
        return []
    why = ("no gap analysis yet" if facts.gap_age is None
           else f"last gap analysis is {facts.gap_age} days old; the plan runs it monthly")
    return [_item("gap_estimate", "content-agent gap estimate", f"{why}: see the cost first"),
            _item("gap_fetch", "content-agent gap fetch [--approve-cost]", why)]


def _serp_steps(facts: Facts) -> list[dict]:
    """Intent Shift (plan 5.6): findings a person has to answer, and readings that are due again."""
    steps = []
    if facts.open_findings:
        shown = ", ".join(facts.open_findings[:MAX_PAGES_PER_STAGE])
        steps.append(_item("serp_findings", 'content-agent coverage keep <page> --by "<name>"',
                           f"the SERP of {len(facts.open_findings)} page(s) changed ({shown}"
                           f"{_more(len(facts.open_findings), MAX_PAGES_PER_STAGE)}): a person keeps each page as "
                           "it is with this command, or has it rewritten from a new brief; the choices are in "
                           "reports/coverage.md (human step)"))
    if facts.stale_live:
        limit = facts.niche.thresholds.classification_max_age_days
        steps.append(_item("coverage_recheck", "content-agent coverage audit --recheck-serp",
                           f"{facts.stale_live} live page(s) have a SERP reading older than {limit} days: read "
                           "the SERPs again to catch an Intent Shift (paid; asks for cost approval above the "
                           "request limit)"))
    return steps


def _periodic_steps(facts: Facts) -> list[dict]:
    steps = _gap_steps(facts) + _map_update_steps(facts) + _serp_steps(facts)
    if facts.coverage_age is None or facts.coverage_age > COVERAGE_MAX_AGE_DAYS:
        steps.append(_item("coverage_audit", "content-agent coverage audit",
                           "no coverage audit yet" if facts.coverage_age is None
                           else f"last coverage audit is {facts.coverage_age} days old"))
    return steps


def next_actions(facts: Facts) -> list[dict]:
    """The to-do list, in pipeline order."""
    steps = _input_steps(facts)
    if facts.validation_approved:
        steps += _map_setup_steps(facts)
    if facts.data is not None:
        steps += (_brief_steps(facts, facts.data) + _write_steps(facts, facts.data)
                  + _publish_steps(facts.data) + _periodic_steps(facts))
    return steps
