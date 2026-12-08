"""`brief questions`: what a person must answer per page, kept apart from the facts the system knows."""
import json

import pytest
from briefkit import HUB_ID, PAGE_ID, TAFSIR_ID, setup
from support import run_cli

from contentlib import brief_recheck, mapio, questions
from contentlib import writing_standards as ws
from contentlib.errors import UserFixableError
from contentlib.store import read_json, write_json

INFORMATIONAL = ["angle", "information_gain", "cta", "sources", "forbidden"]
MONEY = ["template", "offer", "pricing_proof", "objections", "source_content", "cta_code"]
SERVICE_URL = "https://example.com/services/seo"


def data_with(**changes):
    base = {"page_id": PAGE_ID, "length": {"pages": 3, "median": 900}, "format": {"id": "guide", "label": "دليل"},
            "common_headings": [{"text": "نزول السورة", "pages": 3}],
            "serp": {"paa": ["ما فضلها؟"], "snippet": {"owner": None, "shape": "paragraph"}},
            "classification_check": {"needs_human": False}}
    return {**base, **changes}


def page_of(niche, **changes):
    page = mapio.find_page(mapio.load_map(niche.paths.topical_map), PAGE_ID)
    return {**page, **changes}


def ids(result):
    return [q["id"] for q in result["questions"]]


def by_id(result, question_id):
    return next(q for q in result["questions"] if q["id"] == question_id)


def test_informational_page_gets_the_informational_set(tmp_path):
    niche, _, _ = setup(tmp_path)
    result = questions.for_page(niche, page_of(niche), data_with())
    assert ids(result) == INFORMATIONAL
    assert result["page_id"] == PAGE_ID and result["update"] is False
    assert all(q["ask_ar"] and q["suggestion_source"] for q in result["questions"])


def test_money_page_gets_the_money_set_with_prefills(tmp_path):
    niche, _, _ = setup(tmp_path, niche_overrides={"page_templates": {"/services/": "service-page"},
                                                   "cta_codes": {"default": "[book]"}})
    page = page_of(niche, page_role="money", client_doc="docs/seo.md", url=SERVICE_URL)
    result = questions.for_page(niche, page, data_with())
    assert ids(result) == MONEY and result["page_role"] == "money"
    assert by_id(result, "template")["prefill"] == "service-page"
    assert by_id(result, "source_content")["prefill"] == "docs/seo.md"
    assert by_id(result, "cta_code")["prefill"] == "[book]"
    assert by_id(result, "offer")["prefill"] is None


def test_money_page_without_template_or_cta_code(tmp_path):
    niche, _, _ = setup(tmp_path)
    page = page_of(niche, page_role="money", url=SERVICE_URL)
    result = questions.for_page(niche, page, data_with())
    assert by_id(result, "template")["prefill"] == "wait"
    assert by_id(result, "cta_code")["prefill"] is None and by_id(result, "source_content")["prefill"] is None


def test_tone_is_asked_under_seo_acuity_only(tmp_path):
    plain, _, _ = setup(tmp_path / "a")
    acuity, _, _ = setup(tmp_path / "b", niche_overrides={"writing_standards": "seo-acuity"})
    assert "tone" not in ids(questions.for_page(plain, page_of(plain), data_with()))
    assert "tone" in ids(questions.for_page(acuity, page_of(acuity), data_with()))
    money = page_of(acuity, page_role="money")
    assert "tone" in ids(questions.for_page(acuity, money, data_with()))


def test_the_seo_acuity_tone_question_carries_the_choices(tmp_path):
    acuity, _, _ = setup(tmp_path / "a", niche_overrides={"writing_standards": "seo-acuity"})
    tone = by_id(questions.for_page(acuity, page_of(acuity), data_with()), "tone")
    assert tone["options"] == list(ws.TONES)
    assert all(choice in tone["ask_ar"] for choice in ws.TONES)


def test_default_standards_have_no_tone_question(tmp_path):
    niche, _, _ = setup(tmp_path)
    result = questions.for_page(niche, page_of(niche), data_with())
    assert "tone" not in ids(result)
    assert all("options" not in item for item in result["questions"])


def test_classification_choice_only_when_a_person_must_decide(tmp_path):
    niche, _, _ = setup(tmp_path)
    open_check = {"needs_human": True, "changed": True}
    asked = questions.for_page(niche, page_of(niche), data_with(classification_check=open_check))
    assert "classification_choice" in ids(asked)
    settled = {**open_check, "resolved": {"decision": "keep"}}
    assert "classification_choice" not in ids(
        questions.for_page(niche, page_of(niche), data_with(classification_check=settled)))
    assert "classification_choice" not in ids(questions.for_page(niche, page_of(niche), data_with()))


