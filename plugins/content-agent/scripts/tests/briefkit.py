"""Fixtures for the brief tests: a niche with a topical map, a fake SERP with readable pages, and a
brief that passes `brief check`."""
from __future__ import annotations

import copy
from datetime import date, timedelta
from pathlib import Path

from mapkit import cluster, map_of, page, pillar
from support import FADL, TAFSIR, FakeDfs, make_niche, plan_serps, use_fake_dfs

from contentlib import mapio
from contentlib.fetcher import Fetcher
from contentlib.niche import Niche
from contentlib.store import write_json

PAGE_ID = "fadl-surah-al-mulk"
TAFSIR_ID = "tafsir-surah-al-mulk"
HUB_ID = "surah-al-mulk-hub"
SECONDARY = "فضل قراءة سورة الملك قبل النوم"
BODY = "## قواعد صارمة\n- لا تنسب حديثا بلا مصدر\n\n## CTA الافتراضي\nتواصل معنا الآن\n"


def days_ago(count: int) -> str:
    return (date.today() - timedelta(days=count)).isoformat()


def parsed(headings: list[tuple[int, str]], text: str) -> dict:
    """A DataForSEO content-parsing item: one topic per heading, `text` under the first."""
    topics = [{"h_title": title, "level": f"h{level}",
               "primary_content": [{"text": text if index == 0 else ""}]}
              for index, (level, title) in enumerate(headings)]
    return {"page_content": {"main_topic": topics}}


def page_items() -> dict[str, dict]:
    """The first five blog results of the FADL SERP, readable, sharing headings and terms."""
    body = "عذاب القبر والشفاعة للمؤمن " * 40
    shared = [(2, "نزول السورة"), (2, "فضل قراءتها"), (3, "ما هو فضلها كل ليلة؟")]
    return {f"https://site{n}.com/blog/post": parsed([*shared, (2, f"قسم خاص {n}"), (2, "اترك تعليقا")], body)
            for n in range(1, 6)}


def write_map(niche: Niche, *, classified_at: str | None = None, status: str = "planned",
              fadl_links: tuple[str, ...] = (HUB_ID, TAFSIR_ID), content_type: str = "blog_post",
              content_format: str | None = "guide") -> dict:
    fadl = page(PAGE_ID, FADL, volume=5400, role="core", links=fadl_links, status=status,
                content_type=content_type, content_format=content_format,
                url="https://example.com/fadl" if status in ("needs_rewrite", "published") else None)
    fadl["secondary_keywords"] = [SECONDARY]
    fadl["classification"]["classified_at"] = classified_at or days_ago(1)
    tafsir = page(TAFSIR_ID, TAFSIR, role="supporting", links=(HUB_ID, PAGE_ID))
    hub = page(HUB_ID, "سورة الملك", role="hub", links=(PAGE_ID, TAFSIR_ID), content_type="hub",
               content_format=None)
    data = map_of(pillar("surah-al-mulk", HUB_ID, [cluster("mulk-virtues", [fadl, tafsir, hub])]))
    return mapio.save_map(niche.paths.topical_map, data, known_types=niche.known_types)


def setup(root: Path, monkeypatch: object | None = None, niche_overrides: dict | None = None,
          **map_options: object) -> tuple[Niche, FakeDfs, Fetcher]:
    niche = make_niche(root, BODY, **(niche_overrides or {}))
    write_map(niche, **map_options)
    fake = FakeDfs(serps=plan_serps(), pages=page_items())
    if monkeypatch is not None:
        use_fake_dfs(monkeypatch, fake)
    return niche, fake, Fetcher(niche, client_factory=lambda: fake)


def valid_brief() -> dict:
    return {
        "page_id": PAGE_ID, "title": "فضل سورة الملك: دليل كامل", "meta_title": "فضل سورة الملك وأسرارها",
        "meta_description": "تعرف على فضل سورة الملك ومتى تقرأ وما الذي ورد فيها من الأحاديث.",
        "main_keyword": FADL, "secondary_keywords": [SECONDARY],
        "classification": {"intent": "informational", "content_type": "blog_post", "content_format": "guide",
                           "content_angle": None, "confidence": 0.72},
        "format_id": "guide", "featured_snippet_target": "paragraph",
        "target_length": {"min_words": 1200, "max_words": 1800},
        "audience": "قراء عرب يبحثون عن فضل السورة قبل النوم",
        "information_gain": "نربط كل فضل بنص الحديث الصحيح مع درجته ونفرق بين الصحيح والضعيف",
        "cta": "تواصل معنا الآن",
        "outline": [
            {"level": 2, "text": "نزول السورة", "section": "subtopics"},
            {"level": 3, "text": "سبب التسمية", "section": "subtopics"},
            {"level": 2, "text": "فضل السورة", "section": "subtopics"},
            {"level": 2, "text": "الأسئلة الشائعة", "section": "faq"},
            {"level": 2, "text": "خلاصة", "section": "conclusion"},
        ],
        "must_cover": {
            "subtopics": [{"id": "st1", "label": "نزول السورة", "terms": ["نزول السورة"]}],
            "entities": [{"id": "en1", "label": "عذاب القبر", "terms": ["عذاب القبر"]}],
            "questions": [{"id": "q1", "text": "ما فضل قراءة سورة الملك كل ليلة؟"}],
        },
        "internal_links": [{"target": HUB_ID, "anchor_hint": "سورة الملك"},
                           {"target": TAFSIR_ID, "anchor_hint": "تفسير سورة الملك"}],
        "sources": ["صحيح الترغيب"], "forbidden": ["لا تذكر حديثا ضعيفا"],
        "serp_references": [], "answers": [{"question": "الزاوية؟", "answer": "الفضل بالدليل"}],
        "created_at": "2026-12-03",
    }


def brief_with(**changes: object) -> dict:
    """A valid brief with top-level fields replaced (a value of `...` removes the field)."""
    brief = copy.deepcopy(valid_brief())
    for key, value in changes.items():
        if value is ...:
            brief.pop(key, None)
        else:
            brief[key] = value
    return brief


def write_brief(niche: Niche, brief: dict | None = None) -> dict:
    found = brief if brief is not None else valid_brief()
    write_json(niche.paths.brief_json(PAGE_ID), found)
    return found
