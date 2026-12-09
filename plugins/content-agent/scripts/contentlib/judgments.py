"""A reviewer's `reviews/<id>.judgments.json` and the fact-checker's `reviews/<id>.factcheck.json`
(DESIGN section 5.7), verified against the draft.

Nothing the reviewer says counts unless its evidence is a real quote: the normalized tokens of the
quote must appear contiguously in the draft (plain text or raw markdown), with at least
`config.EVIDENCE_MIN_WORDS` words (fewer only when the judged item's own text is shorter).
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from contentlib import mdparse, textutils
from contentlib.checkresult import FAIL, PASS, WARN, make_result
from contentlib.checks import information_gain_placeholder, niche_rules_placeholder
from contentlib.config import EVIDENCE_MIN_WORDS
from contentlib.errors import UserFixableError
from contentlib.mdparse import Draft
from contentlib.semantic import JUDGEABLE_KINDS, must_cover_items

FACT_SEVERITIES = ("error", "warning")


@dataclass(frozen=True)
class Verified:
    accepted: frozenset[str]
    rejected: tuple[dict, ...]
    violations: tuple[dict, ...] | None  # None: the reviewer did not report on niche rules
    unverified: tuple[dict, ...]
    gain: str | None  # ok | absent | unverified | None (not reported)
    fact_issues: tuple[dict, ...]
    language: tuple[str, ...]


def check_shape(data: object, source: str) -> dict:
    """Fail fast with a clear message when the judgments file is not shaped as documented."""
    if not isinstance(data, dict):
        raise UserFixableError(f"{source} must be a JSON object")
    _expect(data.get("items", []), list, "items", source)
    for key in ("niche_rules", "information_gain", "language", "fact_check"):
        if key in data:
            _expect(data[key], dict, key, source)
    rules = data.get("niche_rules") or {}
    _expect(rules.get("violations", []), list, "niche_rules.violations", source)
    _expect((data.get("fact_check") or {}).get("issues", []), list, "fact_check.issues", source)
    _expect((data.get("language") or {}).get("issues", []), list, "language.issues", source)
    for name, entries in (("items", data.get("items", [])), ("niche_rules.violations", rules.get("violations", [])),
                          ("fact_check.issues", (data.get("fact_check") or {}).get("issues", [])),
                          ("language.issues", (data.get("language") or {}).get("issues", []))):
        if not all(isinstance(entry, dict) for entry in entries):
            raise UserFixableError(f"{source}: every entry of '{name}' must be a JSON object, not plain text")
    return data


def check_factcheck_shape(data: object, source: str) -> list[dict]:
    """The fact-checker's issues, or a clear message when the file is not shaped as documented."""
    if not isinstance(data, dict):
        raise UserFixableError(f"{source} must be a JSON object")
    issues = data.get("issues", [])
    _expect(issues, list, "issues", source)
    for issue in issues:
        if not isinstance(issue, dict) or not str(issue.get("problem") or "").strip():
            raise UserFixableError(f"{source}: every issue is an object with 'claim', 'problem' and 'severity'")
        if issue.get("severity") not in FACT_SEVERITIES:
            raise UserFixableError(f"{source}: 'severity' must be one of: {', '.join(FACT_SEVERITIES)}")
    return issues


def _expect(value: object, kind: type, name: str, source: str) -> None:
    if not isinstance(value, kind):
        raise UserFixableError(f"{source}: '{name}' must be a {'list' if kind is list else 'JSON object'}")


class _Draft:
    """The draft as token streams, for quote lookups."""

    def __init__(self, draft: Draft) -> None:
        raw = mdparse.without_comments(draft.body)
        self.streams = [textutils.tokens(draft.plain_text), textutils.tokens(raw)]

    def contains(self, needle: list[str]) -> bool:
        span = len(needle)
        return any(
            stream[i:i + span] == needle for stream in self.streams for i in range(len(stream) - span + 1)
        )


def _problem(evidence: object, text: _Draft, own_text: str) -> str | None:
    """Why the evidence does not count, or None when it is a real, long-enough quote."""
    needle = textutils.tokens(str(evidence or ""))
    if not needle:
        return "no evidence quoted"
    required = EVIDENCE_MIN_WORDS
    if own_text.strip():
        required = min(EVIDENCE_MIN_WORDS, max(1, textutils.word_count(own_text)))
    if len(needle) < required:
        return f"evidence is {len(needle)} word(s); at least {required} are needed"
    if not text.contains(needle):
        return "evidence is not found in the draft (quote it exactly)"
    return None


