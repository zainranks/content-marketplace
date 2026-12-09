"""Brief gate logic (plan §4-E): `check`, the rendered file and the approval precheck.

`briefs/<id>.brief.json` is the source of truth; `check` guarantees everything the review
stage reads from it (DESIGN §5.6).
"""
from __future__ import annotations

import json
from pathlib import Path

from contentlib import brief_recheck, brief_render, brief_standards, currentpage, fanout, mapio, questions, store
from contentlib import writing_standards as ws
from contentlib.config import META_DESCRIPTION_MAX_CHARS, META_TITLE_MAX_CHARS
from contentlib.errors import UserFixableError
from contentlib.formats import (
    SNIPPET_TARGETS,
    FormatSpec,
    format_id_for_page,
    has_no_template,
    load_format,
    template_label,
)
from contentlib.niche import Niche, checked_template_name
from contentlib.textutils import normalize_text

INFORMATION_GAIN_MIN_WORDS = 6
SHOWN_ANSWER_CHARS = 60
OUTLINE_LEVELS = (2, 3)
BRIEF_FIELDS_DOC = "its fields are listed in references/brief-json.md of the content-brief skill"


# ------------------------------------------------------------------ check

def _text(brief: dict, key: str) -> str:
    value = brief.get(key)
    return " ".join(value.split()) if isinstance(value, str) else ""


def _items(value: object) -> list:
    return value if isinstance(value, list) else []


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _basic_problems(brief: dict, page: dict, page_id: str) -> list[str]:
    problems = []
    if brief.get("page_id") != page_id:
        problems.append(f"page_id is {brief.get('page_id')!r} but this brief is for '{page_id}': set page_id.")
    for key in ("title", "audience"):
        if not _text(brief, key):
            problems.append(f"{key} is empty: fill it in (ask the human if the data does not answer it).")
    keyword = _text(brief, "main_keyword")
    if not keyword:
        problems.append(f"main_keyword is empty: use the map's keyword '{page['main_keyword']}'.")
    elif keyword != " ".join(page["main_keyword"].split()):
        problems.append(f"main_keyword '{keyword}' differs from the map's '{page['main_keyword']}': "
                        "the brief cannot rename the page's keyword.")
    gain = _text(brief, "information_gain")
    if len(gain.split()) < INFORMATION_GAIN_MIN_WORDS:
        problems.append(f"information_gain must be a real statement of at least {INFORMATION_GAIN_MIN_WORDS} "
                        "words: what this page gives that the ranking pages do not (ask the human).")
    return problems


def _classification_problems(brief: dict, page: dict) -> list[str]:
    found, planned = brief.get("classification"), page["classification"]
    if not isinstance(found, dict):
        return ["classification is missing: copy it from the map page (intent, content_type, content_format)."]
    problems = []
    for key in ("content_type", "content_format"):
        if (found.get(key) or None) != (planned.get(key) or None):
            problems.append(f"classification.{key} is {found.get(key)!r} but the map plans {planned.get(key)!r}: "
                            "change the brief, or reclassify the page in the map first.")
    return problems


def template_answer(niche: Niche, page_id: str) -> str | None:
    """The person's answer to the template question in briefs/<id>.answers.json, or None when there is none.
    A broken answers file counts as none here: the interview reports it (`interview.check_shape`)."""
    path = niche.paths.answers(page_id)
    try:
        found = store.read_json(path) if path.exists() else None
    except ValueError:
        return None
    answers = found.get("answers") if isinstance(found, dict) else None
    value = answers.get(questions.TEMPLATE_QUESTION) if isinstance(answers, dict) else None
    return value.strip() if isinstance(value, str) and value.strip() else None


def _answer_problem(answer: str) -> str:
    return (f"template: إجابة الشخص '{answer[:SHOWN_ANSWER_CHARS]}' مش اسم قالب صالح (حروف إنجليزي صغيرة وأرقام "
            "و - أو _ بس، زي service-page). الحل: اسأل الشخص تاني واكتب اسم القالب بالظبط في answers.json "
            "(إجابة جديدة محتاجة موافقة جديدة).")


