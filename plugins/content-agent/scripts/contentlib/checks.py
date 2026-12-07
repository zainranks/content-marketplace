"""The deterministic review checks. Each takes the parsed `Draft`, the brief and (where needed) the
format template or niche thresholds, and returns a check dict (see `checkresult.make_result`).
Messages are Arabic with technical tokens (section ids, check types) kept in English.
"""
from __future__ import annotations

import re
from collections.abc import Sequence

from contentlib import config, factcheck, mdparse, sectioncheck, textutils
from contentlib.checkresult import FAIL, NEEDS_JUDGMENT, PASS, WARN, make_result, ratio
from contentlib.config import Thresholds
from contentlib.formats import FormatSpec, SectionSpec
from contentlib.mdparse import Block, Draft
from contentlib.niche import Niche

OUTLINE_MATCH_MIN_SIMILARITY = 0.6
LIST_MIN_ITEMS = 3
KEYWORD_PLACES = 3
_LIST_ITEM = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+\S", re.M)
MATCHING = ("exact", "partial")


# ------------------------------------------------------------------ format_structure

def _locate(draft: Draft, brief: dict, section: SectionSpec, claimed: set[int]) -> tuple[int, str] | None:
    """(position, text) of a template section inside the draft, or None when it is absent."""
    if section.placement == "intro":
        return (-1, draft.intro) if draft.intro.strip() else None
    for index, found in enumerate(draft.sections):
        if found.marker == section.id:
            return index, found.body
    headings = [e["text"] for e in brief.get("outline") or [] if e.get("section") == section.id and e.get("text")]
    best = max(
        ((textutils.similarity(h, d.heading.text), i) for h in headings for i, d in enumerate(draft.sections)
         if i not in claimed and d.marker is None),
        default=(0.0, -1),
    )
    return (best[1], draft.sections[best[1]].body) if best[0] >= OUTLINE_MATCH_MIN_SIMILARITY else None


def _section_problems(section: SectionSpec, found: tuple[int, str] | None, last: int, order_after: str,
                      draft: Draft, cta: Sequence[str]) -> list[str]:
    tag = f"{section.id} ({section.label})"
    if found is None:
        return [f"{tag}: القسم غير موجود، أضفه" + (" في المقدمة" if section.placement == "intro" else
                f" كـ H2 مسبوقًا بـ <!-- section: {section.id} -->")]
    problems = []
    if found[0] != -1 and found[0] < last:
        problems.append(f"{tag}: الترتيب غير صحيح، مكان القسم بعد {order_after}")
    for spec in section.checks:
        message = sectioncheck.evaluate(spec, found[1], draft, cta)
        if message:
            problems.append(f"{tag}: {message}")
    return problems


def format_structure(draft: Draft, brief: dict, spec: FormatSpec, cta_phrases: Sequence[str] = ()) -> dict:
    claimed = {i for i, s in enumerate(draft.sections) if s.marker}
    required = [s for s in spec.sections if s.required]
    missing: list[str] = []
    passed, last, previous = 0, -1, ""
    for section in required:
        found = _locate(draft, brief, section, claimed)
        problems = _section_problems(section, found, last, previous, draft, cta_phrases)
        missing += problems
        passed += not problems
        if found is not None and found[0] != -1:
            last = max(last, found[0])
        previous = f"«{section.label}»"
    doc_passed = 0
    for check in spec.document_checks:
        message = sectioncheck.evaluate(check, draft.body, draft, cta_phrases)
        doc_passed += message is None
        missing += [f"document: {message}"] if message else []
    total = len(required) + len(spec.document_checks)
    score = ratio(passed + doc_passed, total)
    details = [f"{passed} من {len(required)} قسم إجباري سليم، و{doc_passed} من {len(spec.document_checks)} فحص عام"]
    return make_result("format_structure", PASS if not missing else FAIL, score=score, threshold=1.0,
                       details=details, missing=missing)


# ------------------------------------------------------------------ exact_sections

def _order_problem(found: list[str], wanted: list[str]) -> list[str]:
    shared = [i for i in found if i in wanted]
    expected = [i for i in wanted if i in shared]
    if shared == expected:
        return []
    return [f"الترتيب غير صحيح: الموجود {' > '.join(shared)} والمطلوب {' > '.join(expected)}"]


def exact_sections(draft: Draft, spec: FormatSpec) -> dict:
    """A strict template's sections, exactly: the draft's markers equal the template's ids, in order."""
    wanted = [s.id for s in spec.sections]
    found = [s.marker for s in draft.sections if s.marker]
    loose = [s.heading.text for s in draft.sections if not s.marker]
    missing = [f"{i}: قسم ناقص، أضفه كـ H2 مسبوقًا بـ <!-- section: {i} -->" for i in wanted if i not in found]
    missing += [f"{i}: قسم زائد ليس في القالب، احذفه" for i in dict.fromkeys(found) if i not in wanted]
    missing += [f"«{h}»: H2 بلا علامة قسم، احذفه أو اجعله عنصرًا داخل قسم" for h in loose]
    missing += [f"{i}: القسم مكرر" for i in dict.fromkeys(found) if found.count(i) > 1]
    missing += _order_problem(list(dict.fromkeys(found)), wanted)
    details = [f"{len([i for i in wanted if i in found])} من {len(wanted)} قسم في القالب موجودة"]
    return make_result("exact_sections", PASS if not missing else FAIL, score=ratio(len(wanted) - len(
        [i for i in wanted if i not in found]), len(wanted)), threshold=1.0, details=details, missing=missing)