quote_problem = _problem  # public names for the standards judgment, which verifies quotes the same way
DraftText = _Draft


def _verify_items(items: list, text: _Draft, brief: dict) -> tuple[frozenset[str], list[dict]]:
    known = {item.id: item for item in must_cover_items(brief)}
    accepted: set[str] = set()
    rejected: list[dict] = []
    for raw in items:
        item_id = str(raw.get("id", "")) if isinstance(raw, dict) else ""
        item = known.get(item_id)
        reason = None
        if item is None:
            reason = "unknown id (not in the brief's Must Cover)"
        elif item.kind not in JUDGEABLE_KINDS:
            reason = "entities are matched by the script only; add the term to the draft"
        elif not raw.get("covered"):
            reason = "reviewer marked it not covered"
        else:
            reason = _problem(raw.get("evidence"), text, item.label)
        if reason:
            rejected.append({"id": item_id, "reason": reason})
        else:
            accepted.add(item_id)
    return frozenset(accepted), rejected


def _verify_violations(raw: list, text: _Draft) -> tuple[list[dict], list[dict]]:
    verified, dropped = [], []
    for violation in raw:
        problem = _problem(violation.get("evidence"), text, str(violation.get("rule") or ""))
        (dropped if problem else verified).append(violation)
    return verified, dropped


def _verify_gain(raw: dict | None, text: _Draft, brief: dict) -> str | None:
    if raw is None:
        return None
    if not raw.get("present"):
        return "absent"
    return "unverified" if _problem(raw.get("evidence"), text, str(brief.get("information_gain") or "")) else "ok"


def verify(data: dict, draft: Draft, brief: dict, fact_issues: Sequence[dict] = ()) -> Verified:
    """`fact_issues` are the fact-checker's; they are counted together with the reviewer's own."""
    text = _Draft(draft)
    accepted, rejected = _verify_items(data.get("items", []), text, brief)
    rules = data.get("niche_rules")
    violations, dropped = (None, []) if rules is None else _verify_violations(rules.get("violations", []), text)
    language = tuple(
        f"{i.get('problem', '')}: «{i.get('evidence', '')}» ← {i.get('fix', '')}"
        for i in (data.get("language") or {}).get("issues", [])
    )
    return Verified(
        accepted=accepted, rejected=tuple(rejected),
        violations=None if violations is None else tuple(violations), unverified=tuple(dropped),
        gain=_verify_gain(data.get("information_gain"), text, brief),
        fact_issues=(*(data.get("fact_check") or {}).get("issues", []), *fact_issues), language=language,
    )


# ------------------------------------------------------------------ checks built from the verified judgments

def niche_rules_check(found: Verified) -> dict:
    if found.violations is None:
        return niche_rules_placeholder()
    details = [f"unverified violation dropped (evidence not in the draft): {v.get('rule', '')}"
               for v in found.unverified]
    missing = [f"{v.get('rule', '')}: {v.get('fix', '')} («{v.get('evidence', '')}»)" for v in found.violations]
    return make_result("niche_rules", FAIL if missing else PASS, details=details, missing=missing)


def information_gain_check(found: Verified) -> dict:
    if found.gain is None:
        return information_gain_placeholder()
    if found.gain == "ok":
        return make_result("information_gain", PASS)
    reason = {"absent": "المراجِع لم يجد Information Gain في الدرافت",
              "unverified": "اقتباس الـ Information Gain غير موجود في الدرافت"}[found.gain]
    return make_result("information_gain", FAIL, missing=[f"أضف الـ Information Gain من البريف: {reason}"])


def merged_fact_check(base: dict, found: Verified, draft: Draft) -> dict:
    """The script's fact check plus the reviewer's issues (an error fails the check)."""
    text = _Draft(draft)
    errors, warnings = list(base["missing"]), list(base["details"])
    failed = base["status"] == FAIL
    for issue in found.fact_issues:
        quote = str(issue.get("claim", ""))
        needle = textutils.tokens(quote)
        note = "" if needle and text.contains(needle) else " (unverified: claim not found verbatim in the draft)"
        line = f"{issue.get('problem', '')}: «{quote}»{note}"
        if issue.get("severity") == "error":
            errors.append(line)
            failed = True
        else:
            warnings.append(line)
    status = FAIL if failed else WARN if warnings or base["status"] == WARN else PASS
    return make_result("fact_check", status, details=warnings, missing=errors)