def page_format(niche: Niche, page: dict) -> tuple[str | None, list[str]]:
    """The one format id a page's brief must carry and its review reads. It is the page's own format
    (`format_id_for_page`), except for a money page that no `page_templates` prefix covers and whose person
    answered the template question (spec §6.3): then the format they named, as a checked name. None, with the
    problem, when they chose to wait for a template or their answer is not a plain template name."""
    answer = template_answer(niche, page["id"]) if has_no_template(niche, page) else None
    if answer is None:
        return format_id_for_page(niche, page), []
    if questions.is_wait(answer):
        return None, [questions.WAITING_FOR_TEMPLATE]
    try:
        return checked_template_name(answer.casefold()), []
    except UserFixableError:
        return None, [_answer_problem(answer)]


def _format_problems(brief: dict, page: dict, niche: Niche) -> tuple[list[str], FormatSpec | None]:
    expected, problems = page_format(niche, page)
    if expected is None:
        return problems, None
    if brief.get("format_id") != expected:
        hint = " (the person's answer to the template question)" if has_no_template(niche, page) else ""
        problems.append(f"format_id is {brief.get('format_id')!r} but the format for this page is "
                        f"'{expected}'{hint}: set format_id to exactly '{expected}'.")
    try:
        return problems, load_format(niche, expected)
    except UserFixableError as exc:
        return [*problems, f"format '{expected}' cannot be loaded: {exc}"], None


def _scalar_problems(brief: dict) -> list[str]:
    problems = []
    if brief.get("featured_snippet_target") not in SNIPPET_TARGETS:
        problems.append(f"featured_snippet_target must be one of {', '.join(SNIPPET_TARGETS)}.")
    length = brief.get("target_length")
    low, high = (length.get("min_words"), length.get("max_words")) if isinstance(length, dict) else (None, None)
    if not (_is_int(low) and _is_int(high) and 0 < low < high):
        problems.append("target_length must be {\"min_words\": N, \"max_words\": M} with 0 < N < M "
                        "(data.json has a suggestion).")
    return problems


def _action_problems(number: int, item: dict) -> list[str]:
    if item.get("action") in currentpage.ACTIONS:
        return []
    return [f"outline item {number}: action must be one of {', '.join(currentpage.ACTIONS)} (this page is live: "
            "say whether the heading stays as it is, is rewritten, or is new)."]


def _outline_item_problems(number: int, item: object, sections: set[str] | None, spec_id: str,
                           rewrite: bool = False) -> list[str]:
    if not isinstance(item, dict):
        return [f"outline item {number} must be an object with level, text and section."]
    problems = _action_problems(number, item) if rewrite else []
    if not _text(item, "text"):
        problems.append(f"outline item {number} has no text: write the heading.")
    if item.get("level") not in OUTLINE_LEVELS or isinstance(item.get("level"), bool):
        problems.append(f"outline item {number}: level must be 2 or 3.")
    section = item.get("section")
    if section and sections is not None and section not in sections:
        problems.append(f"outline item {number}: section '{section}' is not a section of format {spec_id} "
                        f"(use one of: {', '.join(sorted(sections))}).")
    return problems


def _outline_problems(brief: dict, spec: FormatSpec | None, rewrite: bool = False) -> list[str]:
    outline = brief.get("outline")
    if not isinstance(outline, list) or not outline:
        return ["outline is empty: add the H2/H3 headings, each tagged with its format section."]
    sections = {s.id for s in spec.sections} if spec else None
    problems = [p for n, item in enumerate(outline, start=1)
                for p in _outline_item_problems(n, item, sections, spec.id if spec else "", rewrite)]
    if spec is None:
        return problems
    used = {item.get("section") for item in outline if isinstance(item, dict)}
    problems += [f"required section '{s.id}' ({s.label}) has no outline item: add a heading with "
                 f"section: \"{s.id}\"." for s in spec.sections if s.required and s.placement == "body"
                 and s.id not in used]
    minimum = max((int(c.params["value"]) for c in spec.document_checks if c.type == "min_h2"), default=0)
    h2 = sum(1 for item in outline if isinstance(item, dict) and item.get("level") == 2)
    if h2 < minimum:
        problems.append(f"outline has {h2} level-2 items but format {spec.id} needs at least {minimum} H2.")
    return problems


