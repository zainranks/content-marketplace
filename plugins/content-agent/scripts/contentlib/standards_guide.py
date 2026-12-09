"""The team's writing guide (إرشادات الكتابة, 2026-12-09) on top of the SEO Acuity standards.

Keywords sit in their H2 and in the first paragraph under it: the main keyword in the first H2 (the first
section after the intro), every secondary keyword in an H2 of its own. Messages are Arabic and say what to
change, like the rest of `standards_checks`.
"""
from __future__ import annotations

from contentlib import mdparse, textutils
from contentlib.mdparse import Draft, Section

MATCHING = ("exact", "partial")


def _mentions(keyword: str, text: str) -> bool:
    return textutils.phrase_match(keyword, text) in MATCHING


def _first_paragraph(section: Section) -> str:
    """The first paragraph under the H2, before any H3: the bridge paragraph when H3s follow. '' if none."""
    for block in mdparse.parse_blocks(section.body):
        if block.kind == "heading":
            return ""
        text = mdparse.plain_text(block.text) if block.kind == "paragraph" else ""
        if text.strip():  # a comment-only line is not the paragraph a reader sees
            return text
    return ""


def main_keyword_in_first_paragraph(draft: Draft, brief: dict) -> list[str]:
    keyword = str(brief.get("main_keyword") or "").strip()
    if not keyword or not draft.sections or _mentions(keyword, _first_paragraph(draft.sections[0])):
        return []
    heading = draft.sections[0].heading.text
    return [f"أول فقرة تحت أول H2 «{heading}» لازم تحتوي الكيوورد «{keyword}»: اكتبها في أول جملة تحت العنوان"]


def _secondaries(brief: dict) -> list[str]:
    """The brief's secondary keywords, without blanks, repeats or the main keyword itself."""
    main = textutils.normalize_text(str(brief.get("main_keyword") or ""))
    value = brief.get("secondary_keywords") or []
    found: dict[str, str] = {}
    for item in value if isinstance(value, list) else []:
        text = " ".join(str(item).split())
        key = textutils.normalize_text(text)
        if key and key != main:
            found.setdefault(key, text)
    return list(found.values())


def _secondary_problem(keyword: str, sections: tuple[Section, ...]) -> str | None:
    headed = [s for s in sections if _mentions(keyword, s.heading.text)]
    if not headed:
        return f"الكيوورد الثانوية «{keyword}»: مالهاش عنوان H2 خاص بيها، أضف H2 فيه الكيوورد وفقرة تحته فيها الكيوورد"
    if any(_mentions(keyword, _first_paragraph(s)) for s in headed):
        return None
    return (f"الكيوورد الثانوية «{keyword}»: موجودة في عنوان «{headed[0].heading.text}» لكن مش في أول فقرة "
            "تحته، اكتبها في أول جملة تحت العنوان")


def secondary_keywords_in_h2(draft: Draft, brief: dict) -> list[str]:
    problems = (_secondary_problem(keyword, draft.sections) for keyword in _secondaries(brief))
    return [problem for problem in problems if problem]
