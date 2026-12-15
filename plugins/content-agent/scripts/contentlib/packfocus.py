"""The focus of a later review round: what changed since the judged draft, and which judgments still hold.

`review finalize` keeps the judged draft (`reviews/<page>.reviewed.md`) and records, in the round's history
entry, the hashes of the brief and niche.md it was judged against. When the previous judgments (or fact
check) were written for exactly that draft, and the brief and niche.md are unchanged, the next round's
reviewer and fact-checker get the parts that changed and, for each previous judgment, whether the scripts
would still accept it on the new draft. Anything else means no focus: a full review, the safe side.
Finalize still verifies every quote, as in every round.
"""
from __future__ import annotations

from pathlib import Path

from contentlib import draftdiff, judgments, mdparse, review, standards_judgments
from contentlib.errors import UserFixableError
from contentlib.mdparse import Draft
from contentlib.niche import Niche
from contentlib.packparts import Section
from contentlib.store import content_digest, read_json, read_text

KEEP = "the scripts still accept it: keep"
AGAIN = "the quote is gone or no longer accepted: judge again"
REVIEW_RULES = """How to judge this round:
1. Copy every judgment marked "keep" as it was, quote included.
2. Judge again what is marked "judge again", and every id of needs_judgment that is not listed above.
3. Check again every fact issue marked "check again"; keep it while the claim is still wrong.
4. Criteria marked "check the changed and added parts only", the niche rules, the language and the facts: \
read the changed and added parts, and also the intro and the conclusion whenever a body part changed (they \
sum the body up). A rule that demands something be present (a block, a disclaimer, a count) is checked on \
the whole draft: a removed part may have carried it. Elsewhere the previous round's pass holds.
5. Write the whole file with this round's draft_sha256. The scripts verify every quote, as in every round."""
FACT_RULES = """How to check this round:
1. Check again every previous issue whose claim is still in the draft; keep it while the claim is still wrong.
2. Check every claim in the changed and added parts. Wording rewritten to fix a previous issue (its claim is \
gone) gets the strictest look: confirm it against an approved source, never from memory, and when no source \
covers it, report it as a warning.
3. Claims in the unchanged parts passed the previous check: do not check them again.
4. Write the whole file with this round's draft_sha256."""


def _same_inputs(niche: Niche, page_id: str) -> bool:
    """True when the brief and niche.md are the ones the last finalized round was judged against."""
    saved = read_json(niche.paths.review_json(page_id), default=None)
    history = saved.get("history") if isinstance(saved, dict) else None
    last = history[-1] if isinstance(history, list) and history and isinstance(history[-1], dict) else {}
    brief_path = niche.paths.brief_json(page_id)
    return (brief_path.exists() and last.get("brief_sha256") == content_digest(brief_path)
            and last.get("niche_sha256") == content_digest(niche.paths.niche_file))


def _previous(niche: Niche, page_id: str, markdown: str, owned: Path) -> tuple[dict, draftdiff.Changes] | None:
    """The previous file and the changes, when that file was written for the kept draft and the inputs held."""
    old = read_text(niche.paths.reviewed_draft(page_id))
    data = read_json(owned, default=None)
    if old is None or old == markdown or not isinstance(data, dict):
        return None
    if data.get("draft_sha256") != review.draft_digest(old) or not _same_inputs(niche, page_id):
        return None
    return data, draftdiff.compare(old, markdown)


def _change_lines(page_id: str, changes: draftdiff.Changes) -> list[str]:
    return [
        f"The previous round judged reviews/{page_id}.reviewed.md. Since then:",
        f"- changed: {', '.join(changes.changed) or 'none'}",
        f"- added: {', '.join(changes.added) or 'none'}",
        f"- removed: {', '.join(changes.removed) or 'none'}",
        f"- unchanged: {', '.join(changes.unchanged) or 'none'}",
        "",
    ]


def _entries(data: dict, key: str, inner: str) -> list[dict]:
    block = data.get(key)
    found = block.get(inner) if isinstance(block, dict) else None
    return [entry for entry in found or [] if isinstance(entry, dict)]


def _item_lines(data: dict, verified: judgments.Verified) -> list[str]:
    lines = []
    for item in (entry for entry in data.get("items") or [] if isinstance(entry, dict)):
        name = f"- item {item.get('id')}"
        if not item.get("covered"):
            lines.append(f"{name}: not covered: judge again")
        else:
            lines.append(f"{name}: covered, {KEEP if item.get('id') in verified.accepted else AGAIN}")
    if verified.gain == "ok":
        lines.append(f"- information_gain: present, {KEEP}")
    else:
        lines.append("- information_gain: not present or not accepted last round: judge again")
    return lines


def _criterion_line(entry: dict, draft: Draft, brief: dict) -> str:
    name = f"- standards {entry.get('id')}"
    if entry.get("pass") is not True:
        return f"{name}: failed: judge again"
    if not entry.get("evidence"):
        return f"{name}: passed: check the changed and added parts only"
    return f"{name}: passed, {KEEP if standards_judgments.criterion_holds(entry, draft, brief) else AGAIN}"


def _judgment_lines(data: dict, markdown: str, brief: dict) -> list[str]:
    draft = mdparse.parse_draft(markdown)
    lines = _item_lines(data, judgments.verify(data, draft, brief))
    lines += [f"- niche rule violation «{v.get('rule', '')}»: judge again"
              for v in _entries(data, "niche_rules", "violations")]
    lines += [f"- fact issue «{issue.get('claim', '')}»: "
              + ("still in the draft: check again" if _found(markdown, issue.get("claim")) else "gone from the draft")
              for issue in _entries(data, "fact_check", "issues")]
    lines += [_criterion_line(entry, draft, brief) for entry in _entries(data, "standards", "criteria")]
    return lines


def _found(markdown: str, evidence: object) -> bool:
    return isinstance(evidence, (str, list)) and draftdiff.quote_found(markdown, evidence)


def reviewer_focus(niche: Niche, page_id: str, markdown: str, brief: dict) -> Section | None:
    found = _previous(niche, page_id, markdown, niche.paths.judgments(page_id))
    if found is None:
        return None
    data, changes = found
    try:
        judged = _judgment_lines(data, markdown, brief)
    except (UserFixableError, TypeError, KeyError, AttributeError, ValueError):
        return None  # an old judgments file the scripts cannot read: a full review instead
    lines = [*_change_lines(page_id, changes),
             f"The previous judgments (reviews/{page_id}.judgments.json, which you read with this pack), one line "
             "each:", *judged, "", REVIEW_RULES]
    return Section("Focus for this round", f"reviews/{page_id}.reviewed.md", "\n".join(lines))


def factcheck_focus(niche: Niche, page_id: str, markdown: str) -> Section | None:
    found = _previous(niche, page_id, markdown, niche.paths.factcheck(page_id))
    if found is None:
        return None
    data, changes = found
    issues = [issue for issue in data.get("issues") or [] if isinstance(issue, dict)]
    lines = [
        *_change_lines(page_id, changes),
        f"The previous issues (reviews/{page_id}.factcheck.json, which you read with this pack):",
        *[f"- [{issue.get('severity', '')}] «{issue.get('claim', '')}»: "
          + ("still in the draft: check it again" if _found(markdown, issue.get("claim"))
             else "gone from the draft: drop it unless the new text repeats it") for issue in issues],
        *([] if issues else ["- none"]), "", FACT_RULES,
    ]
    return Section("Focus for this round", f"reviews/{page_id}.reviewed.md", "\n".join(lines))
