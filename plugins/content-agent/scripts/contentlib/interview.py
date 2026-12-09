"""The interview gate and the automatic brief approval (plan Task 14).

The person answers every page's questions (`brief questions`) in one round; the model writes the answers to
`briefs/<id>.answers.json`; the person approves them once (`approve interview:<id>` or `interview:all-pending`).
`finalize` then checks that the brief says what the person answered and, only then, approves the brief itself.
The automatic approval is recorded only while the interview approval is valid (the answers file is unchanged
since it was approved) and the brief has no problems and no mismatch.

Which brief fields are compared depends on the page, because only the questions asked for the page have answers:
- informational pages: information_gain, angle (`angle`, else classification.content_angle), cta, sources,
  forbidden, and tone under the seo-acuity profile;
- money pages: conversion.offer (offer), conversion.cta_button (cta_code), conversion.objections (objections),
  source_content, and tone under the seo-acuity profile; `conversion.*` is never read for an informational page.
Answers without a brief field (template, pricing_proof, classification_choice) are not compared. The template
answer still counts for a money page that no `page_templates` prefix covers: `brief check` wants the format the
person named, and `finalize` refuses when the person chose to wait for a template (spec §6.3).
"""
from __future__ import annotations

import json
import re

from contentlib import brief, brief_recheck, formats, gates, mapio, questions, store
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.textutils import ARABIC_MARKS

GATE = "interview"
STATUSES_READY_FOR_BRIEF = ("planned", "needs_rewrite")
CHOICE_RECLASSIFY, CHOICE_KEEP = "reclassify", "keep"
_SPACES = re.compile(r"\s+")
_LIST_SEPARATORS = re.compile(r"[\n;؛,،]+")
SHOWN_ANSWER_CHARS = 60


def normalize(text: str) -> str:
    """Casefold, collapse whitespace and drop Arabic diacritics and tatweel, so spelling details never
    make an answer 'missing' from the brief."""
    return _SPACES.sub(" ", ARABIC_MARKS.sub("", text).casefold()).strip()


def _brief_field(*path: str):
    def read(doc: dict) -> object:
        value: object = doc
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        return value
    return read


def _angle(doc: dict) -> object:
    classification = doc.get("classification")
    return doc.get("angle") or (classification.get("content_angle") if isinstance(classification, dict) else None)


# question id -> (field named in messages, how to read it from the brief)
COMPARED = {
    "information_gain": ("information_gain", _brief_field("information_gain")),
    "angle": ("angle", _angle),
    "cta": ("cta", _brief_field("cta")),
    "tone": ("tone", _brief_field("tone")),
    "sources": ("sources", _brief_field("sources")),
    "forbidden": ("forbidden", _brief_field("forbidden")),
    "offer": ("conversion.offer", _brief_field("conversion", "offer")),
    "cta_code": ("conversion.cta_button", _brief_field("conversion", "cta_button")),
    "objections": ("conversion.objections", _brief_field("conversion", "objections")),
    "source_content": ("source_content", _brief_field("source_content")),
}


# ------------------------------------------------------------------ the answers file

def _read_answers(niche: Niche, page_id: str) -> tuple[dict, list[str]]:
    path = niche.paths.answers(page_id)
    name = f"briefs/{path.name}"
    if not path.exists():
        return {}, [f"{name} does not exist: write the person's answers there first."]
    try:
        found = store.read_json(path)
    except ValueError as exc:
        return {}, [f"{name} is not valid JSON ({exc}): fix the syntax."]
    answers = found.get("answers") if isinstance(found, dict) else None
    if not isinstance(answers, dict):
        return {}, [f'{name} must be {{"page_id", "answers": {{<question id>: text}}, "asked_at", '
                    f'"answered_by_message"}}.']
    if found.get("page_id") != page_id:
        return {}, [f"{name} says page_id {found.get('page_id')!r}, not '{page_id}': set page_id."]
    return answers, []


def _page_questions(niche: Niche, page_id: str) -> tuple[list[dict], list[str]]:
    page = mapio.find_page(mapio.load_map(niche.paths.topical_map), page_id)
    if page is None:
        return [], [f"Page '{page_id}' is not in the topical map (see `content-agent map show`)."]
    path = niche.paths.brief_data(page_id)
    try:
        data = questions.require_data(store.read_json(path) if path.exists() else None, page_id)
    except UserFixableError as exc:
        return [], [str(exc)]
    return questions.for_page(niche, page, data)["questions"], []


