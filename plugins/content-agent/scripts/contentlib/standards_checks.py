"""The deterministic checks of the SEO Acuity writing standards (`review run` under `seo-acuity`).

`standards_structure` checks the blueprint (headings, Take Away, closing sections, FAQ), `standards_style`
checks the countable writing rules (banned phrases, paragraph and bullet length, numbering, markers,
topic terms) and `standards_judgment` is the placeholder the content-reviewer fills. Messages are Arabic
with technical tokens (section ids, markers) kept in English, and each says what to change.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from contentlib import mdparse, standards_guide, textutils
from contentlib import writing_standards as ws
from contentlib.checkresult import FAIL, NEEDS_JUDGMENT, PASS, WARN, make_result, ratio
from contentlib.mdparse import Block, Draft, Section
from contentlib.niche import Niche

MATCHING = ("exact", "partial")
QUOTE_WORDS = 6
_BULLET_ITEM = re.compile(r"^[ \t]*[-*+][ \t]+")
_ORDERED_ITEM = re.compile(r"^[ \t]*\d+[.)][ \t]+")
_BRACKET = re.compile(r"\[([^\]\n]+)\](?!\()")
_BULLET_LINE = re.compile(r"^[ \t]*[-*+][ \t]+\S", re.M)
_ANSWERED_HEADING = re.compile(r"[?؟][ \t]*\S")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_LOWER_MARKERS = tuple(marker.lower() for marker in ws.FIXED_MARKERS)

Rule = Callable[[Draft, dict], list[str]]


# ------------------------------------------------------------------ shared helpers

def _blocks(draft: Draft) -> tuple[Block, ...]:
    return mdparse.parse_blocks(draft.body)


def _keyword(brief: dict) -> str:
    return str(brief.get("main_keyword") or "")


def _mentions(keyword: str, text: str) -> bool:
    return textutils.phrase_match(keyword, text) in MATCHING


def _article_type(brief: dict) -> str | None:
    return brief.get("article_type") or ws.article_type_for(str(brief.get("format_id") or ""))


def _section(draft: Draft, marker: str) -> Section | None:
    return next((s for s in draft.sections if s.marker == marker), None)


def _quote(text: str) -> str:
    return " ".join(text.split()[:QUOTE_WORDS])


def _finish(check_id: str, fatal: list[list[str]], soft: list[list[str]]) -> dict:
    rules = [*fatal, *soft]
    clean = sum(1 for messages in rules if not messages)
    missing = [message for messages in rules for message in messages]
    status = FAIL if any(fatal) else WARN if any(soft) else PASS
    return make_result(check_id, status, score=ratio(clean, len(rules)), threshold=1.0, missing=missing,
                       details=[f"{clean} من {len(rules)} قاعدة سليمة"])


# ------------------------------------------------------------------ structure: headings

def _one_h1(draft: Draft, _brief: dict) -> list[str]:
    count = sum(1 for h in draft.headings if h.level == 1)
    return [] if count == 1 else [f"لازم H1 واحد فقط (العنوان) والموجود {count}، خلّي باقي العناوين H2 أو H3"]


def _no_skipped_levels(draft: Draft, _brief: dict) -> list[str]:
    problems = []
    for previous, current in zip(draft.headings, draft.headings[1:], strict=False):
        if current.level > previous.level + 1:
            problems.append(f"قفزة في مستوى العناوين: «{current.text}» H{current.level} بعد H{previous.level}، "
                            f"أضف H{previous.level + 1} أو غيّر المستوى")
    return problems


def _bridge_paragraphs(draft: Draft, _brief: dict) -> list[str]:
    """Every H2 with H3s needs a bridge paragraph; the FAQ is exempt (its H3s are the questions)."""
    blocks, problems = _blocks(draft), []
    faq = _section(draft, ws.FAQ_SECTION)
    for index, block in enumerate(blocks):
        if block.kind != "heading" or block.level != 2 or (faq and block.text == faq.heading.text):
            continue
        following = next((b for b in blocks[index + 1:] if b.kind == "heading"), None)
        nxt = blocks[index + 1] if index + 1 < len(blocks) else None
        if following and following.level == 3 and (nxt is None or nxt.kind != "paragraph"):
            problems.append(f"«{block.text}»: أضف الفقرة الرابطة (bridge) بين H2 وأول H3")
    return problems


def _headings_do_not_answer(draft: Draft, _brief: dict) -> list[str]:
    return [f"«{h.text}»: العنوان فيه الإجابة على نفس السطر، خلّي العنوان سؤالًا فقط والإجابة تحته"
            for h in draft.headings if _ANSWERED_HEADING.search(h.text)]


# ------------------------------------------------------------------ structure: intro and Take Away

def _take_away(draft: Draft, _brief: dict) -> list[str]:
    blocks = mdparse.parse_blocks(draft.intro)
    label = next((i for i, b in enumerate(blocks) if b.kind == "paragraph" and mdparse.is_bold_label(b.text)), None)
    if label is None:
        return ["Take Away: أضف في المقدمة عنوان Take Away بخط عريض فقط (مثل **ما ستتعلمه في هذا المقال**) "
                f"وتحته من {ws.TAKEAWAY_MIN_BULLETS} إلى {ws.TAKEAWAY_MAX_BULLETS} نقاط"]
    problems = []
    bullets = blocks[label + 1] if label + 1 < len(blocks) else None
    items = len(_BULLET_LINE.findall(bullets.text)) if bullets and bullets.kind == "list" else 0
    if not ws.TAKEAWAY_MIN_BULLETS <= items <= ws.TAKEAWAY_MAX_BULLETS:
        problems.append(f"Take Away: فيه {items} نقطة والمطلوب من {ws.TAKEAWAY_MIN_BULLETS} إلى "
                        f"{ws.TAKEAWAY_MAX_BULLETS} نقاط تأتي مباشرة بعد العنوان العريض")
    paragraphs = sum(1 for i, b in enumerate(blocks) if b.kind == "paragraph" and i != label)
    if paragraphs > ws.INTRO_MAX_PARAGRAPHS:
        problems.append(f"المقدمة فيها {paragraphs} فقرات والحد {ws.INTRO_MAX_PARAGRAPHS} (غير Take Away)، قصّرها")
    return problems


def _keyword_in_first_h2(draft: Draft, brief: dict) -> list[str]:
    if not draft.sections or _mentions(_keyword(brief), draft.sections[0].heading.text):
        return []
    return [f"أول H2 «{draft.sections[0].heading.text}» لازم يحتوي الكيوورد «{_keyword(brief)}»"]


# ------------------------------------------------------------------ structure: closing sections

def _closing_order(draft: Draft, brief: dict) -> list[str]:
    closing = [s for s in draft.sections if s.marker in ws.CLOSING_SECTIONS]
    ranks = [ws.CLOSING_SECTIONS.index(str(s.marker)) for s in closing]
    problems = []
    if ranks != sorted(ranks):
        problems.append("الترتيب الختامي غلط: لازم " + " ثم ".join(ws.CLOSING_SECTIONS)
                        + "؛ الترتيب الحالي: " + "، ".join(str(s.marker) for s in closing))
    if closing:
        first = draft.sections.index(closing[0])
        problems += [_after_closing(s, brief) for s in draft.sections[first:] if s.marker not in ws.CLOSING_SECTIONS]
    return problems


def _outline_section(heading: str, brief: dict) -> str | None:
    """The closing section id the brief's outline gives this heading, if any."""
    wanted = textutils.normalize_text(heading)
    for item in brief.get("outline") or []:
        if isinstance(item, dict) and textutils.normalize_text(str(item.get("text") or "")) == wanted:
            return item.get("section") if item.get("section") in ws.CLOSING_SECTIONS else None
    return None


