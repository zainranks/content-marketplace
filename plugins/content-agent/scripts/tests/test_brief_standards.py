"""Brief rules under the seo-acuity profile, and internal links switched off."""
import copy

import pytest
from briefkit import HUB_ID, PAGE_ID, brief_with, setup, valid_brief, write_brief

from contentlib import brief, brief_render, brief_standards, coverage, coverage_report, mapio
from contentlib import writing_standards as ws
from contentlib.store import write_text

FORMAT = """---
id: guide
label: دليل
snippet_target: paragraph
sections:
  - {id: subtopics, label: Sub-topics, required: true, placement: body}
  - {id: hard_cta, label: CTA, required: true, placement: body}
  - {id: conclusion, label: خلاصة, required: true, placement: body}
  - {id: faq, label: FAQ, required: true, placement: body}
  - {id: sources, label: مصادر, required: false, placement: body}
document_checks: []
---
Format: guide.
"""
TERMS = [f"مصطلح{n}" for n in range(12)]


def standards_brief(**changes: object) -> dict:
    doc = valid_brief()
    doc.pop("internal_links")
    doc["outline"] = [
        {"level": 2, "text": "نزول السورة", "section": "subtopics", "answers": "متى نزلت السورة؟"},
        {"level": 3, "text": "سبب التسمية", "section": "subtopics", "answers": "لماذا سميت بالملك؟"},
        {"level": 2, "text": "اقرأ الآن", "section": "hard_cta", "answers": "ماذا تفعل بعد القراءة؟"},
        {"level": 2, "text": "خلاصة", "section": "conclusion", "answers": "ما الخلاصة الكاملة؟"},
        {"level": 2, "text": "الأسئلة", "section": "faq", "answers": "ما أكثر الأسئلة شيوعا؟"},
    ]
    doc["must_cover"]["questions"] = [{"id": f"q{n}", "text": f"سؤال {n}؟"} for n in range(3)]
    doc.update({
        "article_type": "how-to", "tone": "friendly", "sources_section": False,
        "target_length": {"min_words": 2000, "max_words": 3000},
        "search_intent_statement": "Someone searching this wants the virtue of the surah",
        "information_gain_items": ["أول عنصر جديد هنا", "ثاني عنصر جديد هنا", "ثالث عنصر جديد هنا"],
        "originality_signal": "نعرض تجربة عملية مع قراء السورة كل ليلة",
        "topic_terms": TERMS, "audience_terms": TERMS[:6], "source_content": ["sources/client.md"],
        "conversion": {"offer": "دورة تحفيظ", "soft_cta_spots": ["بعد النزول", "بعد الفضل"],
                       "objections": [{"objection": "لا وقت لدي", "answered_in": "الخلاصة"},
                                      {"objection": "السعر", "answered_in": "الأسئلة"}],
                       "hard_cta_heading": "سجل في الدورة الآن", "cta_button": "[سجل]"},
    })
    doc.update(changes)
    return doc


@pytest.fixture()
def niche(tmp_path):
    found = setup(tmp_path, niche_overrides={"writing_standards": "seo-acuity", "internal_links": False})[0]
    write_text(found.paths.formats / "guide.md", FORMAT)
    return found


def problems_of(niche, doc):
    write_brief(niche, doc)
    return brief.check(niche, PAGE_ID)


def hit(messages, *words):
    return any(all(w in m for w in words) for m in messages)


def test_a_complete_standards_brief_passes(niche):
    result = problems_of(niche, standards_brief())
    assert result["problems"] == [] and result["warnings"] == []


@pytest.mark.parametrize(("changes", "word"), [
    ({"article_type": "comparison"}, "article_type"),
    ({"tone": "angry"}, "tone"),
    ({"search_intent_statement": "short"}, "search_intent_statement"),
    ({"information_gain_items": ["one two three four"] * 2}, "information_gain_items"),
    ({"information_gain_items": ["a b c", "a b c d", "a b c d"]}, "information_gain_items"),
    ({"originality_signal": "short"}, "originality_signal"),
    ({"topic_terms": TERMS[:5]}, "topic_terms"),
    ({"audience_terms": TERMS[:11]}, "audience_terms"),
    ({"sources_section": "yes"}, "sources_section"),
    ({"sources_section": True}, "sources_section"),
    ({"source_content": "x"}, "source_content"),
])
def test_each_plan_field_rule(niche, changes, word):
    assert hit(problems_of(niche, standards_brief(**changes))["problems"], word)


