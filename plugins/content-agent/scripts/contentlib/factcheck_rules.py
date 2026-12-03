"""Draft text helpers and the trigger/require rules of the fact check."""
from __future__ import annotations

import re

from contentlib.config import FACTCHECK_RULE_QUOTE_CHARS
from contentlib.factcheck_config import RuleSpec
from contentlib.textutils import strip_marks

_FRONT_MATTER = re.compile(r"\A﻿?---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", re.S)
_FENCE = re.compile(r"^[ \t]*(```|~~~).*?(?:^[ \t]*\1[^\n]*$|\Z)", re.S | re.M)
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")


def strip_fenced_code(text: str) -> str:
    """The draft without fenced code blocks (an unclosed fence hides the rest of the draft)."""
    return _FENCE.sub("\n", text)


def strip_front_matter(text: str) -> str:
    return _FRONT_MATTER.sub("", text, count=1)


def paragraphs(text: str) -> list[str]:
    """Blank-line separated paragraphs of the draft body, without front matter or code blocks."""
    body = strip_fenced_code(strip_front_matter(text))
    return [p.strip() for p in _PARAGRAPH_BREAK.split(body) if p.strip()]


def _any_match(patterns: tuple[re.Pattern[str], ...], raw: str, plain: str) -> bool:
    return any(p.search(raw) or p.search(plain) for p in patterns)


def check_rules(rules: tuple[RuleSpec, ...], draft_text: str) -> list[dict]:
    """One issue per rule per paragraph whose trigger matches but whose require patterns do not."""
    blocks = [(p, strip_marks(p)) for p in paragraphs(draft_text)]
    issues = []
    for rule in rules:
        for raw, plain in blocks:
            if not _any_match(rule.trigger_patterns, raw, plain):
                continue
            if _any_match(rule.require_patterns, raw, plain):
                continue
            issues.append({
                "id": rule.id,
                "severity": rule.severity,
                "kind": "rule",
                "message": rule.message,
                "quote": raw[:FACTCHECK_RULE_QUOTE_CHARS],
                "suggestion": "",
            })
    return issues
