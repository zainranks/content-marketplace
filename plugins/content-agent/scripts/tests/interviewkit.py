"""Fixtures for the interview tests: the person's answers for a page, matching the valid brief."""
from __future__ import annotations

from briefkit import PAGE_ID, valid_brief, write_brief
from test_brief_standards import FORMAT, standards_brief

from contentlib import mapio
from contentlib.niche import Niche
from contentlib.store import write_json, write_text

ANGLE = "الفضل بالدليل"
INFORMATIONAL_ANSWERS = {
    "angle": ANGLE, "information_gain": valid_brief()["information_gain"], "cta": "تواصل معنا الآن",
    "sources": "صحيح الترغيب", "forbidden": "لا تذكر حديثا ضعيفا",
}
MONEY_ANSWERS = {
    "template": "service-page", "offer": "دورة تحفيظ", "pricing_proof": "500 جنيه و200 طالب",
    "objections": "لا وقت لدي\nالسعر", "source_content": "sources/client.md", "cta_code": "[سجل]",
}


def write_data(niche: Niche, page_id: str = PAGE_ID) -> None:
    write_json(niche.paths.brief_data(page_id), {"page_id": page_id, "classification_check": {"needs_human": False}})


def write_answers(niche: Niche, answers: dict, page_id: str = PAGE_ID) -> None:
    write_json(niche.paths.answers(page_id), {"page_id": page_id, "answers": answers, "asked_at": "2026-12-07",
                                              "answered_by_message": "رد الشخص"})


def informational(niche: Niche, answers: dict | None = None, **brief_changes: object) -> None:
    """data.json, a brief with an angle, and the person's answers (one field changed per test)."""
    write_data(niche)
    write_brief(niche, {**valid_brief(), "angle": ANGLE, **brief_changes})
    write_answers(niche, answers or INFORMATIONAL_ANSWERS)


def money(niche: Niche, answers: dict | None = None, **brief_changes: object) -> None:
    """A seo-acuity niche's money page with its brief (needs make_niche overrides, see test_interview)."""
    write_text(niche.paths.formats / "guide.md", FORMAT)
    data = mapio.load_map(niche.paths.topical_map)
    mapio.save_map(niche.paths.topical_map, mapio.update_page(data, PAGE_ID, {"page_role": "money"}),
                   known_types=niche.known_types)
    write_data(niche)
    write_brief(niche, {**standards_brief(), **brief_changes})
    write_answers(niche, {**MONEY_ANSWERS, "tone": "friendly", **(answers or {})})

