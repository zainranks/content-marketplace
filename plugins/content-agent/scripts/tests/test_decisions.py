import pytest

from contentlib import decisions, gates
from contentlib.errors import GateNotApproved, UserFixableError
from contentlib.niche import load_niche
from contentlib.store import write_csv, write_json

NICHE_MD = """---
name: quran
domain: example.com
language_code: ar
location_code: 2818
supported_types: [blog_post, hub, text_page]
custom_types:
  - id: text_page
    label: صفحة نص
    intent: informational
    title_patterns: ["مكتوبة"]
---
# Niche
"""


def row(keyword, decision, **cells):
    base = {
        "keyword": keyword, "input_type": "main", "search_volume": "1000", "keyword_difficulty": "10",
        "intent": "informational", "content_type": "blog_post", "content_format": "guide",
        "content_angle": "", "confidence": "0.8", "status": "clear", "group": keyword,
        "shared_urls_with_head": "10", "flags": "", "suggested_decision": decision, "decision": decision,
        "final_type": "", "final_format": "", "final_angle": "", "reviewer_notes": "",
    }
    return {**base, **cells}


def make_niche(tmp_path, rows, records=None):
    (tmp_path / "niche.md").write_text(NICHE_MD, encoding="utf-8")
    niche = load_niche(tmp_path)
    write_csv(niche.paths.decisions / "validation.csv", rows, decisions.VALIDATION_COLUMNS)
    if records is not None:
        write_json(niche.paths.runs / "validation" / "records.json", {"records": records})
    return niche


def test_parse_decision_reads_every_plan_token():
    assert decisions.parse_decision(" Keep ").kind == "keep"
    assert decisions.parse_decision("separate page").kind == "separate"
    assert decisions.parse_decision("different page type").kind == "different_type"
    assert decisions.parse_decision("not a fit").kind == "not_fit"
    assert decisions.parse_decision("new").kind == "new"
    assert decisions.parse_decision("") is None
    dropped = decisions.parse_decision("drop (no volume)")
    assert (dropped.kind, dropped.reason) == ("drop", "no volume")
    assert decisions.parse_decision("drop").kind == "drop"


@pytest.mark.parametrize("text", ["merge → فضل سورة الملك", "merge -> فضل سورة الملك", "merge: فضل سورة الملك"])
def test_parse_decision_accepts_easy_to_type_merge_forms(text):
    parsed = decisions.parse_decision(text)
    assert (parsed.kind, parsed.target) == ("merge", "فضل سورة الملك")


def test_parse_decision_rejects_unknown_unresolved_and_empty_merge():
    with pytest.raises(UserFixableError, match="maybe"):
        decisions.parse_decision("maybe")
    with pytest.raises(UserFixableError, match="mixed"):
        decisions.parse_decision("mixed → ✋")
    with pytest.raises(UserFixableError, match="merge"):
        decisions.parse_decision("merge →")


def test_format_decision_round_trips():
    for text in ("keep", "merge → فضل سورة الملك", "separate page", "different page type", "not a fit",
                 "drop (wrong intent)", "new"):
        assert decisions.format_decision(decisions.parse_decision(text)) == text


def test_check_rows_reports_empty_decisions_and_bad_merge_targets(tmp_path):
    niche = make_niche(tmp_path, [])
    rows = [
        row("فضل سورة الملك", "keep"),
        row("سورة الملك مكتوبة", ""),
        row("فضل قراءة سورة الملك", "merge → كلمة مش موجودة"),
        row("تفسير سورة الملك", "merge → سورة الملك mp3"),
        row("سورة الملك mp3", "drop (wrong intent)"),
    ]
    problems = decisions.check_rows(rows, niche.known_types)
    assert len(problems) == 3
    assert any("سورة الملك مكتوبة" in p and "empty" in p for p in problems)
    assert any("كلمة مش موجودة" in p for p in problems)
    assert any("سورة الملك mp3" in p and "page" in p for p in problems)


def test_check_rows_requires_a_human_type_for_mixed_rows_and_valid_overrides(tmp_path):
    niche = make_niche(tmp_path, [])
    rows = [
        row("a", "keep", status="mixed"),
        row("b", "keep", status="mixed_two", final_type="blog_post", final_format="guide"),
        row("c", "keep", final_type="podcast"),
        row("d", "keep", final_format="essay"),
        row("a", "keep"),
    ]
    problems = decisions.check_rows(rows, niche.known_types)
    assert any("'a'" in p and "final_type" in p for p in problems)
    assert not any("'b'" in p for p in problems)
    assert any("podcast" in p for p in problems)
    assert any("essay" in p for p in problems)
    assert any("more than once" in p for p in problems)