def test_conversion_rules(niche):
    base = standards_brief()
    for key, value, word in [("offer", "", "offer"), ("soft_cta_spots", ["a"], "soft_cta_spots"),
                             ("objections", [{"objection": "x", "answered_in": ""}] * 2, "objections"),
                             ("hard_cta_heading", "", "hard_cta_heading")]:
        doc = copy.deepcopy(base)
        doc["conversion"][key] = value
        assert hit(problems_of(niche, doc)["problems"], word), key
    assert hit(problems_of(niche, standards_brief(conversion=None))["problems"], "conversion")


def test_outline_items_need_answers_and_faq_size(niche):
    doc = standards_brief()
    doc["outline"][1].pop("answers")
    assert hit(problems_of(niche, doc)["problems"], "سبب التسمية", "answers")
    doc = standards_brief()
    doc["must_cover"]["questions"] = doc["must_cover"]["questions"][:2]
    assert hit(problems_of(niche, doc)["problems"], "FAQ")


def test_sources_section_needs_an_outline_item_both_ways(niche):
    doc = standards_brief(sources_section=True)
    assert hit(problems_of(niche, doc)["problems"], "section \"sources\"")
    doc["outline"].append({"level": 2, "text": "مصادر", "section": "sources", "answers": "من أين جاء الكلام؟"})
    assert problems_of(niche, doc)["problems"] == []
    assert hit(problems_of(niche, standards_brief(sources_section=False, outline=doc["outline"]))["problems"],
               "remove the outline item")


def test_empty_cta_button_and_source_content_are_warnings(niche):
    doc = standards_brief(source_content=[])
    doc["conversion"]["cta_button"] = ""
    result = problems_of(niche, doc)
    assert result["problems"] == []
    assert hit(result["warnings"], "cta_button") and hit(result["warnings"], "source_content")


def test_default_profile_ignores_the_new_fields(tmp_path):
    plain = setup(tmp_path)[0]
    assert problems_of(plain, valid_brief())["problems"] == []


def test_internal_links_off_flags_links_and_ignores_the_map_plan(niche):
    assert hit(problems_of(niche, standards_brief(internal_links=[{"target": HUB_ID}]))["problems"],
               "internal_links: false")
    assert not hit(problems_of(niche, standards_brief())["problems"], "map plans")


def test_internal_links_off_under_default_profile(tmp_path):
    plain = setup(tmp_path, niche_overrides={"internal_links": False})[0]
    assert hit(problems_of(plain, valid_brief())["problems"], "internal_links: false")
    assert not hit(problems_of(plain, brief_with(internal_links=[]))["problems"], "map plans")


def test_render_names_the_rules_and_shows_the_plan(niche):
    write_brief(niche, standards_brief())
    brief.render_to_file(niche, PAGE_ID)
    text = niche.paths.brief_md(PAGE_ID).read_text(encoding="utf-8")
    assert f"plugin: {ws.RULES_FILES['seo-acuity']}" in text
    assert "Internal links: off" in text
    for needle in ("This section answers: متى نزلت السورة؟", "دورة تحفيظ", "سجل في الدورة الآن", "[سجل]",
                   "مصطلح3", "Someone searching this wants", "لا وقت لدي", "sources/client.md"):
        assert needle in text, needle
    assert "{{" not in text and brief_render.is_current(niche, PAGE_ID)


