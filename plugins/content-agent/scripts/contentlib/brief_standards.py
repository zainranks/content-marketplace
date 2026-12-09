"""The brief rules of the SEO Acuity writing standards (§5): the plan fields a writer needs.

`problems` blocks approval, `warnings` does not. Both are empty-handed for any other profile.
"""
from __future__ import annotations

from contentlib import writing_standards as ws
from contentlib.formats import FormatSpec

SEARCH_INTENT_MIN_WORDS = 6
ORIGINALITY_MIN_WORDS = 6
GAIN_ITEM_MIN_WORDS = 4


def _words(value: object) -> int:
    return len(value.split()) if isinstance(value, str) else 0


def _strings(value: object) -> list[str]:
    return [v for v in value if isinstance(v, str) and v.strip()] if isinstance(value, list) else []


def _statement(brief: dict, key: str, minimum: int, hint: str) -> list[str]:
    if _words(brief.get(key)) >= minimum:
        return []
    return [f"{key} must be a statement of at least {minimum} words ({hint})."]


def _bounded_list(brief: dict, key: str, low: int, high: int) -> list[str]:
    value = brief.get(key)
    if not isinstance(value, list) or not low <= len(value) <= high or len(_strings(value)) != len(value):
        return [f"{key} must be a list of {low}-{high} non-empty strings."]
    return []


def _plan_problems(brief: dict, format_id: str) -> list[str]:
    expected = ws.article_type_for(format_id)
    problems = []
    if brief.get("article_type") != expected:
        problems.append(f"article_type is {brief.get('article_type')!r} but format '{format_id}' is "
                        f"'{expected}': set article_type.")
    if brief.get("tone") not in ws.TONES:
        problems.append(f"tone must be one of {', '.join(ws.TONES)} (ask the person).")
    problems += _statement(brief, "search_intent_statement", SEARCH_INTENT_MIN_WORDS,
                           "\"Someone searching this wants ...\"")
    problems += _statement(brief, "originality_signal", ORIGINALITY_MIN_WORDS,
                           "what only this client can say: experience, data, method")
    items = brief.get("information_gain_items")
    if (not isinstance(items, list) or len(items) < ws.INFORMATION_GAIN_MIN_ITEMS
            or any(_words(i) < GAIN_ITEM_MIN_WORDS for i in items)):
        problems.append(f"information_gain_items must list at least {ws.INFORMATION_GAIN_MIN_ITEMS} items "
                        f"of at least {GAIN_ITEM_MIN_WORDS} words each.")
    problems += _bounded_list(brief, "topic_terms", ws.TOPIC_TERMS_MIN, ws.TOPIC_TERMS_MAX)
    problems += _bounded_list(brief, "audience_terms", ws.AUDIENCE_TERMS_MIN, ws.AUDIENCE_TERMS_MAX)
    return problems


def _objection_problems(objections: object) -> list[str]:
    low, high = ws.OBJECTIONS_MIN, ws.OBJECTIONS_MAX
    if not isinstance(objections, list) or not low <= len(objections) <= high:
        return [f"conversion.objections must hold {low}-{high} objects {{\"objection\", \"answered_in\"}}."]
    bad = [o for o in objections if not (isinstance(o, dict) and _words(o.get("objection"))
                                          and _words(o.get("answered_in")))]
    return ["every conversion.objections item needs a non-empty objection and answered_in."] if bad else []


def _conversion_problems(brief: dict) -> list[str]:
    conversion = brief.get("conversion")
    if not isinstance(conversion, dict):
        return ["conversion is missing: add offer, soft_cta_spots, objections, hard_cta_heading, cta_button."]
    problems = []
    if not _words(conversion.get("offer")):
        problems.append("conversion.offer is empty: name the client's product or service this page sells.")
    spots = conversion.get("soft_cta_spots")
    if not isinstance(spots, list) or not ws.SOFT_CTA_MIN <= len(spots) <= ws.SOFT_CTA_MAX \
            or len(_strings(spots)) != len(spots):
        problems.append(f"conversion.soft_cta_spots must hold {ws.SOFT_CTA_MIN}-{ws.SOFT_CTA_MAX} strings.")
    problems += _objection_problems(conversion.get("objections"))
    if not _words(conversion.get("hard_cta_heading")):
        problems.append("conversion.hard_cta_heading is empty: a command verb that names the value.")
    if not isinstance(conversion.get("cta_button", ""), str):
        problems.append("conversion.cta_button must be a string.")
    return problems