def _cover_item_problems(kind: str, items: list, seen: set[str]) -> list[str]:
    problems = []
    for number, raw in enumerate(items, start=1):
        if not isinstance(raw, dict):
            problems.append(f"must_cover {kind} {number} must be an object.")
            continue
        item_id = _text(raw, "id")
        name = f"'{item_id}'" if item_id else str(number)
        if not item_id:
            problems.append(f"must_cover {kind} {number} has no id.")
        elif item_id in seen:
            problems.append(f"duplicate id '{item_id}' in must_cover: every id must be unique.")
        seen.add(item_id)
        if kind == "question":
            if not _text(raw, "text"):
                problems.append(f"question {name} has no text.")
            continue
        terms = [t for t in _items(raw.get("terms")) if isinstance(t, str) and t.strip()]
        if not _text(raw, "label"):
            problems.append(f"{kind} {name} has no label.")
        if not terms:
            problems.append(f"{kind} {name} needs a non-empty terms list: the review matches by terms "
                            "(add the word and its spelling variants).")
    return problems


def _fanout_entry_problems(number: int, raw: object, seen: set[str]) -> list[str]:
    if not isinstance(raw, dict):
        return [f"must_cover fanout {number} must be an object."]
    item_id = _text(raw, "id")
    name = f"'{item_id}'" if item_id else str(number)
    problems = []
    if not item_id:
        problems.append(f"must_cover fanout {number} has no id.")
    elif item_id in seen:
        problems.append(f"duplicate id '{item_id}' in must_cover: every id must be unique.")
    seen.add(item_id)
    if raw.get("type") not in fanout.FANOUT_TYPES:
        problems.append(f"fanout {name}: type must be one of {', '.join(fanout.FANOUT_TYPES)}.")
    if not _text(raw, "query"):
        problems.append(f"fanout {name} has no query.")
    if "skipped" in raw and not _text(raw, "skipped"):
        problems.append(f"fanout {name}: skipped must say why (a short reason), or remove it.")
    elif not _text(raw, "skipped") and not [t for t in _items(raw.get("terms")) if isinstance(t, str) and t.strip()]:
        problems.append(f"fanout {name} needs a non-empty terms list: the review matches by terms "
                        "(or set \"skipped\": \"reason\" to leave it out).")
    return problems


def _fanout_problems(niche: Niche, page_id: str, cover: dict, seen: set[str]) -> list[str]:
    entries = cover.get("fanout")
    if "fanout" in cover and not isinstance(entries, list):
        return ["must_cover.fanout must be a list."]
    problems = [p for n, raw in enumerate(_items(entries), start=1) for p in _fanout_entry_problems(n, raw, seen)]
    try:
        planned = fanout.load(niche, page_id)
    except UserFixableError as exc:
        return [*problems, str(exc)]
    have = {normalize_text(_text(e, "query")) for e in _items(entries) if isinstance(e, dict)}
    return [*problems, *[
        f"fanout query '{item['query']}' ({item['type']}) from briefs/{page_id}.fanout.json has no entry in "
        "must_cover.fanout: add {id, type, query, terms}, or \"skipped\": \"reason\"."
        for item in planned if normalize_text(item["query"]) not in have]]


def _must_cover_problems(brief: dict, niche: Niche, page_id: str) -> list[str]:
    cover = brief.get("must_cover")
    if not isinstance(cover, dict):
        return ["must_cover is missing: add subtopics, entities and questions."]
    problems, seen = [], set()
    for kind, key in (("subtopic", "subtopics"), ("entity", "entities"), ("question", "questions")):
        if key in cover and not isinstance(cover[key], list):
            problems.append(f"must_cover.{key} must be a list.")
        problems += _cover_item_problems(kind, _items(cover.get(key)), seen)
    problems += _fanout_problems(niche, page_id, cover, seen)
    if not _items(cover.get("subtopics")):
        problems.append("must_cover has no sub-topic: add at least one (from the competitors' shared headings).")
    return problems