def test_render_under_seo_acuity_says_the_cta_button_wins_over_the_legacy_cta(niche, tmp_path):
    write_brief(niche, standards_brief())
    brief.render_to_file(niche, PAGE_ID)
    cta_line = next(line for line in niche.paths.brief_md(PAGE_ID).read_text(encoding="utf-8").splitlines()
                    if line.startswith("- CTA:"))
    assert "زر الـ CTA" in cta_line
    plain = setup(tmp_path / "plain")[0]
    write_brief(plain, valid_brief())
    brief.render_to_file(plain, PAGE_ID)
    assert "زر الـ CTA" not in plain.paths.brief_md(PAGE_ID).read_text(encoding="utf-8")


def test_render_default_names_general_rules(tmp_path):
    plain = setup(tmp_path)[0]
    write_brief(plain, valid_brief())
    brief.render_to_file(plain, PAGE_ID)
    text = plain.paths.brief_md(PAGE_ID).read_text(encoding="utf-8")
    assert f"plugin: {ws.RULES_FILES['default']}" in text
    assert "Internal links: off" not in text and "SEO Acuity" not in text


def test_the_coverage_report_header_shows_no_link_counts_when_links_are_off(tmp_path):
    off = setup(tmp_path / "off", niche_overrides={"internal_links": False})[0]
    audit = coverage.build_audit(off, mapio.load_map(off.paths.topical_map), "2026-12-06")
    header = coverage_report.render_report(audit).split("\n## ", 1)[0]
    assert "مكسورة" not in header and "مستنية" not in header and "مقفولة" in header


def test_coverage_audit_skips_orphans_when_links_are_off(tmp_path):
    off = setup(tmp_path / "off", niche_overrides={"internal_links": False})[0]
    on = setup(tmp_path / "on")[0]
    data_on = mapio.load_map(on.paths.topical_map)
    for _, _, page in mapio.iter_pages(data_on):
        page["links_to"] = []
    links_on = coverage.link_audit(on, data_on)
    assert links_on["orphans"] and links_on["enabled"] is True
    links_off = coverage.link_audit(off, mapio.load_map(off.paths.topical_map))
    assert links_off["orphans"] == [] and links_off["missing"] == [] and links_off["enabled"] is False


# ------------------------------------------------------------------ the team's writing guide (2026-12-09)

def guide(doc: dict, format_id: str = "guide", other_pages: int = 2, links_on: bool = True) -> list[str]:
    return brief_standards.guide_problems(doc, format_id, other_pages=other_pages, links_on=links_on)


def test_a_target_below_the_article_types_floor_is_a_problem(niche):
    found = problems_of(niche, standards_brief(target_length={"min_words": 1200, "max_words": 1800}))
    assert hit(found["problems"], "target_length", "2000")


def test_a_longer_competitor_target_is_fine():
    assert guide(standards_brief(target_length={"min_words": 3500, "max_words": 4200}), other_pages=0) == []


def test_a_service_page_may_not_run_past_its_ceiling():
    doc = standards_brief(article_type="commercial-service", target_length={"min_words": 900, "max_words": 1500})
    assert hit(guide(doc, "service_page"), "1200")


def test_an_article_without_internal_links_is_a_problem_when_the_map_has_other_pages():
    doc = standards_brief()
    assert hit(guide(doc), "internal_links")
    assert guide(standards_brief(internal_links=[{"target": HUB_ID, "anchor_hint": "x"}])) == []


def test_no_link_is_required_when_the_map_has_no_other_page_or_links_are_off():
    assert guide(standards_brief(), other_pages=0) == []
    assert guide(standards_brief(), links_on=False) == []


def test_brief_check_asks_for_internal_links_under_the_seo_acuity_default(tmp_path):
    found = setup(tmp_path, niche_overrides={"writing_standards": "seo-acuity"})[0]
    write_text(found.paths.formats / "guide.md", FORMAT)
    assert hit(problems_of(found, standards_brief())["problems"], "internal_links")


def test_the_rules_review_run_rechecks_leave_out_the_guide_so_old_briefs_are_not_blocked():
    old = standards_brief(target_length={"min_words": 1200, "max_words": 1800})
    assert not hit(brief_standards.problems(old, "guide", None), "target_length")
    assert not hit(brief_standards.problems(old, "guide", None), "internal_links")
