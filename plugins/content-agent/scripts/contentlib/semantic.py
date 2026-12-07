"""Semantic coverage of the brief's Must Cover list and the selected PAA questions.

The script only trusts an exact phrase match. Sub-topics, questions and fan-out queries it could not match are
handed to the reviewer (`needs_judgment`), who may confirm a paraphrase with a quote; `finalize`
passes those confirmed ids back in as `accepted`. Entities are script-only.
"""
from __future__ import annotations

from dataclasses import dataclass

from contentlib import textutils
from contentlib.checkresult import FAIL, PASS, make_result, ratio
from contentlib.config import Thresholds
from contentlib.mdparse import Draft

PAA_THRESHOLD = 1.0
FANOUT = "fanout"
JUDGEABLE_KINDS = ("subtopic", "question", FANOUT)


@dataclass(frozen=True)
class Item:
    id: str
    kind: str  # subtopic | entity | question | fanout (counted by fanout.coverage_check only)
    label: str
    terms: tuple[str, ...]


def must_cover_items(brief: dict) -> list[Item]:
    cover = brief.get("must_cover") or {}
    items = [_term_item(raw, "subtopic") for raw in cover.get("subtopics") or []]
    items += [_term_item(raw, "entity") for raw in cover.get("entities") or []]
    items += [Item(str(raw["id"]), "question", str(raw["text"]), (str(raw["text"]),))
              for raw in cover.get("questions") or []]
    items += [_term_item({**raw, "label": raw.get("query")}, FANOUT) for raw in cover.get("fanout") or []
              if not raw.get("skipped")]
    return items


def scored_items(brief: dict) -> list[Item]:
    """The items of the semantic coverage ratio: fan-out queries have their own check."""
    return [item for item in must_cover_items(brief) if item.kind != FANOUT]


def _term_item(raw: dict, kind: str) -> Item:
    label = str(raw.get("label") or "")
    terms = tuple(str(t) for t in raw.get("terms") or [] if str(t).strip()) or ((label,) if label else ())
    return Item(str(raw["id"]), kind, label, terms)


def matched_by_script(item: Item, draft: Draft) -> bool:
    return any(textutils.phrase_match(term, draft.plain_text) == "exact" for term in item.terms)


def is_covered(item: Item, draft: Draft, accepted: frozenset[str]) -> bool:
    if matched_by_script(item, draft):
        return True
    return item.kind in JUDGEABLE_KINDS and item.id in accepted


def semantic_coverage(draft: Draft, brief: dict, thresholds: Thresholds,
                      accepted: frozenset[str] = frozenset()) -> tuple[dict, list[dict]]:
    """The coverage check plus the sub-topics and questions that still need a reviewer's judgment."""
    items = scored_items(brief)
    covered = [item for item in items if is_covered(item, draft, accepted)]
    missing = [item for item in items if item not in covered]
    pending = [
        {"id": item.id, "kind": item.kind, "label": item.label}
        for item in must_cover_items(brief)
        if item.kind in JUDGEABLE_KINDS and not matched_by_script(item, draft) and item.id not in accepted
    ]
    score = ratio(len(covered), len(items))
    threshold = thresholds.semantic_coverage
    details = [f"غُطّي {len(covered)} من {len(items)} عنصر من الـ Must Cover"]
    check = make_result(
        "semantic_coverage", PASS if score >= threshold else FAIL, score=score, threshold=threshold,
        details=details, missing=[f"{item.id}: {item.label}" for item in missing],
    )
    return check, pending


def paa_questions(draft: Draft, brief: dict, accepted: frozenset[str] = frozenset()) -> dict:
    questions = [item for item in must_cover_items(brief) if item.kind == "question"]
    missing = [item for item in questions if not is_covered(item, draft, accepted)]
    score = ratio(len(questions) - len(missing), len(questions))
    return make_result(
        "paa_questions", PASS if not missing else FAIL, score=score, threshold=PAA_THRESHOLD,
        details=[f"{len(questions) - len(missing)} من {len(questions)} سؤال مغطّى"],
        missing=[f"{item.id}: {item.label}" for item in missing],
    )


def coverage_report(draft: Draft, brief: dict, thresholds: Thresholds,
                    accepted: frozenset[str] = frozenset()) -> dict:
    """Coverage numbers for the `review score` command (no gate, no files written)."""
    check, pending = semantic_coverage(draft, brief, thresholds, accepted)
    total = len(scored_items(brief))
    return {
        "page_id": brief.get("page_id"),
        "score": check["score"],
        "threshold": check["threshold"],
        "status": check["status"],
        "covered": total - len(check["missing"]),
        "total": total,
        "missing": check["missing"],
        "needs_judgment": pending,
    }