def _after_closing(section: Section, brief: dict) -> str:
    heading = section.heading.text
    if section.marker is None:
        known = _outline_section(heading, brief)
        if known:
            return f"«{heading}»: حط فوقه <!-- section: {known} --> (القسم ده في البريف {known})"
        return (f"«{heading}»: لو ده قسم ختامي حط فوقه <!-- section: <id> --> "
                f"({'، '.join(ws.CLOSING_SECTIONS)})، ولو لأ انقله قبل الـ hard_cta")
    return f"«{heading}»: قسم زائد بعد الـ hard_cta، الأقسام الختامية فقط مسموحة هناك"


def _sources_rules(draft: Draft, brief: dict) -> list[str]:
    source = _section(draft, ws.SOURCES_SECTION)
    if source is None:
        return []
    wanted = brief.get("sources_section") is True and _article_type(brief) != ws.COMMERCIAL
    if not wanted:
        return [f"«{source.heading.text}»: قسم المصادر غير مطلوب لهذه المقالة (sources_section false "
                "أو صفحة خدمة)، احذفه"]
    return [] if draft.sections[-1] is source else ["المصادر لازم تكون آخر قسم في المقال"]


def _hard_cta(draft: Draft, brief: dict) -> list[str]:
    section = _section(draft, ws.HARD_CTA_SECTION)
    if section is None:
        return []
    conversion = brief.get("conversion") if isinstance(brief.get("conversion"), dict) else {}
    button = str(conversion.get("cta_button") or "").strip() or ws.CTA_PLACEHOLDER
    problems = [] if button in section.body else [f"hard_cta: أضف زر الـ CTA بنصه الحرفي «{button}»"]
    if ws.MARKETING_IMAGE not in section.body:
        problems.append(f"hard_cta: أضف {ws.MARKETING_IMAGE} بعد الزر")
    return problems