def _choice(answers: dict) -> str:
    return normalize(str(answers.get(questions.CLASSIFICATION_CHOICE) or ""))


def _option_problems(items: list[dict], answers: dict) -> list[str]:
    """A question that carries `options` is answered with exactly one of them (after `normalize`)."""
    problems = []
    for item in items:
        options = item.get("options")
        answer = answers.get(item["id"])
        if options and isinstance(answer, str) and answer.strip() and normalize(answer) not in map(normalize, options):
            problems.append(f"'{item['id']}' must be one of {', '.join(options)}.")
    return problems


def check_shape(niche: Niche, page_id: str) -> list[str]:
    """What is wrong with briefs/<id>.answers.json: every question of the page needs a non-blank answer."""
    items, problems = _page_questions(niche, page_id)
    asked = [item["id"] for item in items]
    answers, shape = _read_answers(niche, page_id)
    problems = [*problems, *shape]
    if problems:
        return problems
    problems = [f"no answer for '{qid}': ask the person and write the answer." for qid in asked
                if not (isinstance(answers.get(qid), str) and answers[qid].strip())]
    problems += _option_problems(items, answers)
    if questions.CLASSIFICATION_CHOICE in asked and _choice(answers) not in (CHOICE_RECLASSIFY, CHOICE_KEEP):
        problems.append(f"'{questions.CLASSIFICATION_CHOICE}' must be '{CHOICE_RECLASSIFY}' or '{CHOICE_KEEP}'.")
    return problems


def precheck(niche: Niche, gate: str) -> None:
    """Registered for the `interview` gate: the answers are complete before a person approves them."""
    page_id = gate.split(":", 1)[1] if ":" in gate else ""
    problems = check_shape(niche, page_id)
    if problems:
        raise UserFixableError(f"The answers for '{page_id}' are not ready for approval:\n- " + "\n- ".join(problems))


# ------------------------------------------------------------------ approving

def _apply_choice(niche: Niche, page_id: str, by: str) -> None:
    """The person's reclassify/keep answer, applied by the code `brief reclassify` / `brief keep` use."""
    data = store.read_json(niche.paths.brief_data(page_id))
    if not brief_recheck.needs_decision((data or {}).get("classification_check") or {}):
        return
    answers, _ = _read_answers(niche, page_id)
    note = "decided in the interview"
    if _choice(answers) == CHOICE_RECLASSIFY:
        brief_recheck.reclassify(niche, page_id, by, note)
    else:
        brief_recheck.keep(niche, page_id, by, note)


def approve_interview(niche: Niche, page_id: str, by: str, note: str = "") -> dict:
    """Apply the classification choice, then record the approval of the page's answers."""
    gate = f"{gates.INTERVIEW_PREFIX}{page_id}"
    gates.gate_file(niche.paths, gate)
    precheck(niche, gate)
    if not by or not by.strip():
        raise UserFixableError("An approval needs the approver's name: pass --by \"<name>\"")
    _apply_choice(niche, page_id, by.strip())
    return gates.approve(niche.paths, gate, by=by, note=note)


def approve_all_pending(niche: Niche, by: str, note: str = "") -> list[str]:
    """One approval per page that has answers and no valid approval; if any page is not ready, nothing is
    approved and every failing page is named. Returns the approved page ids."""
    pending = gates.pending_interviews(niche.paths)
    failing = {page_id: check_shape(niche, page_id) for page_id in pending}
    failing = {page_id: problems for page_id, problems in failing.items() if problems}
    if failing:
        lines = [f"- {page_id}: " + "; ".join(problems) for page_id, problems in failing.items()]
        raise UserFixableError("Nothing was approved: these pages' answers are not ready:\n" + "\n".join(lines))
    for page_id in pending:
        approve_interview(niche, page_id, by, note)
    return pending


def mark_briefed(niche: Niche, page_id: str, by: str) -> None:
    """Move a planned (or needs_rewrite) page to `briefed` once its brief is approved."""
    if not niche.paths.topical_map.exists():
        return
    data = mapio.load_map(niche.paths.topical_map)
    page = mapio.find_page(data, page_id)
    if page is not None and page["status"] in STATUSES_READY_FOR_BRIEF:
        mapio.save_map(niche.paths.topical_map, mapio.set_status(data, page_id, "briefed", by=by,
                                                                 note="brief approved"))


# ------------------------------------------------------------------ finalize

