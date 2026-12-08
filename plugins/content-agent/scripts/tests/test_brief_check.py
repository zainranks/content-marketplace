import copy

import pytest
from briefkit import HUB_ID, PAGE_ID, TAFSIR_ID, brief_with, setup, valid_brief, write_brief

from contentlib import brief, mapio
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


# ------------------------------------------------------------------ fan-out

FANOUT_ENTRY = {"id": "fo1", "type": "temporal", "query": "سورة الملك في رمضان", "terms": ["في رمضان"]}


def with_fanout(*entries: dict) -> dict:
    doc = copy.deepcopy(valid_brief())
    doc["must_cover"]["fanout"] = list(entries)
    return doc


def write_fanout(niche, *queries: str) -> None:
    write_json(niche.paths.fanout_json(PAGE_ID),
               {"main_keyword": "x", "items": [{"type": "temporal", "query": q} for q in queries]})


def test_a_brief_with_a_valid_fanout_entry_passes(niche):
    write_fanout(niche, FANOUT_ENTRY["query"])
    assert check(niche, with_fanout(FANOUT_ENTRY))["problems"] == []


def test_a_fanout_query_missing_from_the_brief_is_an_error(niche):
    write_fanout(niche, FANOUT_ENTRY["query"], "سورة الملك للأطفال")
    problems = check(niche, with_fanout(FANOUT_ENTRY))["problems"]
    assert len(problems) == 1 and has(problems, "سورة الملك للأطفال", "must_cover.fanout")


def test_a_skipped_entry_counts_as_present_but_needs_a_reason(niche):
    write_fanout(niche, FANOUT_ENTRY["query"])
    skipped = {"id": "fo1", "type": "local", "query": FANOUT_ENTRY["query"], "skipped": "no location angle"}
    assert check(niche, with_fanout(skipped))["problems"] == []
    assert has(check(niche, with_fanout({**skipped, "skipped": " "}))["problems"], "skipped must say why")


def test_fanout_entry_shape_problems_name_the_field(niche):
    doc = with_fanout({"id": "fo1", "type": "weird", "query": "", "terms": []}, {"id": "st1", "type": "local",
                      "query": "q", "terms": ["q"]}, "x")
    problems = check(niche, doc)["problems"]
    assert has(problems, "fanout 'fo1'", "type") and has(problems, "no query") and has(problems, "terms")
    assert has(problems, "duplicate id 'st1'") and has(problems, "fanout 3 must be an object")


def test_fanout_must_be_a_list_and_a_bad_fanout_file_is_a_problem(niche):
    doc = copy.deepcopy(valid_brief())
    doc["must_cover"]["fanout"] = {"a": 1}
    assert has(check(niche, doc)["problems"], "must_cover.fanout must be a list")
    write_json(niche.paths.fanout_json(PAGE_ID), {"items": [{"type": "nope", "query": "q"}]})
    assert has(check(niche, valid_brief())["problems"], "fanout.json", "type")


def test_an_old_brief_without_fanout_still_passes(niche):
    assert check(niche, valid_brief())["problems"] == []


# ---- a live page to be rewritten: every outline item says keep, rewrite or new

def rewrite_niche(tmp_path):
    return setup(tmp_path, status="needs_rewrite")[0]


def with_actions(*actions):
    brief_doc = copy.deepcopy(valid_brief())
    for item, action in zip(brief_doc["outline"], actions, strict=False):
        if action:
            item["action"] = action
    return brief_doc


def test_a_rewrite_brief_needs_an_action_on_every_outline_item(tmp_path):
    niche = rewrite_niche(tmp_path)
    result = check(niche, valid_brief())
    assert not result["ok"] and has(result["problems"], "outline item 1", "action")
    assert len([p for p in result["problems"] if "action" in p]) == 5
    assert check(niche, with_actions(*["keep", "rewrite", "new", "keep", "rewrite"]))["ok"]


def test_a_rewrite_action_must_be_one_of_the_three(tmp_path):
    niche = rewrite_niche(tmp_path)
    result = check(niche, with_actions("delete", "keep", "keep", "keep", "keep"))
    assert has(result["problems"], "outline item 1", "keep, rewrite, new")


def test_a_page_that_is_not_a_rewrite_does_not_need_actions(niche):
    assert check(niche, valid_brief())["ok"]
    assert "current_page" not in check(niche)


def test_a_planned_page_with_an_existing_url_needs_no_actions(tmp_path):
    niche = setup(tmp_path)[0]
    data = mapio.load_map(niche.paths.topical_map)
    mapio.save_map(niche.paths.topical_map, mapio.update_page(data, PAGE_ID, {"existing_url": "https://e.com/x"}),
                   known_types=niche.known_types)
    result = check(niche, valid_brief())
    assert result["ok"] and "current_page" not in result


