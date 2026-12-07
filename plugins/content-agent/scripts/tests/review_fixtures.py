"""Shared builders for the review tests: a niche, a brief and a draft that passes every check."""
from __future__ import annotations

import copy

from contentlib import mapio
from contentlib.niche import load_niche
from contentlib.store import write_json, write_text

PAGE_ID = "fadl-surah-al-mulk"
KEYWORD = "فضل سورة الملك"
NICHE_MD = """---
name: quran
domain: example.com
language_code: ar
location_code: 2818
---
# Niche

## CTA الافتراضي
تواصل معنا الآن

## قواعد صارمة
- لا تنسب حديثًا بلا مصدر
"""
_FILLER = ("نص", "عام", "يشرح", "الفكرة", "بوضوح", "للقارئ", "دون", "تعقيد", "أو", "إطالة")


def filler(count: int, offset: int = 0) -> str:
    return " ".join(_FILLER[(offset + i) % len(_FILLER)] for i in range(count))


SNIPPET = f"{KEYWORD} " + filler(43)  # 46 words
DRAFT = f"""---
page_id: {PAGE_ID}
title: "{KEYWORD}: دليل كامل"
meta_title: "{KEYWORD} وأسراره"
meta_description: "تعرف على {KEYWORD} ومتى تقرأ السورة وما الذي ورد فيها."
---
# {KEYWORD}: دليل كامل

{SNIPPET}

{filler(20, 3)} وهذا ما يشرحه [تفسير سورة الملك](page:tafsir-surah-al-mulk) بالتفصيل.

<!-- section: subtopics -->
## {KEYWORD} وأهميتها
{filler(30)}

### نزول السورة
{filler(30, 1)} وتسمى أيضا سورة تبارك.

### الحماية من عذاب القبر
{filler(30, 2)}

### قراءتها قبل النوم
{filler(30, 3)}

<!-- section: faq -->
## الأسئلة الشائعة
### ما هو فضل قراءة سورة الملك كل ليلة؟
{filler(25)}

### كم عدد آيات سورة الملك؟
{filler(25, 4)}

### هل تقرأ في الصلاة؟
{filler(25, 5)}

<!-- section: conclusion -->
## خلاصة
{filler(40)}

## معلومات إضافية
{filler(30, 6)}
"""
BRIEF = {
    "page_id": PAGE_ID, "title": f"{KEYWORD}: دليل كامل", "main_keyword": KEYWORD,
    "secondary_keywords": [], "format_id": "guide", "featured_snippet_target": "paragraph",
    "cta": "تواصل معنا الآن", "information_gain": "زاوية جديدة",
    "outline": [
        {"level": 2, "text": f"{KEYWORD} وأهميتها", "section": "subtopics"},
        {"level": 2, "text": "الأسئلة الشائعة", "section": "faq"},
        {"level": 2, "text": "خلاصة", "section": "conclusion"},
    ],
    "must_cover": {
        "subtopics": [
            {"id": "st1", "label": "نزول السورة", "terms": ["نزول السورة", "سبب النزول"]},
            {"id": "st2", "label": "الحماية من عذاب القبر", "terms": ["عذاب القبر"]},
            {"id": "st3", "label": "وقت القراءة", "terms": ["قبل النوم"]},
        ],
        "entities": [{"id": "en1", "label": "تبارك", "terms": ["سورة تبارك", "تبارك"]}],
        "questions": [
            {"id": "q1", "text": "ما هو فضل قراءة سورة الملك كل ليلة؟"},
            {"id": "q2", "text": "كم عدد آيات سورة الملك؟"},
        ],
    },
    "internal_links": [{"target": "tafsir-surah-al-mulk", "anchor_hint": "تفسير سورة الملك"}],
}


def skip_brief_standards(monkeypatch) -> None:
    """For review tests about the draft: their short brief is not a full SEO Acuity brief."""
    from contentlib import review

    monkeypatch.setattr(review, "_require_standards_brief", lambda *args: None)


def brief(**changes: object) -> dict:
    return {**copy.deepcopy(BRIEF), **changes}


def make_niche(tmp_path, niche_md: str = NICHE_MD):
    (tmp_path / "niche.md").write_text(niche_md, encoding="utf-8")
    return load_niche(tmp_path)


def page(page_id: str, status: str) -> dict:
    return {
        "id": page_id, "main_keyword": KEYWORD, "secondary_keywords": [], "search_volume": 100,
        "classification": {"intent": "informational", "content_type": "blog_post", "content_format": "guide",
                           "content_angle": None, "confidence": 0.8, "serp_features": [],
                           "classified_at": "2026-12-01"},
        "priority": 1, "links_to": [], "status": status, "url": None,
    }


def write_map(niche, status: str = "briefed") -> None:
    data = {"niche": "quran", "updated_at": "2026-12-01", "pillars": [{
        "id": "p1", "title": "P", "hub_page": PAGE_ID,
        "clusters": [{"id": "c1", "pages": [page(PAGE_ID, status)]}],
    }]}
    mapio.save_map(niche.paths.topical_map, data, known_types=niche.known_types)


def setup_page(niche, *, draft: str = DRAFT, brief_data: dict | None = None, status: str = "briefed",
               approve: bool = True) -> None:
    """Map, brief, draft and (optionally) the brief approval of the standard test page."""
    from contentlib import gates

    write_map(niche, status)
    write_json(niche.paths.brief_json(PAGE_ID), brief_data or brief())
    write_text(niche.paths.draft(PAGE_ID), draft)
    if approve:
        gates.approve(niche.paths, f"brief:{PAGE_ID}", by="tester")