def _faq_answer_words(section: Section) -> list[tuple[str, int]]:
    """(question, words of its answer) for every H3 of the FAQ section."""
    pairs: list[tuple[str, int]] = []
    for block in mdparse.parse_blocks(section.body):
        if block.kind == "heading" and block.level == 3:
            pairs.append((block.text, 0))
        elif block.kind != "heading" and pairs:
            pairs[-1] = (pairs[-1][0], pairs[-1][1] + mdparse.count_words(block.text))
    return pairs


def _faq(draft: Draft, _brief: dict) -> list[str]:
    section = _section(draft, ws.FAQ_SECTION)
    if section is None:
        return []
    answers = _faq_answer_words(section)
    problems = []
    if not ws.FAQ_MIN_QUESTIONS <= len(answers) <= ws.FAQ_MAX_QUESTIONS:
        problems.append(f"FAQ: فيه {len(answers)} أسئلة والمطلوب من {ws.FAQ_MIN_QUESTIONS} إلى "
                        f"{ws.FAQ_MAX_QUESTIONS} (كل سؤال H3)")
    problems += [f"FAQ: إجابة «{question}» {words} كلمة والحد {ws.FAQ_ANSWER_MAX_WORDS}، اختصرها"
                 for question, words in answers if words > ws.FAQ_ANSWER_MAX_WORDS]
    return problems


def _conclusion(draft: Draft, brief: dict) -> list[str]:
    section = _section(draft, ws.CONCLUSION_SECTION)
    if section is None or _mentions(_keyword(brief), mdparse.plain_text(section.body)):
        return []
    return [f"الخلاصة (conclusion): كرّر الكيوورد «{_keyword(brief)}» فيها"]


def _comparison_table(draft: Draft, brief: dict) -> list[str]:
    if _article_type(brief) != ws.COMPARISON or mdparse.has_table(draft.body):
        return []
    return ["مقالة المقارنة: أضف جدول markdown يقارن بين الخيارات"]


STRUCTURE_RULES: tuple[Rule, ...] = (
    _one_h1, _no_skipped_levels, _bridge_paragraphs, _headings_do_not_answer, _take_away, _keyword_in_first_h2,
    standards_guide.main_keyword_in_first_paragraph, standards_guide.secondary_keywords_in_h2,
    _closing_order, _sources_rules, _hard_cta, _faq, _conclusion, _comparison_table,
)


# A strict-template page copies the client's own headings (`exact_sections`): its H2s cannot be chosen per keyword.
KEYWORD_UNDER_H2_RULES: tuple[Rule, ...] = (
    standards_guide.main_keyword_in_first_paragraph, standards_guide.secondary_keywords_in_h2,
)


def standards_structure(draft: Draft, brief: dict, strict: bool = False) -> dict:
    rules = [rule for rule in STRUCTURE_RULES if not (strict and rule in KEYWORD_UNDER_H2_RULES)]
    return _finish("standards_structure", [rule(draft, brief) for rule in rules], [])


# ------------------------------------------------------------------ style

AR_PREFIXES = "وفبلك"  # one-letter Arabic prefixes written joined to the next word


def _phrase_pattern(phrase: str, arabic: bool) -> re.Pattern[str]:
    prefix = f"[{AR_PREFIXES}]?" if arabic else ""
    return re.compile(rf"(?<!\S){prefix}{re.escape(textutils.normalize_text(phrase))}(?!\S)")


def _banned_phrases(draft: Draft) -> list[str]:
    text = textutils.normalize_text(draft.plain_text)
    phrases = [(p, False) for p in ws.BANNED_EN] + [(p, True) for p in ws.BANNED_AR]
    return [f"عبارة ممنوعة «{phrase}»: اكتب الفكرة بكلام مباشر بدلها"
            for phrase, arabic in phrases if _phrase_pattern(phrase, arabic).search(text)]


def _long_paragraphs(draft: Draft) -> list[str]:
    problems = []
    steps = {line for line, _ in mdparse.manual_steps(draft.body)}
    for block in _blocks(draft):
        if block.kind != "paragraph":
            continue
        prose = "\n".join(ln for i, ln in enumerate(block.text.splitlines()) if block.line + i not in steps)
        words = mdparse.count_words(prose)
        if words > ws.PARAGRAPH_MAX_WORDS:
            problems.append(f"فقرة من {words} كلمة والحد {ws.PARAGRAPH_MAX_WORDS}: «{_quote(prose)}…» قسّمها")
    return problems


