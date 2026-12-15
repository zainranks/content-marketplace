"""Arabic articles are written in Modern Standard Arabic (الفصحى): a check for colloquial (Egyptian) words.

The list holds only words that are colloquial and never Standard Arabic in an article (عشان, إزاي, اللي, مش,
كده ...). Words that are colloquial in one sense and Standard in another (يعني, حاجة, زي, خالص, قوي, دول) are
left out: the reviewer judges the register as a whole. The page's own keywords are left alone where they
stand (people search in dialect, and the keyword is placed as it is), and so are the client's CTA boxes and
videos, whose labels come from the client's library.
"""
from __future__ import annotations

from collections import Counter

from contentlib import mdparse, media, textutils
from contentlib.checkresult import FAIL, PASS, make_result
from contentlib.mdparse import Draft

CHECK_ID = "arabic_register"
ARABIC = "ar"
COLLOQUIAL_WORDS = (
    "عشان", "علشان", "ازاي", "إزاي", "إزاى", "دلوقتي", "دلوقت", "كده", "كدا", "ده", "اللي", "إللي", "مش", "مفيش",
    "مافيش", "بتاع", "بتاعة", "بتاعت", "بتوع", "بتاعك", "بتاعتك", "عايز", "عايزة", "عايزين", "عايزها", "عاوز",
    "عاوزة", "عاوزين", "بقى", "أوي", "اوي", "برضه", "برضو", "كمان", "إمتى", "امتى", "فين", "منين", "بكام", "ليه",
    "مين", "إحنا", "احنا", "إنتوا", "انتوا", "انتو", "كويس", "كويسة", "اتنين", "تلاتة", "شوية", "لسه", "لسة",
    "خلاص", "يلا", "أهو", "اهو", "بس", "هيكون", "هتكون", "بيكون", "بتكون", "تستاهل", "يستاهل", "ظبط", "تظبط",
    "اظبط", "يظبط", "نظبط", "تظبيط",
)
COLLOQUIAL = frozenset(textutils.normalize_text(word) for word in COLLOQUIAL_WORDS)
CONJUNCTIONS = ("و", "ف")  # written joined to the next word: ومنين، واللي، فمش
PUNCTUATION = ".,،؛;:!?؟()[]{}«»\"'*_`"


def is_colloquial(token: str) -> bool:
    """A normalized token that is a colloquial word, alone or behind a joined و / ف."""
    return token in COLLOQUIAL or (token[:1] in CONJUNCTIONS and token[1:] in COLLOQUIAL)


def _texts(draft: Draft) -> list[str]:
    """The prose a reader sees: meta title and description, headings and body, without boxes, videos or code."""
    blocks = [block for block in mdparse.parse_blocks(draft.body) if block.kind != "code"]
    skipped = media.media_indexes(blocks)
    meta = [str(draft.meta.get(key) or "") for key in ("meta_title", "meta_description")]
    return meta + [mdparse.plain_text(block.text) for index, block in enumerate(blocks) if index not in skipped]


def _pairs(text: str) -> list[tuple[str, str]]:
    """(normalized token, the word as written) for every token of the text."""
    return [(token, word.strip(PUNCTUATION)) for word in text.split() for token in textutils.tokens(word)]


def _exempt(tokens: list[str], keywords: list[list[str]]) -> set[int]:
    """Positions covered by one of the page's keywords, written as the keyword is."""
    covered: set[int] = set()
    for needle in (keyword for keyword in keywords if keyword):
        span = len(needle)
        for start in range(len(tokens) - span + 1):
            if tokens[start:start + span] == needle:
                covered.update(range(start, start + span))
    return covered


def found_words(draft: Draft, brief: dict) -> Counter:
    """Each colloquial word as written, with how many times it appears outside the keywords."""
    keywords = [textutils.tokens(str(k)) for k in [brief.get("main_keyword"), *(brief.get("secondary_keywords") or [])]
                if k]
    found: Counter = Counter()
    for text in _texts(draft):
        pairs = _pairs(text)
        exempt = _exempt([token for token, _ in pairs], keywords)
        found.update(word for index, (token, word) in enumerate(pairs) if is_colloquial(token) and index not in exempt)
    return found


def check(draft: Draft, brief: dict, language_code: str) -> dict:
    if language_code != ARABIC:
        return make_result(CHECK_ID, PASS, details=["not an Arabic page"])
    found = found_words(draft, brief)
    if not found:
        return make_result(CHECK_ID, PASS)
    missing = [f"كلمة عامية «{word}» ({count} مرة): اكتبها بالفصحى" for word, count in found.most_common()]
    return make_result(CHECK_ID, FAIL, missing=missing)
