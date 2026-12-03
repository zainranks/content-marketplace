"""Validation of the `fact_check` block of niche.md (DESIGN section 5.8) into frozen values."""
from __future__ import annotations

import re
from dataclasses import dataclass

from contentlib.errors import UserFixableError

ROOT_KEY = "fact_check"
SEVERITIES = ("error", "warning")
DEFAULT_SEVERITY = "error"


@dataclass(frozen=True)
class CorpusSpec:
    id: str
    file: str
    quote_pattern: re.Pattern[str]
    citation_pattern: re.Pattern[str] | None
    names_file: str | None
    require_citation: bool


@dataclass(frozen=True)
class RuleSpec:
    id: str
    severity: str
    trigger_patterns: tuple[re.Pattern[str], ...]
    require_patterns: tuple[re.Pattern[str], ...]
    message: str


@dataclass(frozen=True)
class FactCheckConfig:
    corpora: tuple[CorpusSpec, ...] = ()
    rules: tuple[RuleSpec, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not self.corpora and not self.rules


def parse_fact_check(raw: object) -> FactCheckConfig:
    """Validate the raw `fact_check` value from niche.md. Empty or missing gives an empty config."""
    if raw in (None, {}, ""):
        return FactCheckConfig()
    if not isinstance(raw, dict):
        raise UserFixableError(f"niche.md: {ROOT_KEY} must be a mapping with `corpora` and/or `rules`")
    corpora = tuple(_corpus(item, i) for i, item in enumerate(_list(raw.get("corpora"), "corpora")))
    rules = tuple(_rule(item, i) for i, item in enumerate(_list(raw.get("rules"), "rules")))
    _unique([c.id for c in corpora], "corpora")
    _unique([r.id for r in rules], "rules")
    return FactCheckConfig(corpora=corpora, rules=rules)


def _list(value: object, key: str) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        raise UserFixableError(f"niche.md: {ROOT_KEY}.{key} must be a list")
    return value


def _unique(ids: list[str], key: str) -> None:
    for item in ids:
        if ids.count(item) > 1:
            raise UserFixableError(f"niche.md: {ROOT_KEY}.{key} has a duplicate id '{item}'; ids must be unique")


def _where(group: str, index: int, key: str) -> str:
    return f"{ROOT_KEY}.{group}[{index}].{key}"


def _text(item: dict, group: str, index: int, key: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise UserFixableError(f"niche.md: {_where(group, index, key)} is required (a non-empty string)")
    return value


def _regex(pattern: object, where: str, groups: tuple[str, ...] = ()) -> re.Pattern[str]:
    if not isinstance(pattern, str) or not pattern:
        raise UserFixableError(f"niche.md: {where} must be a non-empty regular expression string")
    try:
        compiled = re.compile(pattern)
    except re.error as exc:
        raise UserFixableError(f"niche.md: {where} is not a valid regex ({exc}); fix the pattern") from exc
    for group in groups:
        if group not in compiled.groupindex:
            raise UserFixableError(f"niche.md: {where} needs a named group (?P<{group}>...); add it to the pattern")
    return compiled


def _corpus(item: object, index: int) -> CorpusSpec:
    if not isinstance(item, dict):
        raise UserFixableError(f"niche.md: {ROOT_KEY}.corpora[{index}] must be a mapping")
    cite_raw = item.get("citation_pattern")
    names_file = item.get("names_file") or None
    require = bool(item.get("require_citation", False))
    if require and not cite_raw:
        raise UserFixableError(
            f"niche.md: {_where('corpora', index, 'require_citation')} is true, so set "
            f"{_where('corpora', index, 'citation_pattern')} (how a citation looks) or set require_citation: false"
        )
    if cite_raw and not names_file:
        raise UserFixableError(
            f"niche.md: {_where('corpora', index, 'citation_pattern')} is set, so "
            f"{_where('corpora', index, 'names_file')} (CSV with header name,key) is required"
        )
    return CorpusSpec(
        id=_text(item, "corpora", index, "id"),
        file=_text(item, "corpora", index, "file"),
        quote_pattern=_regex(item.get("quote_pattern"), _where("corpora", index, "quote_pattern"), ("text",)),
        citation_pattern=(
            _regex(cite_raw, _where("corpora", index, "citation_pattern"), ("name", "ref")) if cite_raw else None
        ),
        names_file=str(names_file) if names_file else None,
        require_citation=require,
    )


def _patterns(item: dict, index: int, key: str) -> tuple[re.Pattern[str], ...]:
    where = _where("rules", index, key)
    value = item.get(key)
    if not isinstance(value, list) or not value:
        raise UserFixableError(f"niche.md: {where} must be a non-empty list of regular expressions")
    return tuple(_regex(p, f"{where}[{n}]") for n, p in enumerate(value))


def _rule(item: object, index: int) -> RuleSpec:
    if not isinstance(item, dict):
        raise UserFixableError(f"niche.md: {ROOT_KEY}.rules[{index}] must be a mapping")
    rule_id = _text(item, "rules", index, "id")
    severity = str(item.get("severity") or DEFAULT_SEVERITY)
    if severity not in SEVERITIES:
        raise UserFixableError(
            f"niche.md: {_where('rules', index, 'severity')} must be one of {', '.join(SEVERITIES)}, got '{severity}'"
        )
    return RuleSpec(
        id=rule_id,
        severity=severity,
        trigger_patterns=_patterns(item, index, "trigger_patterns"),
        require_patterns=_patterns(item, index, "require_patterns"),
        message=str(item.get("message") or f"Rule '{rule_id}' failed"),
    )