def test_approved_pages_needs_the_gate(tmp_path):
    niche = make_niche(tmp_path, [row("فضل سورة الملك", "keep")])
    with pytest.raises(GateNotApproved):
        decisions.approved_pages(niche)


def test_approved_pages_folds_merges_and_applies_human_overrides(tmp_path):
    rows = [
        row("فضل سورة الملك", "keep"),
        row("فضل قراءة سورة الملك قبل النوم", "merge -> فضل سورة الملك", input_type="secondary",
            search_volume="300"),
        row("سورة الملك مكتوبة", "different page type", final_type="text_page", search_volume=""),
        row("تفسير سورة الملك", "separate page", input_type="secondary", final_format="what_is",
            final_angle="للمبتدئين"),
        row("سورة الملك mp3", "not a fit"),
        row("ملك", "drop (no volume)"),
    ]
    records = [{
        "keyword": "فضل سورة الملك",
        "classification": {"serp_features": ["people_also_ask"], "featured_snippet": "paragraph",
                           "classified_at": "2026-12-01"},
    }]
    niche = make_niche(tmp_path, rows, records)
    gates.approve(niche.paths, "validation", by="Khaled")

    pages = decisions.approved_pages(niche)

    assert [p["main_keyword"] for p in pages] == ["فضل سورة الملك", "سورة الملك مكتوبة", "تفسير سورة الملك"]
    fadl, text_page, tafsir = pages
    assert fadl["secondary_keywords"] == ["فضل قراءة سورة الملك قبل النوم"]
    assert fadl["search_volume"] == 1000 and fadl["keyword_difficulty"] == 10
    assert fadl["source"] == "input"
    assert fadl["classification"] == {
        "intent": "informational", "content_type": "blog_post", "content_format": "guide",
        "content_angle": None, "confidence": 0.8, "serp_features": ["people_also_ask"],
        "featured_snippet": "paragraph", "classified_at": "2026-12-01", "serp_observed": "blog_post/guide",
    }
    assert text_page["search_volume"] is None
    assert text_page["classification"]["content_type"] == "text_page"
    assert text_page["classification"]["content_format"] is None
    assert tafsir["classification"]["content_format"] == "what_is"
    assert tafsir["classification"]["content_angle"] == "للمبتدئين"


def test_a_plan_remembers_what_the_serp_showed_apart_from_what_a_person_chose(tmp_path):
    rows = [
        row("سورة الملك مكتوبة", "different page type", final_type="text_page"),  # the SERP showed blog guides
        row("سورة الملك فيديو", "different page type", content_type="video", content_format="",
            final_type="blog_post", final_format="how_to"),
        row("سورة الملك", "keep", status="mixed", final_type="blog_post", final_format="guide"),
    ]
    niche = make_niche(tmp_path, rows)
    gates.approve(niche.paths, "validation", by="Khaled")

    text_page, video, mixed = (page["classification"] for page in decisions.approved_pages(niche))

    assert text_page["content_type"] == "text_page" and text_page["serp_observed"] == "blog_post/guide"
    assert video["content_format"] == "how_to" and video["serp_observed"] == "video"
    assert mixed["serp_observed"] is None  # a mixed SERP shows no kind of its own


def test_a_row_that_accepted_the_suggested_main_keyword_keeps_the_serp_facts_of_its_record(tmp_path):
    measured = {"serp_features": ["people_also_ask"], "featured_snippet": "paragraph", "classified_at": "2026-11-01"}
    records = [{"keyword": "online quran course", "input_type": "main", "classification": measured,
                "main_keyword_candidate": {"candidate": "quran course online"}}]
    niche = make_niche(tmp_path, [row("quran course online", "keep")], records)
    gates.approve(niche.paths, "validation", by="Khaled")
    [page] = decisions.approved_pages(niche)
    assert page["main_keyword"] == "quran course online"
    assert page["classification"]["serp_features"] == ["people_also_ask"]
    assert page["classification"]["classified_at"] == "2026-11-01"


def test_approved_pages_refuses_a_file_with_problems(tmp_path):
    niche = make_niche(tmp_path, [row("a", "keep"), row("b", "")])
    gates.approve(niche.paths, "validation", by="Khaled")
    with pytest.raises(UserFixableError, match="empty"):
        decisions.approved_pages(niche)


