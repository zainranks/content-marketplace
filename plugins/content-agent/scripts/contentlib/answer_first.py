"""The answer-first check: the intro's first paragraph answers the main question, keyword included.

Search engines and AI answers lift the first direct answer they find, so the intro starts with it:
not a question, not a warm-up, 25-90 words (the writing rules ask for 40-60) and the main keyword.
Messages are Arabic, like the other checks.
"""
from __future__ import annotations

import re

from contentlib import briefdata, mdparse, textutils
from contentlib.checkresult import FAIL, PASS, make_result
from contentlib.mdparse import Block, Draft

ANSWER_MIN_WORDS = 25
ANSWER_MAX_WORDS = 90
QUESTION_MARKS = ("?", "؟")
MATCHING = ("exact", "partial")
_SENTENCE_END = re.compile(r"[.!?؟۔]+(?=\s|$)")


def _without_take_away(draft: Draft) -> list[Block]:
    """The intro's blocks minus a bold label and the list right under it (the Take Away)."""
    blocks = list(mdparse.parse_blocks(draft.intro))
    for index, block in enumerate(blocks):
        if block.kind == "paragraph" and mdparse.is_bold_label(block.text):
            following = blocks[index + 1:index + 2]
            drop = 2 if following and following[0].kind in ("list", "ordered_list") else 1
            return blocks[:index] + blocks[index + drop:]
    return blocks


def _first_paragraph(draft: Draft) -> str | None:
    """The plain text of the first intro paragraph, or None when the intro has none."""
    for block in _without_take_away(draft):
        if block.kind == "paragraph":
            return mdparse.plain_text(block.text)
    return None


def _first_sentence(text: str) -> str:
    """Up to and including the first sentence-final mark (. ! ? ؟ or the Arabic full stop)."""
    match = _SENTENCE_END.search(text)
    return text[: match.end()] if match else text


def _is_question(text: str) -> bool:
    first = _first_sentence(text).strip()
    return first.endswith(QUESTION_MARKS) or briefdata.is_question(first)


def _problems(text: str, keyword: str) -> list[str]:
    found = []
    if _is_question(text):
        found.append("المقدمة تبدأ بسؤال، ابدأ بالإجابة المباشرة وحط السؤال/الهوك بعدها")
    words = textutils.word_count(text)
    if words < ANSWER_MIN_WORDS:
        found.append(f"الفقرة الأولى {words} كلمة، والإجابة المباشرة من {ANSWER_MIN_WORDS} لـ {ANSWER_MAX_WORDS}")
    elif words > ANSWER_MAX_WORDS:
        found.append(f"الفقرة الأولى {words} كلمة، والحد الأقصى {ANSWER_MAX_WORDS}: اختصرها في إجابة مباشرة")
    if keyword and textutils.phrase_match(keyword, text) not in MATCHING:
        found.append(f"الكيوورد «{keyword}» ناقصة في الفقرة الأولى من المقدمة")
    return found


def check(draft: Draft, brief: dict) -> dict:
    keyword = str(brief.get("main_keyword") or "")
    text = _first_paragraph(draft)
    if text is None:
        problems = ["المقدمة ما فيهاش فقرة، ابدأ بإجابة مباشرة تذكر الكيوورد الأساسية"]
    else:
        problems = _problems(text, keyword)
    return make_result("answer_first", FAIL if problems else PASS, score=0.0 if problems else 1.0,
                       threshold=1.0, details=problems)
