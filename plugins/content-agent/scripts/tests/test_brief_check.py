import copy

import pytest
from briefkit import HUB_ID, PAGE_ID, TAFSIR_ID, brief_with, setup, valid_brief, write_brief

from contentlib import brief
from contentlib.store import write_json, write_text


@pytest.fixture()
def niche(tmp_path):
    return setup(tmp_path)[0]


def check(niche, brief_doc=None, **kw):
    if brief_doc is not None:
        write_brief(niche, brief_doc)
    return brief.check(niche, PAGE_ID, **kw)


def has(messages, *words):
    return any(all(word in message for word in words) for message in messages)


def test_a_complete_brief_passes_with_no_problems(niche):
    result = check(niche, valid_brief())
    assert result["problems"] == [] and result["ok"] is True
    assert result["rendered"] is False


def test_missing_file_invalid_json_and_wrong_shape(niche):
    result = brief.check(niche, PAGE_ID)
    assert not result["ok"] and has(result["problems"], "brief.json", "brief data")
    write_text(niche.paths.brief_json(PAGE_ID), "{oops")
    assert has(brief.check(niche, PAGE_ID)["problems"], "not valid JSON")
    write_text(niche.paths.brief_json(PAGE_ID), "[1]")
    assert has(brief.check(niche, PAGE_ID)["problems"], "JSON object")


def test_page_id_must_match_and_the_page_must_exist(niche):
    assert has(check(niche, brief_with(page_id="other-page"))["problems"], "page_id", PAGE_ID)
    assert has(brief.check(niche, "no-such-page")["problems"], "not in the topical map")


@pytest.mark.parametrize("field", ["title", "audience", "information_gain", "main_keyword"])
def test_required_text_fields(niche, field):
    assert has(check(niche, brief_with(**{field: "  "}))["problems"], field)
    assert has(check(niche, brief_with(**{field: ...}))["problems"], field)


def test_main_keyword_must_equal_the_maps(niche):
    assert has(check(niche, brief_with(main_keyword="كلمة أخرى"))["problems"], "main_keyword", "map")


def test_information_gain_must_be_a_real_statement(niche):
    problems = check(niche, brief_with(information_gain="TODO"))["problems"]
    assert has(problems, "information_gain", str(brief.INFORMATION_GAIN_MIN_WORDS))


def test_classification_must_match_the_map(niche):
    changed = copy.deepcopy(valid_brief())
    changed["classification"]["content_format"] = "how_to"
    assert has(check(niche, changed)["problems"], "classification", "content_format")
    changed["classification"]["content_type"] = "service_page"
    assert has(check(niche, changed)["problems"], "classification", "content_type")
    assert has(check(niche, brief_with(classification=...))["problems"], "classification")


def test_format_id_must_be_the_one_the_map_gives_and_loadable(niche):
    assert has(check(niche, brief_with(format_id="how_to"))["problems"], "format_id", "guide")


def test_format_that_cannot_be_loaded_is_reported(tmp_path):
    niche, _, _ = setup(tmp_path, content_type="blog_post", content_format="news")
    doc = brief_with(format_id="news")
    doc["classification"]["content_format"] = "news"
    write_brief(niche, doc)
    assert has(brief.check(niche, PAGE_ID)["problems"], "format", "news")


def test_snippet_target_and_target_length(niche):
    assert has(check(niche, brief_with(featured_snippet_target="video"))["problems"], "featured_snippet_target")
    for bad in ({"min_words": 0, "max_words": 10}, {"min_words": 500, "max_words": 500}, {"min_words": "a"}, 5):
        assert has(check(niche, brief_with(target_length=bad))["problems"], "target_length"), bad


def test_outline_rules(niche):
    assert has(check(niche, brief_with(outline=[]))["problems"], "outline")
    doc = valid_brief()
    doc["outline"][0] = {"level": 4, "text": "x", "section": "subtopics"}
    assert has(check(niche, doc)["problems"], "level")
    doc["outline"][0] = {"level": 2, "section": "subtopics"}
    assert has(check(niche, doc)["problems"], "outline", "text")
    doc["outline"][0] = {"level": 2, "text": "x", "section": "nope"}
    assert has(check(niche, doc)["problems"], "nope", "subtopics")