# ------------------------------------------------------------------ featured_snippet

def _heading_groups(draft: Draft) -> list[list[Block]]:
    blocks, groups = mdparse.parse_blocks(draft.body), []
    for index, block in enumerate(blocks):
        if block.kind != "heading" or block.level < 2:
            continue
        following: list[Block] = []
        for nxt in blocks[index + 1:]:
            if nxt.kind == "heading":
                break
            following.append(nxt)
        groups.append(following)
    return groups


def _list_items(block: Block) -> int:
    return len(_LIST_ITEM.findall(block.text))


def _is_snippet_paragraph(block: Block, keyword: str) -> bool:
    if block.kind != "paragraph":
        return False
    words = mdparse.count_words(block.text)
    in_range = config.SNIPPET_PARAGRAPH_MIN_WORDS <= words <= config.SNIPPET_PARAGRAPH_MAX_WORDS
    return in_range and textutils.phrase_match(keyword, mdparse.plain_text(block.text)) in MATCHING


def _has_snippet_paragraph(draft: Draft, keyword: str) -> bool:
    intro = mdparse.parse_blocks(draft.intro)
    first_under_heading = [group[0] for group in _heading_groups(draft) if group]
    return any(_is_snippet_paragraph(b, keyword) for b in [*intro, *first_under_heading])


def _intro_without_take_away(draft: Draft) -> list[Block]:
    """The intro's blocks minus a bold label and the list right under it: a summary, not the snippet."""
    blocks = list(mdparse.parse_blocks(draft.intro))
    for i, block in enumerate(blocks[:-1]):
        if block.kind == "paragraph" and mdparse.is_bold_label(block.text) and blocks[i + 1].kind == "list":
            return blocks[:i] + blocks[i + 2:]
    return blocks


def _has_snippet_list(draft: Draft) -> bool:
    candidates = _intro_without_take_away(draft)
    for group in _heading_groups(draft):
        lead = group[:2] if group and group[0].kind == "paragraph" else group[:1]
        candidates += lead
    return any(_is_snippet_list(b) for b in candidates)


def _is_snippet_list(block: Block) -> bool:
    if block.kind in ("list", "ordered_list"):
        return _list_items(block) >= LIST_MIN_ITEMS
    return block.kind == "paragraph" and mdparse.longest_manual_run(block.text) >= LIST_MIN_ITEMS


def featured_snippet(draft: Draft, brief: dict) -> dict:
    target = brief.get("featured_snippet_target") or "none"
    keyword = str(brief.get("main_keyword") or "")
    if target == "paragraph":
        ok = _has_snippet_paragraph(draft, keyword)
        fix = (f"أضف فقرة من {config.SNIPPET_PARAGRAPH_MIN_WORDS} إلى {config.SNIPPET_PARAGRAPH_MAX_WORDS} كلمة "
               "تجاوب على السؤال وتذكر الكيوورد الأساسية، في المقدمة أو أول فقرة تحت عنوان")
    elif target == "list":
        ok = _has_snippet_list(draft)
        fix = f"أضف قائمة من {LIST_MIN_ITEMS} عناصر على الأقل في المقدمة أو تحت عنوان مباشرة"
    elif target == "table":
        ok, fix = mdparse.has_table(draft.body), "أضف جدول markdown"
    else:
        return make_result("featured_snippet", PASS, details=["الـ Featured Snippet غير مستهدف في هذا البريف"])
    return make_result("featured_snippet", PASS if ok else FAIL, score=1.0 if ok else 0.0,
                       details=[f"الشكل المستهدف: {target}"], missing=[] if ok else [f"{target}: {fix}"])


# ------------------------------------------------------------------ internal_links

def _links_off(draft: Draft) -> dict:
    found = [f"{anchor or '-'} -> page:{page_id}" for anchor, page_id in draft.internal_links]
    if not found:
        return make_result("internal_links", PASS, score=1.0, threshold=1.0,
                           details=["اللينكات الداخلية مقفولة لهذا النيتش (internal links are off for this niche)"])
    return make_result("internal_links", FAIL, score=0.0, threshold=1.0,
                       details=["internal_links: false في niche.md، فالدرافت ما يحتويش لينكات داخلية"],
                       missing=[f"احذف اللينك الداخلي: {line}" for line in found])


