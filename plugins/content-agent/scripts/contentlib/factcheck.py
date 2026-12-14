"""Fact-check engine: quotes are verified against the niche corpora and trigger/require rules
are applied. Contract: docs/dev/DESIGN.md section 5.8. Generic: every niche detail (corpus file,
what a quote or a citation looks like, the rules) comes from `fact_check` in niche.md.
"""
from __future__ import annotations

import re

from contentlib.config import CITATION_WINDOW_CHARS
from contentlib.factcheck_citation import NameTable, describe, is_cited, load_names, parse_ref, resolve_key
from contentlib.factcheck_config import CorpusSpec, parse_fact_check
from contentlib.factcheck_corpus import (
    Corpus,
    Location,
    closest_unit,
    exact_form,
    find_locations,
    load_corpus,
    location_text,
    tokenize,
)
from contentlib.factcheck_links import check_reference_links
from contentlib.factcheck_rules import check_rules, strip_fenced_code
from contentlib.niche import Niche

_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
LOCATION_SEPARATOR = " | "


def run_factcheck(niche: Niche, draft_text: str) -> list[dict]:
    """Issues found in the draft. Empty when the niche has no fact_check config."""
    config = parse_fact_check(niche.fact_check)
    issues: list[dict] = []
    text = strip_fenced_code(draft_text)
    for index, spec in enumerate(config.corpora):
        issues.extend(_check_corpus(niche, spec, index, text))
    issues.extend(check_rules(config.rules, draft_text))
    issues.extend(check_reference_links(niche, config.reference_links, draft_text))
    return issues


def _issue(spec: CorpusSpec, kind: str, message: str, quote: str, suggestion: str) -> dict:
    return {"id": spec.id, "severity": "error", "kind": kind, "message": message,
            "quote": quote, "suggestion": suggestion}


def _check_corpus(niche: Niche, spec: CorpusSpec, index: int, text: str) -> list[dict]:
    corpus = load_corpus(niche.root / spec.file, f"fact_check.corpora[{index}].file")
    names = _names_for(niche, spec, index)
    matches = list(spec.quote_pattern.finditer(text))
    issues = []
    for number, match in enumerate(matches):
        quote = match.group("text").strip()
        tokens = tokenize(quote)
        if not tokens:
            continue
        locations = find_locations(corpus, tokens)
        if not locations:
            issues.append(_misquote(spec, corpus, quote, tokens))
            continue
        if spec.exact:
            inexact = _check_exact(spec, corpus, quote, locations)
            if inexact:
                issues.append(inexact)
        if names is None or spec.citation_pattern is None:
            continue
        next_start = matches[number + 1].start() if number + 1 < len(matches) else len(text)
        window = _citation_window(text, match.end(), next_start)
        issue = _check_citation(spec, spec.citation_pattern, names, quote, locations, window)
        if issue:
            issues.append(issue)
    return issues


def _names_for(niche: Niche, spec: CorpusSpec, index: int) -> NameTable | None:
    if spec.citation_pattern is None or spec.names_file is None:
        return None
    return load_names(niche.root / spec.names_file, f"fact_check.corpora[{index}].names_file")


def _misquote(spec: CorpusSpec, corpus: Corpus, quote: str, tokens: list[str]) -> dict:
    unit = closest_unit(corpus, tokens)
    suggestion = f"{unit.key}:{unit.number} {unit.text}" if unit else ""
    message = f"Quote does not appear in corpus '{spec.id}'" + ("; closest unit suggested" if unit else "")
    return _issue(spec, "misquote", message, quote, suggestion)


def _check_exact(spec: CorpusSpec, corpus: Corpus, quote: str, locations: list[Location]) -> dict | None:
    """With `exact: true`, the words matched; now every character must too (diacritics, marks, spelling)."""
    wanted = exact_form(quote)
    texts = [location_text(corpus, loc) for loc in locations]
    if any(wanted in exact_form(text) for text in texts):
        return None
    first = locations[0]
    where = f"{first.key}:{first.first}" + (f"-{first.last}" if first.last != first.first else "")
    message = (
        f"Quote matches corpus '{spec.id}' word for word but not character for character "
        "(diacritics, marks or spelling differ); copy it from the corpus exactly"
    )
    return _issue(spec, "inexact_quote", message, quote, f"{where} {texts[0]}")


def _citation_window(text: str, start: int, next_quote_start: int) -> str:
    """Text after a quote in which its citation must start: same paragraph, before the next quote."""
    window = text[start:min(start + CITATION_WINDOW_CHARS, next_quote_start)]
    return _PARAGRAPH_BREAK.split(window, maxsplit=1)[0]


def _where(locations: list[Location], names: NameTable) -> str:
    return LOCATION_SEPARATOR.join(describe(loc, names) for loc in locations)


def _check_citation(
    spec: CorpusSpec, pattern: re.Pattern[str], names: NameTable, quote: str, locations: list[Location], window: str
) -> dict | None:
    found = pattern.search(window)
    truth = _where(locations, names)
    if found is None:
        if not spec.require_citation:
            return None
        return _issue(spec, "missing_citation", f"Quote has no citation after it (corpus '{spec.id}')", quote, truth)
    cited_name, ref = found.group("name").strip(), found.group("ref")
    key = resolve_key(names, cited_name)
    if key is None:
        message = f"Citation names '{cited_name}', which is not in the names file"
        return _issue(spec, "wrong_citation", message, quote, truth)
    ranges = parse_ref(ref)
    if any(is_cited(loc, key, ranges) for loc in locations):
        return None
    message = f"Quote is not in {found.group(0).strip()}"
    return _issue(spec, "wrong_citation", message, quote, truth)