def test_every_required_body_section_needs_an_outline_item(niche):
    doc = valid_brief()
    doc["outline"] = [item for item in doc["outline"] if item["section"] != "faq"]
    assert has(check(niche, doc)["problems"], "faq")


def test_outline_needs_the_formats_minimum_of_h2(niche):
    doc = valid_brief()
    doc["outline"][2]["level"] = 3
    doc["outline"][4]["level"] = 3
    assert has(check(niche, doc)["problems"], "H2", "4")


def test_must_cover_rules(niche):
    doc = valid_brief()
    doc["must_cover"]["entities"][0]["id"] = "st1"
    assert has(check(niche, doc)["problems"], "duplicate", "st1")
    doc = valid_brief()
    doc["must_cover"]["entities"][0]["terms"] = []
    assert has(check(niche, doc)["problems"], "en1", "terms")
    doc = valid_brief()
    doc["must_cover"]["subtopics"][0]["label"] = ""
    assert has(check(niche, doc)["problems"], "st1", "label")
    doc = valid_brief()
    doc["must_cover"]["questions"][0]["text"] = ""
    assert has(check(niche, doc)["problems"], "q1", "text")
    doc = valid_brief()
    doc["must_cover"]["subtopics"] = []
    assert has(check(niche, doc)["problems"], "sub-topic")
    assert has(check(niche, brief_with(must_cover=...))["problems"], "must_cover")


def test_internal_links_must_be_known_not_self_and_include_the_plan(niche):
    doc = valid_brief()
    doc["internal_links"] = [{"target": "ghost-page"}, {"target": PAGE_ID}, {"target": HUB_ID}]
    problems = check(niche, doc)["problems"]
    assert has(problems, "ghost-page") and has(problems, "itself") and has(problems, TAFSIR_ID, "plans")
    assert not has(problems, HUB_ID)


def test_warnings_do_not_block(niche):
    doc = brief_with(meta_title="ط" * 80, meta_description="", cta="", sources=[], answers=[],
                     secondary_keywords=[])
    doc["must_cover"]["questions"] = []
    result = check(niche, doc)
    assert result["ok"] is True
    for words in (("meta_title",), ("meta_description",), ("cta",), ("sources",), ("answers",), ("secondary",)):
        assert has(result["warnings"], *words), words


def test_warns_when_the_serp_had_paa_but_the_brief_has_no_question(niche):
    doc = valid_brief()
    doc["must_cover"]["questions"] = []
    write_json(niche.paths.brief_data(PAGE_ID), {"serp": {"paa": ["ما فضل سورة الملك؟"]}})
    assert has(check(niche, doc)["warnings"], "PAA")


def test_an_undecided_classification_change_blocks_the_brief_until_a_person_decides(niche):
    write_brief(niche)
    data = {"serp": {"paa": []}, "classification_check": {"changed": True, "needs_human": True,
                                                         "current": {"status": "clear"}}}
    write_json(niche.paths.brief_data(PAGE_ID), data)
    found = brief.check(niche, PAGE_ID)
    assert found["ok"] is False and has(found["problems"], "classification", "reclassify", "brief keep")
    data["classification_check"]["resolved"] = {"by": "Sara"}
    write_json(niche.paths.brief_data(PAGE_ID), data)
    assert brief.check(niche, PAGE_ID)["ok"] is True


def test_malformed_parts_never_crash_the_check(niche):
    doc = valid_brief()
    doc.update(outline="text", must_cover={"subtopics": "x", "entities": [1], "questions": [None]},
               internal_links=[5], target_length=None, classification="x", secondary_keywords="a")
    result = check(niche, doc)
    assert result["ok"] is False and len(result["problems"]) >= 4