def internal_links(draft: Draft, brief: dict, enabled: bool = True) -> dict:
    if not enabled:
        return _links_off(draft)
    required = brief.get("internal_links") or []
    present = {page_id for _, page_id in draft.internal_links}
    missing = [item for item in required if item["target"] not in present]
    lines = [f"{item['target']} (anchor: {item.get('anchor_hint') or '-'})" for item in missing]
    return make_result("internal_links", PASS if not missing else FAIL,
                       score=ratio(len(required) - len(missing), len(required)), threshold=1.0,
                       details=[f"{len(required) - len(missing)} من {len(required)} لينك داخلي موجود"],
                       missing=lines)


# ------------------------------------------------------------------ keyword checks

def _matches(keyword: str, text: str) -> bool:
    return textutils.phrase_match(keyword, text) in MATCHING


def main_keyword_placement(draft: Draft, brief: dict) -> dict:
    keyword = str(brief.get("main_keyword") or "")
    opening = " ".join(draft.body_text.split()[: config.INTRO_WORDS])
    places = {
        "العنوان (H1)": _matches(keyword, draft.title),
        f"أول {config.INTRO_WORDS} كلمة من المحتوى": _matches(keyword, opening),
        "عنوان H2 واحد على الأقل": any(_matches(keyword, s.heading.text) for s in draft.sections),
    }
    missing = [f"الكيوورد «{keyword}» ناقصة في: {name}" for name, ok in places.items() if not ok]
    return make_result("main_keyword_placement", PASS if not missing else FAIL,
                       score=sum(places.values()) / len(places), threshold=1.0, missing=missing,
                       details=[f"موجودة في {sum(places.values())} من {KEYWORD_PLACES} أماكن"])


def count_phrase(phrase: str, text: str) -> int:
    """Non-overlapping exact occurrences of the phrase (articles and attached prepositions allowed)."""
    needle, haystack = textutils.tokens(phrase), textutils.tokens(text)
    span, count, start = len(needle), 0, 0
    while span and start <= len(haystack) - span:
        if all(textutils.token_matches(needle[i], haystack[start + i]) for i in range(span)):
            count, start = count + 1, start + span
        else:
            start += 1
    return count


def over_optimization(draft: Draft, brief: dict, thresholds: Thresholds) -> dict:
    keyword = str(brief.get("main_keyword") or "")
    total = textutils.word_count(draft.plain_text)
    occurrences = count_phrase(keyword, draft.plain_text)
    density = occurrences / total if total else 0.0  # each occurrence counts once, whatever the keyword's length
    limit = thresholds.keyword_density_max
    ok = density <= limit
    missing = [] if ok else [f"كثافة الكيوورد {density:.1%} أعلى من الحد {limit:.1%}: قلّل تكرار «{keyword}»"]
    return make_result("over_optimization", PASS if ok else FAIL, score=density, threshold=limit,
                       details=[f"{occurrences} تكرار في {total} كلمة"], missing=missing)


def length_check(draft: Draft, brief: dict, *, enforce_min: bool = True) -> dict:
    """The body's word count against the brief's target_length: below the floor fails, above the ceiling warns."""
    words = textutils.word_count(draft.plain_text)
    target = brief.get("target_length") or {}
    low, high = target.get("min_words"), target.get("max_words")
    details = [f"{words} كلمة"]
    if not target or low <= words <= high:
        return make_result("length", PASS, score=words, details=details)
    fails = words < low and enforce_min
    if fails:
        details.append(f"الحد الأدنى {low}")
    missing = [f"الطول {words} كلمة، والبريف طالب من {low} لـ {high}"]
    return make_result("length", FAIL if fails else WARN, score=words, details=details, missing=missing)


# ------------------------------------------------------------------ meta, fact check, placeholders

def meta_check(draft: Draft) -> dict:
    limits = (("meta_title", config.META_TITLE_MAX_CHARS), ("meta_description", config.META_DESCRIPTION_MAX_CHARS))
    missing = []
    for key, limit in limits:
        value = str(draft.meta.get(key) or "").strip()
        if not value:
            missing.append(f"{key}: غير موجود في الـ front matter")
        elif len(value) > limit:
            missing.append(f"{key}: {len(value)} حرف والحد {limit}")
    return make_result("meta", WARN if missing else PASS, score=ratio(len(limits) - len(missing), len(limits)),
                       missing=missing)


def fact_check(niche: Niche, draft_markdown: str) -> dict:
    issues = factcheck.run_factcheck(niche, draft_markdown)
    errors = [i for i in issues if i.get("severity") == "error"]
    warnings = [i for i in issues if i.get("severity") != "error"]
    status = FAIL if errors else WARN if warnings else PASS
    return make_result("fact_check", status, details=[_issue_line(i) for i in warnings],
                       missing=[_issue_line(i) for i in errors])


def _issue_line(issue: dict) -> str:
    quote = f" «{issue['quote']}»" if issue.get("quote") else ""
    return f"{issue.get('message', issue.get('id', ''))}{quote}"


def niche_rules_placeholder() -> dict:
    return make_result("niche_rules", NEEDS_JUDGMENT, details=["يراجعها المراجِع بقائمة قواعد niche.md"])


def information_gain_placeholder() -> dict:
    return make_result("information_gain", NEEDS_JUDGMENT, details=["يحكم المراجِع بوجوده مع اقتباس من الدرافت"])