def test_a_merge_may_point_at_a_page_that_already_exists_outside_the_file():
    rows = [row("فضل سورة تبارك", "merge → فضل سورة الملك"), row("سورة الملك للاطفال", "keep")]
    known_types = {"blog_post"}
    assert any("not in the file" in p for p in decisions.check_rows(rows, known_types))
    existing = frozenset({"فضل سوره الملك"})  # normalized main keyword of a page already in the map
    assert decisions.check_rows(rows, known_types, existing) == []


def test_the_approved_plan_separates_new_pages_joins_and_dismissed_keywords(tmp_path):
    rows = [
        row("سورة الملك للاطفال", "keep", input_type="gap"),
        row("قصة سورة الملك للاطفال", "merge → سورة الملك للاطفال", input_type="gap"),
        row("فضل سورة تبارك", "merge → فضل سورة الملك", input_type="gap"),
        row("فضائل سورة الملك", "merge → فضل سورة الملك", input_type="gap"),
        row("سورة الملك mp3", "not a fit", input_type="gap"),
        row("ملك", "drop (no volume)", input_type="gap"),
    ]
    (tmp_path / "niche.md").write_text(NICHE_MD, encoding="utf-8")
    niche = load_niche(tmp_path)
    write_csv(niche.paths.decisions / "gap.csv", rows, decisions.VALIDATION_COLUMNS)
    gates.approve(niche.paths, "gap", by="Khaled")

    plan = decisions.approved_plan(niche, "gap", frozenset({"فضل سوره الملك"}))

    assert [p["main_keyword"] for p in plan.pages] == ["سورة الملك للاطفال"]
    assert plan.pages[0]["secondary_keywords"] == ["قصة سورة الملك للاطفال"] and plan.pages[0]["source"] == "gap"
    assert plan.joined == {"فضل سورة الملك": ["فضل سورة تبارك", "فضائل سورة الملك"]}
    assert plan.dismissed == ["سورة الملك mp3", "ملك"]


def test_precheck_blocks_approval_of_an_unfinished_file(tmp_path):
    niche = make_niche(tmp_path, [row("a", "keep"), row("b", "")])
    with pytest.raises(UserFixableError, match="empty"):
        decisions.precheck(niche, "validation")
    decisions.precheck(make_niche(tmp_path, [row("a", "keep")]), "validation")


# ---- Exceptions only (spec §6.2)
def review_row(**cells):
    return {"input_type": "main", "intent": "informational", "status": "clear", "suggested_decision": "keep",
            "main_keyword_candidate": None, "shared_with": [], **cells}


PAGE = {"page_ref": "Blog!2", "page_role": "informational"}


def test_a_clean_imported_row_has_no_review_reasons():
    assert decisions.review_reasons(review_row(), PAGE) == []
    assert decisions.review_reasons(review_row(), None) == []


@pytest.mark.parametrize(("cells", "page", "expected"), [
    ({"main_keyword_candidate": {"candidate": "better"}}, PAGE, ["main_keyword_changed:better"]),
    ({"intent": "commercial"}, PAGE, ["role_vs_serp:informational/commercial"]),
    ({"intent": "informational"}, {"page_role": "money"}, ["role_vs_serp:money/informational"]),
    ({"intent": "transactional"}, {"page_role": "money"}, []),
    ({}, {"page_role": None}, ["role_unknown"]),
    ({"shared_with": ["other (Blog!3)"]}, PAGE, ["shares_serp_with:other (Blog!3)"]),
    ({"status": "mixed"}, PAGE, ["mixed_serp"]),
    ({"suggested_decision": decisions.MIXED_SUGGESTION}, PAGE, ["mixed_serp"]),
    ({"secondary_of": ["Blog!1"]}, PAGE, ["also_secondary_of:Blog!1"]),
    ({"input_type": "secondary", "status": "mixed"}, PAGE, []),
])
def test_each_review_reason_triggers_alone(cells, page, expected):
    assert decisions.review_reasons(review_row(**cells), page) == expected


def test_the_approved_plan_accepts_prefilled_decisions(tmp_path):
    rows = [row("فضل سورة الملك", "keep", needs_review="no", review_reason=""),
            row("تفسير سورة الملك", "separate page", needs_review="yes", review_reason="role_unknown",
                suggested_decision="separate page")]
    niche = make_niche(tmp_path, rows)
    gates.approve(niche.paths, "validation", by="Khaled")
    assert [p["main_keyword"] for p in decisions.approved_pages(niche)] == ["فضل سورة الملك", "تفسير سورة الملك"]