def _outline_answer_problems(brief: dict) -> list[str]:
    outline = [i for i in brief.get("outline") or [] if isinstance(i, dict)]
    missing = [i.get("text") or "?" for i in outline if not _words(i.get("answers"))]
    return [f"outline item '{text}' has no answers: write the one question it answers."
            for text in missing]


def _closing_problems(brief: dict, format_id: str, spec: FormatSpec | None) -> list[str]:
    problems = []
    questions = ((brief.get("must_cover") or {}).get("questions") if isinstance(brief.get("must_cover"), dict)
                 else None)
    count = len(questions) if isinstance(questions, list) else 0
    if not ws.FAQ_MIN_QUESTIONS <= count <= ws.FAQ_MAX_QUESTIONS:
        problems.append(f"must_cover.questions are the FAQ: it needs {ws.FAQ_MIN_QUESTIONS}-"
                        f"{ws.FAQ_MAX_QUESTIONS} questions, found {count}.")
    flag = brief.get("sources_section")
    if not isinstance(flag, bool):
        return [*problems, "sources_section must be true or false."]
    if flag and ws.article_type_for(format_id) == ws.COMMERCIAL:
        problems.append("sources_section must be false for a commercial-service page.")
    has_item = any(isinstance(i, dict) and i.get("section") == ws.SOURCES_SECTION
                   for i in brief.get("outline") or [])
    if flag != has_item:
        problems.append("sources_section is true: add an outline item with section \"sources\"." if flag
                        else "sources_section is false: remove the outline item with section \"sources\".")
    return problems


def problems(brief: dict, format_id: str, spec: FormatSpec | None) -> list[str]:
    """Every SEO Acuity brief problem."""
    found = [*_plan_problems(brief, format_id), *_conversion_problems(brief),
             *_outline_answer_problems(brief), *_closing_problems(brief, format_id, spec)]
    if not isinstance(brief.get("source_content", []), list):
        found.append("source_content must be a list.")
    return found


def warnings(brief: dict) -> list[str]:
    found = []
    conversion = brief.get("conversion")
    if isinstance(conversion, dict) and not _words(conversion.get("cta_button")):
        found.append(f"conversion.cta_button is empty: the writer will put `{ws.CTA_PLACEHOLDER}`.")
    if not _strings(brief.get("source_content")):
        found.append("source_content is empty: list the client's own material (files in sources/, URLs, notes).")
    return found


# ------------------------------------------------------------------ the team's writing guide (2026-12-09)
# Checked by `brief check` only: a brief approved before the guide is not blocked at review.

def _length_problems(brief: dict, format_id: str) -> list[str]:
    article_type = brief.get("article_type") or ws.article_type_for(format_id)
    floor = ws.LENGTH_FLOOR.get(str(article_type))
    length = brief.get("target_length")
    if floor is None or not isinstance(length, dict):
        return []
    low, high = length.get("min_words"), length.get("max_words")
    problems = []
    if isinstance(low, int) and low < floor[0]:
        problems.append(f"target_length.min_words is {low}: a {article_type} article is at least {floor[0]} words "
                        f"(the writing guide: {floor[0]}-{floor[1]}; longer when the competitors are longer).")
    if article_type in ws.LENGTH_CEILING_TYPES and isinstance(high, int) and high > floor[1]:
        problems.append(f"target_length.max_words is {high}: a {article_type} page is at most {floor[1]} words.")
    return problems


def _link_required(brief: dict, other_pages: int, links_on: bool) -> list[str]:
    if not links_on or other_pages <= 0:
        return []
    links = brief.get("internal_links")
    if isinstance(links, list) and any(isinstance(item, dict) and item.get("target") for item in links):
        return []
    return ["internal_links is empty: the writing guide does not accept an article without internal links. "
            "Add at least one page of the map this article can link to."]


def guide_problems(brief: dict, format_id: str, other_pages: int, links_on: bool) -> list[str]:
    """The writing guide's brief rules: the length floor of the article type and at least one internal link
    (unless the map has no other page or the niche turned links off)."""
    return [*_length_problems(brief, format_id), *_link_required(brief, other_pages, links_on)]