def _link_problems(brief: dict, page: dict, known: set[str], enabled: bool = True) -> list[str]:
    if not enabled:
        return (["this niche has internal_links: false: remove internal_links from the brief."]
                if _items(brief.get("internal_links")) else [])
    problems, targets = [], set()
    for number, item in enumerate(_items(brief.get("internal_links")), start=1):
        target = _text(item, "target") if isinstance(item, dict) else ""
        if not target:
            problems.append(f"internal_links item {number} needs a target (a page id).")
        elif target == page["id"]:
            problems.append(f"internal_links item {number} links to the page itself.")
        elif target not in known:
            problems.append(f"internal_links target '{target}' is not a page in the map.")
        targets.add(target)
    problems += [f"the map plans a link from this page to '{planned}' but the brief leaves it out: add it to "
                 "internal_links." for planned in page["links_to"] if planned not in targets]
    if "internal_links" in brief and not isinstance(brief["internal_links"], list):
        problems.append("internal_links must be a list.")
    return problems


def _meta_warnings(brief: dict) -> list[str]:
    warnings = []
    for key, limit in (("meta_title", META_TITLE_MAX_CHARS), ("meta_description", META_DESCRIPTION_MAX_CHARS)):
        text = _text(brief, key)
        if not text:
            warnings.append(f"{key} is missing: the writer will have to invent it.")
        elif len(text) > limit:
            warnings.append(f"{key} is {len(text)} characters (max {limit}).")
    return warnings


def _warnings(brief: dict, page: dict, data: dict | None) -> list[str]:
    warnings = _meta_warnings(brief)
    if not _text(brief, "cta"):
        warnings.append("cta is empty: say what the reader should do at the end.")
    for key in ("sources", "answers"):
        if not _items(brief.get(key)):
            warnings.append(f"{key} is empty" + (" (the record of the interview with the human)."
                                                  if key == "answers" else "."))
    have = {normalize_text(k) for k in _items(brief.get("secondary_keywords")) if isinstance(k, str)}
    warnings += [f"secondary keyword '{k}' of the page is missing from the brief." for k in page["secondary_keywords"]
                 if normalize_text(k) not in have]
    cover = brief.get("must_cover") if isinstance(brief.get("must_cover"), dict) else {}
    if data and (data.get("serp") or {}).get("paa") and not _items(cover.get("questions")):
        warnings.append("the SERP had PAA questions but must_cover.questions is empty: pick the useful ones.")
    return warnings


def _read_brief(niche: Niche, page_id: str) -> tuple[dict | None, str | None]:
    path = niche.paths.brief_json(page_id)
    if not path.exists():
        return None, (f"No brief at briefs/{path.name}. Run `content-agent brief data {page_id}`, then write the "
                      f"brief from it ({BRIEF_FIELDS_DOC}).")
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, f"briefs/{path.name} is not valid JSON ({exc}): fix the syntax."
    if not isinstance(found, dict):
        return None, f"briefs/{path.name} must hold one JSON object (see {BRIEF_FIELDS_DOC})."
    return found, None


def _read_data(niche: Niche, page_id: str) -> dict | None:
    try:
        found = store.read_json(niche.paths.brief_data(page_id))
    except json.JSONDecodeError:
        return None
    return found if isinstance(found, dict) else None


def _standards_problems(niche: Niche, brief: dict, spec: FormatSpec | None) -> list[str]:
    if not ws.is_seo_acuity(niche):
        return []
    return brief_standards.problems(brief, str(brief.get("format_id")), spec)


def _guide_problems(niche: Niche, brief: dict, page: dict, map_data: dict) -> list[str]:
    if not ws.is_seo_acuity(niche):
        return []
    others = len(mapio.page_ids(map_data) - {page["id"]})
    return brief_standards.guide_problems(brief, str(brief.get("format_id")), other_pages=others,
                                          links_on=niche.internal_links)


