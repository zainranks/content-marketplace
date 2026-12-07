"""Query fan-out: the sub-queries an AI answer engine expands one query into.

The seo-researcher writes `briefs/<id>.fanout.json` (`{"main_keyword", "items": [{"type", "query"}]}`);
the brief carries each query under `must_cover.fanout` and the review checks the draft covers them.
Fan-out items are judged like sub-topics but counted only here, never in `semantic_coverage`.
"""
from __future__ import annotations

import json

from contentlib import semantic, store
from contentlib.briefdata import QUESTION_DUPLICATE_SIMILARITY
from contentlib.checkresult import FAIL, PASS, make_result, ratio
from contentlib.config import Thresholds
from contentlib.errors import UserFixableError
from contentlib.mdparse import Draft
from contentlib.niche import Niche
from contentlib.textutils import normalize_text, similarity

FANOUT_TYPES = ("reformulation", "entity-expansion", "comparative", "temporal", "intent-shifted", "attribute",
                "local", "follow-up")
FILE_SHAPE = '{"main_keyword": "...", "items": [{"type": "<one of the fan-out types>", "query": "..."}]}'


def _fail(name: str, problem: str) -> UserFixableError:
    return UserFixableError(f"briefs/{name}: {problem} Fix the file (shape: {FILE_SHAPE}).")


def _valid_item(number: int, raw: object, name: str) -> dict:
    if not isinstance(raw, dict):
        raise _fail(name, f"items[{number}] must be an object with type and query.")
    if raw.get("type") not in FANOUT_TYPES:
        raise _fail(name, f"items[{number}].type is {raw.get('type')!r}: use one of {', '.join(FANOUT_TYPES)}.")
    query = raw.get("query")
    if not isinstance(query, str) or not query.strip():
        raise _fail(name, f"items[{number}].query must be a non-empty string.")
    return {"type": raw["type"], "query": " ".join(query.split())}


def _paa_questions(niche: Niche, page_id: str) -> list[str]:
    try:
        data = store.read_json(niche.paths.brief_data(page_id))
    except json.JSONDecodeError:
        return []
    paa = ((data or {}).get("serp") or {}).get("paa") if isinstance(data, dict) else None
    return [q for q in paa or [] if isinstance(q, str)]


def _duplicates(query: str, questions: list[str]) -> bool:
    return any(similarity(normalize_text(query), normalize_text(q)) >= QUESTION_DUPLICATE_SIMILARITY
               for q in questions)


def load(niche: Niche, page_id: str) -> list[dict]:
    """The researcher's fan-out items (validated), minus those that repeat a PAA question. [] without a file."""
    path = niche.paths.fanout_json(page_id)
    if not path.exists():
        return []
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise _fail(path.name, f"is not valid JSON ({exc}).") from exc
    if not isinstance(found, dict):
        raise _fail(path.name, "must hold one JSON object.")
    raw_items = found.get("items")
    if not isinstance(raw_items, list):
        raise _fail(path.name, "items must be a list.")
    items = [_valid_item(n, raw, path.name) for n, raw in enumerate(raw_items, start=1)]
    questions = _paa_questions(niche, page_id)
    return [item for item in items if not _duplicates(item["query"], questions)]


def _entries(brief: dict) -> list[dict]:
    entries = (brief.get("must_cover") or {}).get("fanout")
    return [e for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []


def has_items(brief: dict) -> bool:
    """True when the brief has at least one fan-out entry that is not skipped."""
    return any(not e.get("skipped") for e in _entries(brief))


def coverage_check(draft: Draft, brief: dict, accepted: frozenset[str], thresholds: Thresholds) -> dict:
    """Share of the brief's fan-out queries the draft covers (by term match or a verified reviewer judgment)."""
    items = [i for i in semantic.must_cover_items(brief) if i.kind == semantic.FANOUT]
    missing = [i for i in items if not semantic.is_covered(i, draft, accepted)]
    score = ratio(len(items) - len(missing), len(items))
    return make_result(
        "fanout_coverage", PASS if score >= thresholds.fanout_coverage else FAIL, score=score,
        threshold=thresholds.fanout_coverage,
        details=[f"غُطّي {len(items) - len(missing)} من {len(items)} سؤال Fan-out"],
        missing=[f"{i.id}: {i.label}" for i in missing],
    )