def _markdown_numbering(draft: Draft, niche: Niche) -> list[str]:
    if not niche.language_code.lower().startswith("ar"):
        return []
    return [f"قائمة مرقمة بـ markdown قرب «{_quote(mdparse.plain_text(b.text))}…»: "
            "استخدم الترقيم اليدوي 1- 2- 3- كسطور نصية" for b in _blocks(draft) if b.kind == "ordered_list"]


def _bullet_items(text: str, item: re.Pattern[str] = _BULLET_ITEM) -> list[str]:
    items: list[str] = []
    for line in text.splitlines():
        if item.match(line):
            items.append(item.sub("", line))
        elif items:
            items[-1] += f" {line.strip()}"
    return items


def _long_steps(draft: Draft) -> list[str]:
    """Numbered steps may run longer than a bullet (rules §5), but never past a paragraph."""
    steps = [text for _, text in mdparse.manual_steps(draft.body)]
    steps += [i for b in _blocks(draft) if b.kind == "ordered_list" for i in _bullet_items(b.text, _ORDERED_ITEM)]
    return [f"خطوة من {words} كلمة والحد {ws.PARAGRAPH_MAX_WORDS}: «{_quote(step)}…» قسّمها لخطوتين"
            for step in steps if (words := mdparse.count_words(step)) > ws.PARAGRAPH_MAX_WORDS]


def _long_bullets(draft: Draft) -> list[str]:
    problems = []
    for block in _blocks(draft):
        for item in _bullet_items(block.text) if block.kind == "list" else []:
            words = mdparse.count_words(item)
            if words > ws.BULLET_MAX_WORDS:
                problems.append(f"نقطة من {words} كلمة والحد {ws.BULLET_MAX_WORDS}: «{_quote(item)}…» اختصرها")
    return problems


def _cta_code(brief: dict) -> str:
    """The inner text of the brief's bracketed CTA button code (`[cta-courses]`), lowercased; '' if none."""
    conversion = brief.get("conversion") if isinstance(brief.get("conversion"), dict) else {}
    match = _BRACKET.fullmatch(str(conversion.get("cta_button") or "").strip())
    return match.group(1).strip().lower() if match else ""


def _allowed_marker(marker: str, cta_code: str) -> bool:
    value = marker.strip().lower()
    return value.startswith(ws.MARKER_PREFIXES) or value in _LOWER_MARKERS or (bool(cta_code) and value == cta_code)


def _unknown_markers(draft: Draft, brief: dict) -> list[str]:
    cta_code = _cta_code(brief)
    texts = [_COMMENT.sub("", b.text) for b in _blocks(draft) if b.kind != "code"]
    found = [m for text in texts for m in _BRACKET.findall(text)]
    allowed = "image: وinfographic: وcustomer review screenshot وCTA button placeholder وproduct/service"
    if cta_code:
        allowed += f" وزر الـ CTA في البريف [{cta_code}]"
    return [f"علامة غير مسموحة [{m}]: المسموح {allowed}" for m in found if not _allowed_marker(m, cta_code)]


def _terms_use(draft: Draft, brief: dict) -> list[str]:
    problems = []
    for field in ("topic_terms", "audience_terms"):
        value = brief.get(field) or []
        terms = [str(t) for t in ([value] if isinstance(value, str) else value) if str(t).strip()]
        unused = [t for t in terms if textutils.phrase_match(t, draft.plain_text) != "exact"]
        if terms and (len(terms) - len(unused)) / len(terms) < ws.TERMS_MIN_SHARE:
            problems.append(f"{field}: المستخدم أقل من {ws.TERMS_MIN_SHARE:.0%}، ناقص: " + "، ".join(unused))
    return problems


def standards_style(niche: Niche, draft: Draft, brief: dict) -> dict:
    fatal = [_banned_phrases(draft), _long_paragraphs(draft), _markdown_numbering(draft, niche),
             standards_guide.competitor_sources(niche, draft, brief)]
    soft = [_long_bullets(draft), _long_steps(draft), _unknown_markers(draft, brief), _terms_use(draft, brief)]
    return _finish("standards_style", fatal, soft)


# ------------------------------------------------------------------ judgment and entry point

def standards_judgment_placeholder() -> dict:
    return make_result("standards_judgment", NEEDS_JUDGMENT,
                       details=[f"يحكم المراجِع على معايير الكتابة الـ {len(ws.CRITERIA)} مع اقتباس من الدرافت"])


def run(niche: Niche, draft: Draft, brief: dict, strict: bool = False) -> list[dict]:
    return [standards_structure(draft, brief, strict), standards_style(niche, draft, brief),
            standards_judgment_placeholder()]