def check(niche: Niche, page_id: str) -> dict:
    """{"ok", "problems", "warnings", "rendered"}: a failing brief is data, not an error."""
    map_data = mapio.load_map(niche.paths.topical_map)
    page = mapio.find_page(map_data, page_id)
    if page is None:
        return {"ok": False, "rendered": False, "warnings": [],
                "problems": [f"Page '{page_id}' is not in the topical map (see `content-agent map show`)."]}
    found, error = _read_brief(niche, page_id)
    if found is None:
        return {"ok": False, "problems": [error], "warnings": [], "rendered": False}
    format_problems, spec = _format_problems(found, page, niche)
    data = _read_data(niche, page_id)
    problems = [*_basic_problems(found, page, page_id), *_classification_problems(found, page), *format_problems,
                *_scalar_problems(found), *_outline_problems(found, spec, currentpage.is_rewrite(page)),
                *_must_cover_problems(found, niche, page_id),
                *_link_problems(found, page, mapio.page_ids(map_data), niche.internal_links),
                *_standards_problems(niche, found, spec), *_guide_problems(niche, found, page, map_data),
                *brief_recheck.warnings_for((data or {}).get("classification_check") or {}, page_id)]
    warnings = _warnings(found, page, data) + (brief_standards.warnings(found) if ws.is_seo_acuity(niche) else [])
    result = {"ok": not problems, "problems": problems, "warnings": warnings,
              "rendered": brief_render.is_current(niche, page_id)}
    return {**result, **_current_page_report(niche, page, found)}


def _current_page_report(niche: Niche, page: dict, brief: dict) -> dict:
    """For a live page: which sub-topics and entities of the brief its current text lacks."""
    if not currentpage.is_rewrite(page):
        return {}
    text = store.read_text(niche.paths.brief_current(page["id"]))
    missing = currentpage.missing_must_cover(brief, text) if text else []
    return {"current_page": {"missing_must_cover": missing}}


# ------------------------------------------------------------------ render and the approval gate

def render_to_file(niche: Niche, page_id: str) -> Path:
    """Write briefs/<id>.md from the brief json. Refuses a brief that has problems."""
    result = check(niche, page_id)
    if not result["ok"]:
        raise UserFixableError(f"The brief for '{page_id}' has problems, fix them before rendering:\n- "
                               + "\n- ".join(result["problems"]))
    source = niche.paths.brief_json(page_id)
    map_data = mapio.load_map(niche.paths.topical_map)
    pillar, cluster, _ = next(row for row in mapio.iter_pages(map_data) if row[2]["id"] == page_id)
    doc = json.loads(source.read_text(encoding="utf-8"))
    context = {"pillar": pillar.get("title"), "cluster": cluster.get("title"),
               "format_path": template_label(niche, str(doc.get("format_id"))),
               "rules_file": ws.RULES_FILES[niche.writing_standards], "internal_links": niche.internal_links,
               "seo_acuity": ws.is_seo_acuity(niche)}
    text = brief_render.render_text(doc, _read_data(niche, page_id), context, brief_render.digest_of(source))
    target = niche.paths.brief_md(page_id)
    store.write_text(target, text)
    return target


def precheck(niche: Niche, gate: str) -> None:
    """Registered for the `brief` gate: the brief is complete and its md is rendered from this json."""
    page_id = gate.split(":", 1)[1] if ":" in gate else ""
    if not page_id:
        raise UserFixableError("Name the page: the gate is brief:<page-id>")
    result = check(niche, page_id)
    if not result["ok"]:
        raise UserFixableError(f"The brief for '{page_id}' is not ready for approval:\n- "
                               + "\n- ".join(result["problems"]))
    if not result["rendered"]:
        raise UserFixableError(f"briefs/{page_id}.md is missing or does not match the current brief json. "
                               f"Run `content-agent brief render {page_id}` so the person approves what they read.")
