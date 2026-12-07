"""Evaluate one format-template check (`formats.CheckSpec`) against a piece of a draft.

`evaluate` returns None when the check holds, otherwise an Arabic sentence that names the check
type and says exactly what to fix (technical tokens stay in English).
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Sequence

from contentlib import mdparse, textutils
from contentlib.formats import CheckSpec
from contentlib.mdparse import Block, Draft

_LINK = re.compile(r"\[[^\]]+\]\([^)\s]+\)")
_LIST_ITEM = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+\S", re.M)
ITEM_HEADING_LEVEL = 3
_STRUCTURE_BLOCKS = ("paragraph", "list", "ordered_list", "table", "code")


def evaluate(check: CheckSpec, text: str, draft: Draft, cta_phrases: Sequence[str] = ()) -> str | None:
    handler = _HANDLERS[check.type]
    return handler(check, text, draft, tuple(cta_phrases))


def _max_words(check: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    words, limit = mdparse.count_words(text), int(check.params["value"])
    return None if words <= limit else f"max_words: {words} كلمة والحد الأقصى {limit}، اختصر القسم"


def _min_words(check: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    words, limit = mdparse.count_words(text), int(check.params["value"])
    return None if words >= limit else f"min_words: {words} كلمة فقط والحد الأدنى {limit}، أضف شرحًا"


def _min_numbered(check: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    found = mdparse.count_ordered_items(text) + mdparse.count_numbered_headings(text)
    need = int(check.params["value"])
    return None if found >= need else f"min_numbered_items: {found} عنصر مرقم والمطلوب {need} على الأقل"


def _min_subheadings(check: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    found = sum(1 for b in mdparse.parse_blocks(text) if b.kind == "heading" and b.level >= ITEM_HEADING_LEVEL)
    need = int(check.params["value"])
    return None if found >= need else f"min_subheadings: {found} عنوان فرعي (H3) والمطلوب {need} على الأقل"


def _min_h2(check: CheckSpec, _t: str, draft: Draft, _c: tuple) -> str | None:
    need = int(check.params["value"])
    return None if len(draft.sections) >= need else f"min_h2: {len(draft.sections)} عناوين H2 والمطلوب {need} على الأقل"


def _has_table(_k: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    return None if mdparse.has_table(text) else "has_table: لا يوجد جدول، أضف جدول markdown"


def _has_list(_k: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    if mdparse.has_unordered_list(text) or mdparse.count_ordered_items(text):
        return None
    return "has_list: لا توجد قائمة، أضف قائمة نقطية أو مرقمة"


def _has_ordered_list(_k: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    return None if mdparse.count_ordered_items(text) else "has_ordered_list: لا توجد قائمة مرقمة"


def _has_cta(_k: CheckSpec, text: str, _d: Draft, cta_phrases: tuple) -> str | None:
    if _LINK.search(text) or any(textutils.phrase_match(p, text) == "exact" for p in cta_phrases if p.strip()):
        return None
    return "has_cta: لا يوجد CTA، أضف رابطًا أو عبارة الـ CTA الافتراضية"


def _intro_words(check: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    words = mdparse.count_words(text)
    low, high = check.params.get("min"), check.params.get("max")
    if low is not None and words < low:
        return f"intro_words: المقدمة {words} كلمة والحد الأدنى {int(low)}"
    if high is not None and words > high:
        return f"intro_words: المقدمة {words} كلمة والحد الأقصى {int(high)}"
    return None


def _first_paragraph_words(check: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    first = next((b for b in mdparse.parse_blocks(text) if b.kind == "paragraph"), None)
    if first is None:
        return "first_paragraph_words: لا توجد فقرة في القسم، ابدأه بفقرة"
    words = mdparse.count_words(first.text)
    low, high = check.params.get("min"), check.params.get("max")
    if low is not None and words < low:
        return f"first_paragraph_words: أول فقرة {words} كلمة والحد الأدنى {int(low)}"
    if high is not None and words > high:
        return f"first_paragraph_words: أول فقرة {words} كلمة والحد الأقصى {int(high)}"
    return None


def _item_signatures(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """(heading, block-kind signature) for every H3 item of a section."""
    items: list[tuple[str, list[str]]] = []
    for block in mdparse.parse_blocks(text):
        if block.kind == "heading" and block.level <= ITEM_HEADING_LEVEL:
            items.append((block.text, []) if block.level == ITEM_HEADING_LEVEL else ("", []))
        elif items and items[-1][0]:
            items[-1][1].append(_kind(block))
    return [(name, _collapse(kinds)) for name, kinds in items if name]


def _kind(block: Block) -> str:
    return block.kind if block.kind in _STRUCTURE_BLOCKS else "heading"


def _collapse(kinds: list[str]) -> tuple[str, ...]:
    return tuple(kind for index, kind in enumerate(kinds) if index == 0 or kinds[index - 1] != kind)


def _same_structure(check: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    items, need = _item_signatures(text), int(check.params["value"])
    if len(items) < need:
        return f"min_items_same_structure: {len(items)} عناصر (H3) والمطلوب {need} على الأقل بنفس الهيكل"
    common, _ = Counter(sig for _, sig in items).most_common(1)[0]
    odd = [name for name, sig in items if sig != common]
    if odd:
        return f"min_items_same_structure: عناصر بهيكل مختلف عن الباقي: {', '.join(odd)}"
    return None


def count_items(text: str) -> int:
    """The items of a section: its H3 headings, or its list items when it has no H3."""
    blocks = mdparse.parse_blocks(text)
    headings = sum(1 for b in blocks if b.kind == "heading" and b.level == ITEM_HEADING_LEVEL)
    if headings:
        return headings
    return sum(len(_LIST_ITEM.findall(b.text)) for b in blocks if b.kind in ("list", "ordered_list"))


def _min_items(check: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    found, need = count_items(text), int(check.params["value"])
    return None if found >= need else f"min_items: {found} عنصر والمطلوب {need} على الأقل، أضف الناقص"


def _max_items(check: CheckSpec, text: str, _d: Draft, _c: tuple) -> str | None:
    found, limit = count_items(text), int(check.params["value"])
    return None if found <= limit else f"max_items: {found} عنصر والحد الأقصى {limit}، احذف الزائد"


_HANDLERS: dict[str, Callable[[CheckSpec, str, Draft, tuple], str | None]] = {
    "max_words": _max_words,
    "min_words": _min_words,
    "min_numbered_items": _min_numbered,
    "min_subheadings": _min_subheadings,
    "min_h2": _min_h2,
    "has_table": _has_table,
    "has_list": _has_list,
    "has_ordered_list": _has_ordered_list,
    "has_cta": _has_cta,
    "intro_words": _intro_words,
    "first_paragraph_words": _first_paragraph_words,
    "min_items_same_structure": _same_structure,
    "min_items": _min_items,
    "max_items": _max_items,
}
