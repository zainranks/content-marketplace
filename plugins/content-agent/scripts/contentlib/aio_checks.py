"""AI-citability checks (Google AI Overview / ChatGPT): each H2 opens with a short self-contained answer,
sentences stay short, facts are dense and the page has some list or table structure.

Only non-strict formats get them. CTA, conclusion, FAQ and sources sections (by section marker) are
not judged. Messages are Arabic, like the other checks.
"""
from __future__ import annotations

import re

from contentlib import mdparse, textutils
from contentlib.checkresult import FAIL, PASS, WARN, make_result, ratio
from contentlib.config import Thresholds
from contentlib.mdparse import Draft, Section

SKIPPED_MARKERS = frozenset({"hard_cta", "conclusion", "faq", "sources"})
ENGLISH = "en"
PERCENT = 100
MIN_NAME_WORDS = 2
LONGEST_SHOWN = 5
SNIPPET_CHARS = 90
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟۔])\s+")
_DIGIT = re.compile(r"\d")
_CAPITALISED = re.compile(r"^[A-Z][A-Za-z'’-]*$")


def _eligible(draft: Draft) -> list[Section]:
    return [s for s in draft.sections if s.marker not in SKIPPED_MARKERS]


def _paragraphs(markdown: str) -> list[str]:
    """Plain text of the real paragraphs (no bold labels, lists, tables, code)."""
    return [mdparse.plain_text(b.text) for b in mdparse.parse_blocks(markdown)
            if b.kind == "paragraph" and not mdparse.is_bold_label(b.text)]


def _body_paragraphs(draft: Draft) -> list[str]:
    found = _paragraphs(draft.intro)
    for section in _eligible(draft):
        found += _paragraphs(section.body)
    return found


def _sentences(paragraphs: list[str]) -> list[str]:
    parts = (p for text in paragraphs for p in _SENTENCE_SPLIT.split(text))
    return [s.strip() for s in parts if textutils.word_count(s)]


def lead_density(draft: Draft, thresholds: Thresholds) -> dict:
    sections = _eligible(draft)
    weak = []
    for section in sections:
        paragraphs = _paragraphs(section.body)
        if not paragraphs or textutils.word_count(paragraphs[0]) > thresholds.lead_max_words:
            weak.append(section.heading.text)
    share = ratio(len(sections) - len(weak), len(sections))
    ok = share >= thresholds.lead_density_min
    details = [] if ok else [f"«{h}»: الفقرة الأولى أطول من {thresholds.lead_max_words} كلمة أو مفقودة" for h in weak]
    return make_result("lead_density", PASS if ok else FAIL, score=share,
                       threshold=thresholds.lead_density_min, details=details)


def sentence_length(draft: Draft, language_code: str, thresholds: Thresholds) -> dict:
    limit = thresholds.sentence_words_max_en if language_code.lower().startswith(ENGLISH) \
        else thresholds.sentence_words_max_ar
    sentences = _sentences(_body_paragraphs(draft))
    lengths = [textutils.word_count(s) for s in sentences]
    average = sum(lengths) / len(lengths) if lengths else 0.0
    if average <= limit:
        return make_result("sentence_length", PASS, score=average, threshold=limit)
    longest = sorted(sentences, key=textutils.word_count, reverse=True)[:LONGEST_SHOWN]
    details = [f"متوسط طول الجملة {average:.0f} كلمة والحد {limit}"]
    details += [_shorten(s) for s in longest]
    return make_result("sentence_length", WARN, score=average, threshold=limit, details=details)


def _shorten(sentence: str) -> str:
    words = textutils.word_count(sentence)
    text = sentence if len(sentence) <= SNIPPET_CHARS else sentence[:SNIPPET_CHARS].rstrip() + "…"
    return f"({words} كلمة) {text}"


def _count_facts(sentence: str, english: bool) -> int:
    tokens = sentence.split()
    facts = sum(1 for t in tokens if _DIGIT.search(t))
    return facts + (_count_names(tokens[1:]) if english else 0)


def _count_names(tokens: list[str]) -> int:
    names, run = 0, 0
    for token in [*tokens, ""]:
        run = run + 1 if _CAPITALISED.match(token.strip(".,;:()\"'")) else 0
        names += run == MIN_NAME_WORDS
    return names


def fact_density(draft: Draft, language_code: str, thresholds: Thresholds) -> dict:
    english = language_code.lower().startswith(ENGLISH)
    paragraphs = _body_paragraphs(draft)
    words = sum(textutils.word_count(p) for p in paragraphs)
    facts = sum(_count_facts(s, english) for s in _sentences(paragraphs))
    share = facts / words if words else 0.0
    minimum = thresholds.fact_density_min / PERCENT
    if words == 0 or share >= minimum:
        return make_result("fact_density", PASS, score=share, threshold=minimum)
    detail = f"{facts} معلومة محددة (رقم أو اسم) في {words} كلمة، والمطلوب {thresholds.fact_density_min:g} لكل 100 كلمة"
    return make_result("fact_density", WARN, score=share, threshold=minimum, details=[detail])


def structure(draft: Draft) -> dict:
    found = mdparse.has_unordered_list(draft.body) or mdparse.has_table(draft.body)
    details = [] if found else ["لا توجد قائمة نقطية ولا جدول، أضف واحدًا منهما لتسهيل الاقتباس"]
    return make_result("structure", PASS if found else WARN, score=1.0 if found else 0.0,
                       threshold=1.0, details=details)


def run(draft: Draft, language_code: str, thresholds: Thresholds) -> list[dict]:
    return [
        lead_density(draft, thresholds),
        sentence_length(draft, language_code, thresholds),
        fact_density(draft, language_code, thresholds),
        structure(draft),
    ]