def test_facts_are_listed_and_never_asked(tmp_path):
    niche, _, _ = setup(tmp_path)
    write_json(niche.paths.fanout_json(PAGE_ID), {"main_keyword": "x", "items": [
        {"type": "follow-up", "query": "متى تقرأ سورة الملك؟"}]})
    current = {"url": "https://example.com/fadl", "words": 400}
    result = questions.for_page(niche, page_of(niche, status="needs_rewrite"), data_with(current_page=current))
    assert result["update"] is True
    facts = result["facts"]
    assert set(facts) == {"length", "format", "outline_from", "paa", "fanout", "snippet", "current_page"}
    assert facts["length"]["median"] == 900 and facts["paa"] == ["ما فضلها؟"]
    assert facts["fanout"][0]["query"] == "متى تقرأ سورة الملك؟" and facts["current_page"] == current
    assert facts["snippet"]["shape"] == "paragraph" and facts["outline_from"] == "current_page"
    assert not set(ids(result)) & set(facts)


def test_outline_comes_from_the_serp_headings_or_the_format(tmp_path):
    niche, _, _ = setup(tmp_path)
    shared = questions.for_page(niche, page_of(niche), data_with())
    bare = questions.for_page(niche, page_of(niche), data_with(common_headings=[]))
    assert shared["facts"]["outline_from"] == "serp_headings" and bare["facts"]["outline_from"] == "format"


def real_check(niche, found_type):
    record = {"classification": {"content_type": found_type, "content_format": None, "status": "clear",
                                 "intent": "x", "confidence": 0.9, "serp_features": [], "featured_snippet": None}}
    return brief_recheck.classification_check(page_of(niche), record, brief_recheck.REASON_STALE)


def test_classification_choice_follows_a_real_check(tmp_path):
    niche, _, _ = setup(tmp_path)
    changed = real_check(niche, "product")
    assert changed["needs_human"]
    asked = questions.for_page(niche, page_of(niche), data_with(classification_check=changed))
    assert "classification_choice" in ids(asked)
    settled = {**changed, "resolved": {"decision": "keep"}}
    assert "classification_choice" not in ids(
        questions.for_page(niche, page_of(niche), data_with(classification_check=settled)))
    assert brief_recheck.needs_decision(changed) and not brief_recheck.needs_decision(settled)


def test_informational_cta_is_prefilled_from_the_niche(tmp_path):
    with_code, _, _ = setup(tmp_path / "a", niche_overrides={"cta_codes": {"default": "[book]"}})
    without, _, _ = setup(tmp_path / "b")
    asked = by_id(questions.for_page(with_code, page_of(with_code), data_with()), "cta")
    assert asked["prefill"] == "[book]" and asked["suggestion_source"] == questions.SOURCE_NICHE
    assert by_id(questions.for_page(without, page_of(without), data_with()), "cta")["prefill"] is None


def test_cli_lists_pages_in_input_order(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    for page_id in (TAFSIR_ID, PAGE_ID):
        write_json(niche.paths.brief_data(page_id), data_with(page_id=page_id))
    code, out, err = run_cli(capsys, niche, "brief", "questions", TAFSIR_ID, PAGE_ID, "--json")
    assert code == 0 and err == ""
    assert [r["page_id"] for r in json.loads(out)] == [TAFSIR_ID, PAGE_ID]


def test_cli_names_the_page_without_data(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    write_json(niche.paths.brief_data(PAGE_ID), data_with())
    code, _, err = run_cli(capsys, niche, "brief", "questions", PAGE_ID, HUB_ID, "--json")
    assert code != 0 and HUB_ID in err and f"content-agent brief data {HUB_ID}" in err


def test_cli_rejects_an_unknown_page(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    code, _, err = run_cli(capsys, niche, "brief", "questions", "nope", "--json")
    assert code != 0 and "nope" in err and "topical map" in err


def test_cli_prints_a_readable_list_without_json(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    write_json(niche.paths.brief_data(PAGE_ID), data_with())
    code, out, _ = run_cli(capsys, niche, "brief", "questions", PAGE_ID)
    assert code == 0 and PAGE_ID in out and "angle" in out
    assert read_json(niche.paths.brief_data(PAGE_ID))["page_id"] == PAGE_ID


def test_unreadable_data_is_an_error():
    with pytest.raises(UserFixableError):
        questions.require_data(None, "fadl")


def test_a_person_only_question_labels_its_suggestion_as_a_draft_to_replace(tmp_path):
    niche, _, _ = setup(tmp_path)
    money = questions.for_page(niche, page_of(niche, page_role="money", url=SERVICE_URL), data_with())
    informational = questions.for_page(niche, page_of(niche), data_with())
    for result in (money, informational):
        for item in result["questions"]:
            person = item["suggestion_source"] == questions.SOURCE_PERSON
            assert (item.get("suggestion_label") == questions.DRAFT_LABEL) is person, item["id"]
    assert {"information_gain", "offer", "pricing_proof"} <= {
        q["id"] for r in (money, informational) for q in r["questions"] if q.get("suggestion_label")}
    assert "مسودة" in questions.DRAFT_LABEL and "العميل" in questions.DRAFT_LABEL