def _entries(value: object) -> list[str]:
    """The text of a brief value: a string, or one string per list item (objects give all their strings)."""
    if isinstance(value, str):
        return [normalize(value)]
    if isinstance(value, dict):
        return [normalize(" ".join(v for v in value.values() if isinstance(v, str)))]
    return [text for item in value for text in _entries(item)] if isinstance(value, list) else []


NEGATIVE_ANSWERS = frozenset({"no", "لا", "none", "مفيش"})


def _matches(answer: str, value: object) -> bool:
    found = _entries(value)
    if isinstance(value, list):
        if normalize(answer) in NEGATIVE_ANSWERS:
            return not found  # "no / none" means the list is empty, not that it holds the word
        items = [normalize(part) for part in _LIST_SEPARATORS.split(answer) if normalize(part)]
        return bool(items) and all(any(item in entry for entry in found) for item in items)
    return normalize(answer) in " ".join(found)


def mismatches(niche: Niche, page_id: str, doc: dict, answers: dict) -> list[dict]:
    """The compared fields whose brief value does not contain the person's answer."""
    items, _ = _page_questions(niche, page_id)
    found = []
    for qid in (item["id"] for item in items):
        if qid not in COMPARED:
            continue
        label, read = COMPARED[qid]
        if not _matches(str(answers.get(qid) or ""), read(doc)):
            found.append({"field": label, "answer": str(answers[qid])})
    return found


def _refusal(found: list[dict]) -> str:
    shown = "\n".join(f"- {m['field']}: the brief does not contain the answer "
                      f"'{m['answer'][:SHOWN_ANSWER_CHARS]}'" for m in found)
    return ("The brief does not say what the person answered:\n" + shown
            + "\nChange the brief to match the answers (or ask the person and write new answers, "
            "which need a new approval).")


def _unchanged(niche: Niche, page_id: str, digest: str) -> None:
    if store.content_digest(niche.paths.brief_json(page_id)) != digest:
        raise UserFixableError(f"briefs/{page_id}.brief.json changed while it was being checked, so the brief "
                               "was not approved: run `brief finalize` again.")


def _refuse_waiting_page(niche: Niche, page_id: str) -> None:
    """A money page with no template whose person answered "wait" is not briefed: it waits for its template."""
    page = mapio.find_page(mapio.load_map(niche.paths.topical_map), page_id)
    answers, _ = _read_answers(niche, page_id)
    if page is not None and formats.has_no_template(niche, page) and questions.is_wait(
            answers.get(questions.TEMPLATE_QUESTION)):
        raise UserFixableError(questions.WAITING_FOR_TEMPLATE)


def finalize(niche: Niche, page_id: str) -> dict:
    """Approve the brief automatically when the approved interview and the brief agree; refuse otherwise.
    The approval binds the exact brief file that was checked, and stops counting if the answers change."""
    interview_gate = f"{gates.INTERVIEW_PREFIX}{page_id}"
    gates.require(niche.paths, interview_gate)
    shape = check_shape(niche, page_id)  # the questions may have changed since the approval
    if shape:
        raise UserFixableError(f"The approved answers for '{page_id}' no longer fit its questions:\n- "
                               + "\n- ".join(shape) + "\nAsk the person again and approve the new answers.")
    _refuse_waiting_page(niche, page_id)
    digest = store.content_digest(niche.paths.brief_json(page_id)) if niche.paths.brief_json(page_id).exists() else ""
    result = brief.check(niche, page_id)
    if not result["ok"]:
        raise UserFixableError(f"The brief for '{page_id}' has problems, fix them first:\n- "
                               + "\n- ".join(result["problems"]))
    _unchanged(niche, page_id, digest)
    answers, _ = _read_answers(niche, page_id)
    found = mismatches(niche, page_id, json.loads(niche.paths.brief_json(page_id).read_text(encoding="utf-8")),
                       answers)
    if found:
        raise UserFixableError(_refusal(found))
    _unchanged(niche, page_id, digest)
    target = brief.render_to_file(niche, page_id)
    gates.require(niche.paths, interview_gate)  # still the approved answers
    covering = gates.approval(niche.paths, interview_gate)
    person = covering["by"]
    gates.record_auto(niche.paths, f"{gates.BRIEF_PREFIX}{page_id}", f"auto (interview approved by {person})",
                      expected_sha256=digest, requires={interview_gate: covering["sha256"]})
    mark_briefed(niche, page_id, f"auto (interview approved by {person})")
    return {"page_id": page_id, "interview_by": person, "brief_md": f"{target.parent.name}/{target.name}",
            "mismatches": []}
