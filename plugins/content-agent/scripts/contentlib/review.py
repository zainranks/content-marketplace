"""Review rounds (plan section 4-G): the script runs the deterministic checks, a reviewer agent
judges what a script cannot, and `finalize_review` combines both into a verdict.

Files per page: `reviews/<id>.review.json` (machine state, keeps the round history),
`reviews/<id>.judgments.json` (written by the reviewer), `reviews/<id>.factcheck.json` (written by the
fact-checker) and `reviews/<id>.review.md` (Arabic report).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from contentlib import (
    aio_checks,
    answer_first,
    arabic_register,
    brief_standards,
    checks,
    fanout,
    gates,
    judgments,
    mapio,
    mdparse,
    review_md,
    semantic,
    standards_checks,
    standards_judgments,
)
from contentlib import writing_standards as ws
from contentlib.brief import page_format
from contentlib.checkresult import FAIL, NEEDS_JUDGMENT, PASS
from contentlib.errors import UserFixableError
from contentlib.formats import FormatSpec, load_format
from contentlib.mdparse import Draft
from contentlib.niche import Niche
from contentlib.store import content_digest, now_iso, read_json, write_json, write_text

REVIEWABLE_STATUSES = ("briefed", "written")
CTA_SECTION = "CTA الافتراضي"
JUDGMENTS_TEMPLATE = (
    '{"draft_sha256": "<sha>", "items": [{"id": "st3", "covered": true, "evidence": "exact quote"}], '
    '"niche_rules": {"checked": [], "violations": []}, "information_gain": {"present": true, "evidence": "quote"}, '
    '"language": {"issues": []}, "fact_check": {"issues": []}}'
)
STANDARDS_TEMPLATE = (
    '"standards": {"criteria": [{"id": "entity_definitions", "pass": true, "evidence": "exact quote"}, '
    '{"id": "soft_ctas", "pass": true, "evidence": ["quote 1", "quote 2"]}, '
    '{"id": "no_hype", "pass": false, "evidence": "exact quote", "fix": "what to change"}]} '
    "(one entry for every criterion id)"
)
STANDARDS_CHECK = standards_judgments.CHECK_ID


def _has_standards(review: dict) -> bool:
    return any(check["id"] == STANDARDS_CHECK for check in review["checks"])


def _without_fanout(pending: list[dict], spec: FormatSpec) -> list[dict]:
    """Strict formats have no fan-out check, so their fan-out ids need no judgment."""
    return [p for p in pending if not (spec.strict and p["kind"] == semantic.FANOUT)]


def _has_fanout(review: dict) -> bool:
    return any(check["id"] == "fanout_coverage" for check in review["checks"])


FACTCHECK_TEMPLATE = (
    '{"draft_sha256": "<sha>", "checked": ["what was checked"], '
    '"issues": [{"claim": "exact quote", "problem": "...", "severity": "error | warning", "fix": "..."}]}'
)


def review_json_path(niche: Niche, page_id: str) -> Path:
    return niche.paths.review_json(page_id)


def review_md_path(niche: Niche, page_id: str) -> Path:
    return niche.paths.review_md(page_id)


def passed_sha(review: dict | None) -> str | None:
    """The hash of the draft that last passed review: carried across rounds, or (older files) the pass itself."""
    if not isinstance(review, dict):
        return None
    if review.get("passed_draft_sha256"):
        return review["passed_draft_sha256"]
    return review.get("draft_sha256") if review.get("verdict") == "pass" else None


def draft_digest(markdown: str) -> str:
    """The fingerprint that ties a review round and its judgments to one exact draft."""
    return hashlib.sha256(markdown.encode("utf-8")).hexdigest()


def _read_brief(niche: Niche, page_id: str) -> dict:
    path = niche.paths.brief_json(page_id)
    if not path.exists():
        raise UserFixableError(f"No brief at {path}. Create and approve the brief for '{page_id}' first.")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UserFixableError(f"{path.name} is not valid JSON ({exc})") from exc


def _read_draft(niche: Niche, page_id: str) -> str:
    path = niche.paths.draft(page_id)
    if not path.exists():
        raise UserFixableError(f"No draft at {path}. Write the draft first, then run the review.")
    return path.read_text(encoding="utf-8")


def _map_page(niche: Niche, page_id: str) -> dict:
    page = mapio.find_page(mapio.load_map(niche.paths.topical_map), page_id)
    if page is None:
        raise UserFixableError(f"Page '{page_id}' is not in the topical map; check the page id.")
    return page


def _cta_phrases(niche: Niche, brief: dict) -> list[str]:
    lines = [ln.strip(" -*\t") for ln in niche.sections.get(CTA_SECTION, "").splitlines()]
    return [phrase for phrase in [str(brief.get("cta") or ""), *lines] if phrase.strip()]


def failed_rounds(history: list[dict]) -> int:
    return sum(1 for entry in history if entry.get("verdict") != PASS)


# The checks `finalize_review` recomputes from the agents' judgments; every other failure is final at
# `run` (the fact check keeps the scripts' errors when it merges the fact-checker's).
JUDGED_CHECKS = frozenset({"semantic_coverage", "paa_questions", "fanout_coverage", "niche_rules",
                           "information_gain", STANDARDS_CHECK})


def scripted_failures(checks: list[dict]) -> list[dict]:
    """The failures no judgment can turn into a pass: the round fails whatever the reviewers say, so the
    writer fixes them before the reviewer and the fact-checker are dispatched."""
    return [{"id": c["id"], "label": c["label"], "items": list(c["missing"] or c["details"])}
            for c in checks if c["status"] == FAIL and c["id"] not in JUDGED_CHECKS]


# ------------------------------------------------------------------ run

def _page_spec(niche: Niche, page: dict, brief: dict) -> FormatSpec:
    """The format `brief check` wants for the page (`brief.page_format`), never a different one the brief
    names: a brief whose format_id is not exactly that format is refused."""
    expected, problems = page_format(niche, page)
    if expected is None:
        raise UserFixableError("\n".join(problems))
    stated = brief.get("format_id")
    if stated is not None and stated != expected:
        raise UserFixableError(f"The brief's format_id {stated!r} is not the format of this page ('{expected}'). "
                               "Fix: run `content-agent brief check` and correct the brief.")
    return load_format(niche, expected)


def run_review(niche: Niche, page_id: str) -> dict:
    """The deterministic checks. Writes the review json and md; the verdict stays `pending`."""
    gates.require(niche.paths, f"brief:{page_id}")
    page = _map_page(niche, page_id)
    if page["status"] not in REVIEWABLE_STATUSES:
        raise UserFixableError(
            f"Page '{page_id}' is {page['status']}; only pages that are {' or '.join(REVIEWABLE_STATUSES)} "
            "can be reviewed."
        )
    markdown = _read_draft(niche, page_id)
    brief = _read_brief(niche, page_id)
    draft = mdparse.parse_draft(markdown)
    spec = _page_spec(niche, page, brief)
    _require_standards_brief(niche, page_id, brief, spec)
    previous = read_json(review_json_path(niche, page_id), default={}) or {}
    history = list(previous.get("history", []))
    coverage, pending = semantic.semantic_coverage(draft, brief, niche.thresholds)
    pending = _without_fanout(pending, spec)
    found = _run_checks(niche, draft, markdown, brief, spec, coverage)
    result = {
        "page_id": page_id,
        "round": failed_rounds(history) + 1,
        "draft_sha256": draft_digest(markdown),
        "ran_at": now_iso(),
        "checks": found,
        "needs_judgment": pending,
        "scripted_failures": scripted_failures(found),
        "verdict": "pending",
        "history": history,
    }
    kept = passed_sha(previous)
    _save(niche, {**result, "passed_draft_sha256": kept} if kept else result)
    return {**result, "passed_draft_sha256": kept} if kept else result


def _require_standards_brief(niche: Niche, page_id: str, brief: dict, spec: FormatSpec) -> None:
    """A brief approved before the niche moved to seo-acuity was never checked against the standards."""
    if not ws.is_seo_acuity(niche):
        return
    found = brief_standards.problems(brief, str(brief.get("format_id")), spec)
    if found:
        raise UserFixableError(
            f"niche.md says writing_standards: {ws.SEO_ACUITY}, but briefs/{page_id}.brief.json does not meet "
            "the standards (it was probably approved before the switch):\n- " + "\n- ".join(found)
            + f"\nFix the brief, run `content-agent brief render {page_id}`, and approve it again: "
            f"content-agent approve brief:{page_id} --by \"<name>\""
        )


def _run_checks(niche: Niche, draft: Draft, markdown: str, brief: dict, spec: FormatSpec,
                coverage: dict) -> list[dict]:
    results = [
        checks.format_structure(draft, brief, spec, _cta_phrases(niche, brief)),
        coverage,
        semantic.paa_questions(draft, brief),
        checks.featured_snippet(draft, brief),
        checks.internal_links(draft, brief, niche.internal_links),
        checks.niche_rules_placeholder(),
        checks.information_gain_placeholder(),
        checks.main_keyword_placement(draft, brief),
        checks.fact_check(niche, markdown),
        checks.over_optimization(draft, brief, niche.thresholds),
        checks.meta_check(draft),
    ]
    if spec.strict:
        results.insert(1, checks.exact_sections(draft, spec))
    else:
        results.insert(-1, checks.length_check(draft, brief))
        results.append(answer_first.check(draft, brief))
        results += aio_checks.run(draft, niche.language_code, niche.thresholds)
        if fanout.has_items(brief):
            results.append(fanout.coverage_check(draft, brief, frozenset(), niche.thresholds))
    results.append(arabic_register.check(draft, brief, niche.language_code))
    if ws.is_seo_acuity(niche):
        results += standards_checks.run(niche, draft, brief, strict=spec.strict)
    return results


def _save(niche: Niche, review: dict) -> None:
    write_json(review_json_path(niche, review["page_id"]), review)
    write_text(review_md_path(niche, review["page_id"]), review_md.render(review, niche.thresholds.max_review_rounds))


# ------------------------------------------------------------------ finalize

def _read_review(niche: Niche, page_id: str) -> dict:
    review = read_json(review_json_path(niche, page_id))
    if not review:
        raise UserFixableError(f"No review to finalize for '{page_id}'. Run: content-agent review run {page_id}")
    if review.get("verdict") != "pending":
        raise UserFixableError(
            f"The review of '{page_id}' is already finalized ({review['verdict']}). "
            f"Run: content-agent review run {page_id} to start a new round."
        )
    return review


def _read_judgments(niche: Niche, page_id: str, review: dict) -> dict:
    path = niche.paths.judgments(page_id)
    if not path.exists():
        ids = ", ".join(item["id"] for item in review["needs_judgment"]) or "none"
        extra = f", standards. Also add {STANDARDS_TEMPLATE}" if _has_standards(review) else ""
        raise UserFixableError(
            f"{path} does not exist. The reviewer must write it: draft_sha256 = {review['draft_sha256']}, "
            f"items for the pending ids ({ids}), niche_rules, information_gain, language, fact_check{extra}. "
            f"Shape: {JUDGMENTS_TEMPLATE}"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UserFixableError(f"{path.name} is not valid JSON ({exc})") from exc
    checked = judgments.check_shape(data, path.name)
    return standards_judgments.check_shape(checked, path.name) if _has_standards(review) else checked


def _read_factcheck(niche: Niche, page_id: str, digest: str) -> list[dict]:
    """The fact-checker's issues for this very draft."""
    path = niche.paths.factcheck(page_id)
    if not path.exists():
        raise UserFixableError(
            f"{path} does not exist. The fact-checker agent must write it: draft_sha256 = {digest} and the "
            f"issues it found (an empty list when the draft is clean). Shape: {FACTCHECK_TEMPLATE}"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UserFixableError(f"{path.name} is not valid JSON ({exc})") from exc
    issues = judgments.check_factcheck_shape(data, path.name)
    if data.get("draft_sha256") != digest:
        raise UserFixableError(
            f"The fact check is for a different version of the draft (hash mismatch). The fact-checker must "
            f"re-read the current draft and set draft_sha256 to {digest} in {path.name}."
        )
    return issues


def _replace(existing: list[dict], *new: dict) -> list[dict]:
    by_id = {check["id"]: check for check in new}
    return [by_id.get(check["id"], check) for check in existing]


def _verdict(all_checks: list[dict], failed_before: int, max_rounds: int) -> str:
    if not any(check["status"] in (FAIL, NEEDS_JUDGMENT) for check in all_checks):
        return "pass"
    return "escalate" if failed_before + 1 >= max_rounds else "revise"


def finalize_review(niche: Niche, page_id: str, by: str = "review") -> dict:
    """Combine the script's checks with the reviewer's verified judgments into a verdict."""
    gates.require(niche.paths, f"brief:{page_id}")
    review = _read_review(niche, page_id)
    markdown = _read_draft(niche, page_id)
    digest = draft_digest(markdown)
    if review["draft_sha256"] != digest:
        raise UserFixableError(
            f"The draft changed after the review ran. Run: content-agent review run {page_id}, "
            "then have the reviewer write fresh judgments."
        )
    data = _read_judgments(niche, page_id, review)
    if data.get("draft_sha256") != digest:
        raise UserFixableError(
            f"The judgments file is for a different version of the draft (hash mismatch). "
            f"The reviewer must re-read the current draft and set draft_sha256 to {digest}."
        )
    fact_issues = _read_factcheck(niche, page_id, digest)
    draft, brief = mdparse.parse_draft(markdown), _read_brief(niche, page_id)
    found = judgments.verify(data, draft, brief, fact_issues)
    coverage, pending = semantic.semantic_coverage(draft, brief, niche.thresholds, found.accepted)
    pending = _without_fanout(pending, _page_spec(niche, _map_page(niche, page_id), brief))
    base_fact = next(c for c in review["checks"] if c["id"] == "fact_check")
    standards = [standards_judgments.build_check(data, draft, brief)] if _has_standards(review) else []
    fan = [fanout.coverage_check(draft, brief, found.accepted, niche.thresholds)] if _has_fanout(review) else []
    updated = _replace(
        review["checks"], coverage, semantic.paa_questions(draft, brief, found.accepted), *fan,
        judgments.niche_rules_check(found), judgments.information_gain_check(found),
        judgments.merged_fact_check(base_fact, found, draft), *standards,
    )
    history = list(review["history"])
    verdict = _verdict(updated, failed_rounds(history), niche.thresholds.max_review_rounds)
    # The brief and niche.md this round was judged against: a later round keeps judgments only when both
    # are still the same (packfocus).
    entry = {"round": review["round"], "verdict": verdict, "at": now_iso(), "by": by,
             "failed": [c["id"] for c in updated if c["status"] in (FAIL, NEEDS_JUDGMENT)],
             "brief_sha256": content_digest(niche.paths.brief_json(page_id)),
             "niche_sha256": content_digest(niche.paths.niche_file)}
    # A failed round sends the page back to briefed: from there only a new pass or a person's
    # `map set-status ... written` makes it exportable, so an earlier pass no longer vouches for the draft.
    kept = {k: v for k, v in review.items() if k != "passed_draft_sha256"}
    final = {
        **kept, "checks": updated, "needs_judgment": pending, "verdict": verdict,
        "history": [*history, entry], "finalized_at": now_iso(), "warnings": list(found.language),
        **({"passed_draft_sha256": digest} if verdict == "pass" else {}),
        "judgments": {"accepted": sorted(found.accepted), "rejected": list(found.rejected),
                      "unverified_violations": [v.get("rule", "") for v in found.unverified]},
    }
    _save(niche, final)
    write_text(niche.paths.reviewed_draft(page_id), markdown)
    _sync_status(niche, page_id, verdict, by)
    return final


def _sync_status(niche: Niche, page_id: str, verdict: str, by: str) -> None:
    data = mapio.load_map(niche.paths.topical_map)
    status = mapio.find_page(data, page_id)["status"]  # type: ignore[index]
    if verdict == "pass" and status == "briefed":
        moved = mapio.set_status(data, page_id, "written", by=by, note="review passed")
    elif verdict != "pass" and status == "written":
        moved = mapio.set_status(data, page_id, "briefed", by=by, note=f"review {verdict}")
    else:
        return
    mapio.save_map(niche.paths.topical_map, moved, known_types=niche.known_types)


# ------------------------------------------------------------------ score

def score(niche: Niche, page_id: str) -> dict:
    """Semantic coverage only (no gate needed; used by the semantic_score.py wrapper script)."""
    brief = _read_brief(niche, page_id)
    draft = mdparse.parse_draft(_read_draft(niche, page_id))
    return semantic.coverage_report(draft, brief, niche.thresholds)