def test_a_briefed_page_that_was_a_rewrite_still_needs_actions(tmp_path):
    niche = setup(tmp_path, status="briefed")[0]
    history = [{"at": "2026-12-01", "from": "planned", "to": "needs_rewrite", "by": "x"}]
    data = mapio.load_map(niche.paths.topical_map)
    mapio.save_map(niche.paths.topical_map, mapio.update_page(data, PAGE_ID, {"history": history}),
                   known_types=niche.known_types)
    assert has(check(niche, valid_brief())["problems"], "outline item 1", "action")


def test_the_check_lists_the_must_cover_items_the_live_page_lacks(tmp_path):
    niche = rewrite_niche(tmp_path)
    write_text(niche.paths.brief_current(PAGE_ID), "# عنوان\n\nنزول السورة مذكور هنا فقط\n")
    result = check(niche, with_actions(*["keep"] * 5))
    assert result["current_page"]["missing_must_cover"] == [{"id": "en1", "label": "عذاب القبر"}]


def test_without_the_live_page_text_nothing_is_reported_missing(tmp_path):
    niche = rewrite_niche(tmp_path)
    assert check(niche, with_actions(*["keep"] * 5))["current_page"]["missing_must_cover"] == []


# ---- money pages: the page template and the person's template answer (final review I1, I2)

COURSE_TEMPLATE = """---
id: course-page
label: Course
snippet_target: none
strict: true
sections:
  - {id: subtopics, label: Sub-topics, required: true, placement: body}
  - {id: faq, label: FAQ, required: true, placement: body}
  - {id: conclusion, label: خلاصة, required: true, placement: body}
---
Course page.
"""


def money_page(niche, url="https://example.com/other/x/"):
    data = mapio.load_map(niche.paths.topical_map)
    changed = mapio.update_page(data, PAGE_ID, {"page_role": "money", "planned_url": url})
    mapio.save_map(niche.paths.topical_map, changed, known_types=niche.known_types)


def answer_template(niche, value):
    write_json(niche.paths.answers(PAGE_ID), {"page_id": PAGE_ID, "answers": {"template": value}})


def test_brief_check_refuses_an_approved_page_template_edited_to_strict_false(tmp_path):
    from contentlib import gates
    from contentlib.errors import GateNotApproved

    niche = setup(tmp_path, niche_overrides={"page_templates": {"/courses/": "course-page"}})[0]
    money_page(niche, "https://example.com/courses/x/")
    write_text(niche.paths.formats / "course-page.md", COURSE_TEMPLATE)
    gates.approve(niche.paths, "template:course-page", by="K")
    assert check(niche, brief_with(format_id="course-page"))["ok"] is True
    path = niche.paths.formats / "course-page.md"
    path.write_text(COURSE_TEMPLATE.replace("strict: true", "strict: false"), encoding="utf-8")
    with pytest.raises(GateNotApproved, match="template:course-page"):
        check(niche, brief_with(format_id="course-page"))


def test_a_money_page_without_a_template_uses_the_format_the_person_named(niche):
    money_page(niche)
    answer_template(niche, "how-to")
    result = check(niche, valid_brief())
    assert has(result["problems"], "format_id", "how-to")
    answer_template(niche, "guide")
    assert check(niche, valid_brief())["ok"] is True


def test_the_named_format_matches_whatever_its_case_or_spaces(niche):
    money_page(niche)
    answer_template(niche, " Guide ")
    assert check(niche, valid_brief())["ok"] is True


def test_a_money_page_whose_person_chose_to_wait_has_an_unresolved_template(niche):
    money_page(niche)
    answer_template(niche, "wait")
    result = check(niche, valid_brief())
    assert result["ok"] is False and has(result["problems"], "template capture")


def test_a_money_page_without_answers_keeps_its_classified_format(niche):
    money_page(niche)
    assert check(niche, valid_brief())["ok"] is True


@pytest.mark.parametrize("answer", ["../../x", "/etc/passwd", "..\\\\x", "a/b"])
def test_a_template_answer_that_is_not_a_plain_name_is_refused_and_loads_nothing(niche, monkeypatch, answer):
    from contentlib import formats

    loaded = []
    monkeypatch.setattr(brief, "load_format", lambda *args: loaded.append(args))
    money_page(niche)
    answer_template(niche, answer)
    result = check(niche, brief_with(format_id=answer))
    assert result["ok"] is False and has(result["problems"], "template", "اسم")
    assert loaded == []
    with pytest.raises(Exception, match="template name"):
        formats.template_path(niche, answer)


@pytest.mark.parametrize("stated", ["Guide", "GUIDE", " guide"])
def test_a_brief_format_id_that_differs_only_in_case_or_spaces_fails_the_check(niche, stated):
    money_page(niche)
    answer_template(niche, "guide")
    assert has(check(niche, brief_with(format_id=stated))["problems"], "format_id")


def test_hyphen_and_underscore_forms_are_different_format_ids(niche):
    money_page(niche)
    answer_template(niche, "how_to")
    assert has(check(niche, brief_with(format_id="how-to"))["problems"], "format_id")
