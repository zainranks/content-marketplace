"""The interview gate (`approve interview:<id>`) and `brief finalize`, which approves the brief by itself."""
import json

import pytest
from briefkit import FADL, PAGE_ID, TAFSIR_ID, days_ago, setup, write_brief
from interviewkit import INFORMATIONAL_ANSWERS, informational, money, standards_brief, write_answers, write_data
from support import run_cli
from test_brief_cmd import text_page_serp

from contentlib import gates, interview, mapio
from contentlib import writing_standards as ws
from contentlib.errors import GateNotApproved, UserFixableError
from contentlib.store import read_json

GATE = f"interview:{PAGE_ID}"
BRIEF_GATE = f"brief:{PAGE_ID}"
SEO_ACUITY = {"writing_standards": "seo-acuity", "internal_links": False}


def approve(capsys, niche, gate=GATE):
    return run_cli(capsys, niche, "approve", gate, "--by", "Sara")


def status(niche, page_id=PAGE_ID):
    return mapio.find_page(mapio.load_map(niche.paths.topical_map), page_id)["status"]


@pytest.fixture()
def ready(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    informational(niche)
    assert approve(capsys, niche)[0] == 0
    return niche


# ---- normalization

def test_normalize_folds_case_spaces_diacritics_and_tatweel():
    assert interview.normalize("  فَضْلُ   سُورَةِ  الملك ") == interview.normalize("فضل سورة الملك")
    assert interview.normalize("الفضـــل") == "الفضل"
    assert interview.normalize("Book  NOW") == "book now"


# ---- shape precheck on approval

def test_approval_refuses_when_a_question_is_unanswered(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    informational(niche, {k: v for k, v in INFORMATIONAL_ANSWERS.items() if k != "forbidden"})
    code, _, err = approve(capsys, niche)
    assert code == 2 and "forbidden" in err and gates.approval(niche.paths, GATE) is None


def test_approval_refuses_a_blank_answer_and_a_missing_file(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    write_data(niche)
    code, _, err = approve(capsys, niche)
    assert code == 2 and "answers.json" in err
    write_answers(niche, {**INFORMATIONAL_ANSWERS, "angle": "   "})
    code, _, err = approve(capsys, niche)
    assert code == 2 and "angle" in err


def test_approval_records_the_interview_and_nothing_else(ready):
    assert gates.approval(ready.paths, GATE)["by"] == "Sara"
    assert gates.approval(ready.paths, BRIEF_GATE) is None and status(ready) == "planned"
    assert GATE in gates.all_approvals(ready.paths)


# ---- finalize refusals leave no brief approval

def test_finalize_refuses_without_an_interview_approval(tmp_path):
    niche, _, _ = setup(tmp_path)
    informational(niche)
    with pytest.raises(GateNotApproved, match="interview"):
        interview.finalize(niche, PAGE_ID)
    assert gates.approval(niche.paths, BRIEF_GATE) is None


def test_finalize_refuses_when_the_answers_changed_after_approval(ready):
    write_answers(ready, {**INFORMATIONAL_ANSWERS, "angle": "زاوية أخرى"})
    with pytest.raises(GateNotApproved, match="interview"):
        interview.finalize(ready, PAGE_ID)
    assert gates.approval(ready.paths, BRIEF_GATE) is None


def test_finalize_refuses_a_brief_with_problems(ready):
    write_brief(ready, {**json.loads(ready.paths.brief_json(PAGE_ID).read_text(encoding="utf-8")), "audience": ""})
    with pytest.raises(UserFixableError, match="audience"):
        interview.finalize(ready, PAGE_ID)
    assert gates.approval(ready.paths, BRIEF_GATE) is None and status(ready) == "planned"


@pytest.mark.parametrize(("field", "changes"), [
    ("angle", {"angle": "شيء مختلف تماما"}),
    ("cta", {"cta": "اتصل بنا"}),
    ("sources", {"sources": ["مرجع آخر"]}),
    ("forbidden", {"forbidden": []}),
])
def test_finalize_names_the_field_that_differs_from_the_answer(ready, field, changes):
    stored = json.loads(ready.paths.brief_json(PAGE_ID).read_text(encoding="utf-8"))
    write_brief(ready, {**stored, **changes})
    with pytest.raises(UserFixableError) as caught:
        interview.finalize(ready, PAGE_ID)
    assert field in str(caught.value)
    assert gates.approval(ready.paths, BRIEF_GATE) is None


def test_a_brief_that_changed_after_the_answers_must_still_match(ready):
    """The brief is edited after the interview: finalize compares what is on disk now."""
    stored = json.loads(ready.paths.brief_json(PAGE_ID).read_text(encoding="utf-8"))
    write_brief(ready, {**stored, "information_gain": "نص مختلف تماما عن إجابة الشخص في المقابلة"})
    with pytest.raises(UserFixableError, match="information_gain"):
        interview.finalize(ready, PAGE_ID)


# ---- finalize success

def test_finalize_approves_the_brief_renders_it_and_marks_the_page_briefed(ready):
    result = interview.finalize(ready, PAGE_ID)
    record = gates.approval(ready.paths, BRIEF_GATE)
    assert record["auto"] is True and "Sara" in record["by"] and result["page_id"] == PAGE_ID
    assert ready.paths.brief_md(PAGE_ID).exists() and status(ready) == "briefed"
    gates.require(ready.paths, BRIEF_GATE)  # what `review run` asks for


def test_a_brief_edit_after_finalize_voids_the_automatic_approval(ready):
    interview.finalize(ready, PAGE_ID)
    stored = json.loads(ready.paths.brief_json(PAGE_ID).read_text(encoding="utf-8"))
    write_brief(ready, {**stored, "audience": "جمهور آخر"})
    assert gates.approval(ready.paths, BRIEF_GATE) is None


def test_an_answer_matches_ignoring_case_spacing_and_diacritics(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    informational(niche, {**INFORMATIONAL_ANSWERS, "cta": "  تَواصَل   معنا الآن "})
    approve(capsys, niche)
    assert interview.finalize(niche, PAGE_ID)["mismatches"] == []


def test_a_list_answer_matches_when_every_item_is_in_the_brief_list(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    informational(niche, {**INFORMATIONAL_ANSWERS, "sources": "صحيح الترغيب\nتفسير ابن كثير"},
                  sources=["تفسير ابن كثير", "صحيح الترغيب", "مصدر إضافي"])
    approve(capsys, niche)
    assert gates.approval(niche.paths, BRIEF_GATE) is None
    interview.finalize(niche, PAGE_ID)
    assert gates.approval(niche.paths, BRIEF_GATE)["auto"] is True


def test_a_list_answer_with_an_item_missing_from_the_brief_is_a_mismatch(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    informational(niche, {**INFORMATIONAL_ANSWERS, "sources": "صحيح الترغيب\nتفسير ابن كثير"})
    approve(capsys, niche)
    with pytest.raises(UserFixableError, match="sources"):
        interview.finalize(niche, PAGE_ID)


def test_finalize_works_for_a_money_page_with_the_conversion_fields(tmp_path, capsys):
    niche, _, _ = setup(tmp_path, niche_overrides=SEO_ACUITY)
    money(niche)
    assert approve(capsys, niche)[0] == 0
    interview.finalize(niche, PAGE_ID)
    assert gates.approval(niche.paths, BRIEF_GATE)["auto"] is True


@pytest.mark.parametrize(("field", "changes"), [
    ("conversion.offer", {"conversion": {"offer": "منتج آخر"}}),
    ("conversion.cta_button", {"conversion": {"cta_button": "[اشتر]"}}),
    ("conversion.objections", {"conversion": {"objections": [{"objection": "لا وقت لدي", "answered_in": "الخلاصة"},
                                                               {"objection": "الضمان", "answered_in": "الأسئلة"}]}}),
    ("source_content", {"source_content": ["sources/other.md"]}),
    ("tone", {"tone": "formal"}),
])
def test_a_money_page_is_compared_on_its_conversion_fields(tmp_path, capsys, field, changes):
    niche, _, _ = setup(tmp_path, niche_overrides=SEO_ACUITY)
    base = standards_brief()
    merged = {key: ({**base[key], **value} if key == "conversion" else value) for key, value in changes.items()}
    money(niche, **merged)
    approve(capsys, niche)
    with pytest.raises(UserFixableError) as caught:
        interview.finalize(niche, PAGE_ID)
    assert field in str(caught.value) and gates.approval(niche.paths, BRIEF_GATE) is None


def test_an_informational_page_is_not_compared_on_conversion_fields(ready):
    stored = json.loads(ready.paths.brief_json(PAGE_ID).read_text(encoding="utf-8"))
    assert "conversion" not in stored
    assert interview.finalize(ready, PAGE_ID)["mismatches"] == []


# ---- the CLI

def test_finalize_cli_prints_the_result_and_json(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    informational(niche)
    approve(capsys, niche)
    code, out, _ = run_cli(capsys, niche, "brief", "finalize", PAGE_ID, "--json")
    assert code == 0 and json.loads(out)["page_id"] == PAGE_ID
    assert read_json(niche.paths.approvals)[BRIEF_GATE]["auto"] is True


def test_finalize_cli_refuses_without_approval_with_the_gate_exit_code(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    informational(niche)
    code, _, err = run_cli(capsys, niche, "brief", "finalize", PAGE_ID)
    assert code == 5 and "approve interview" in err


# ---- interview:all-pending

def two_pages(tmp_path):
    niche, _, _ = setup(tmp_path)
    informational(niche)
    write_data(niche, TAFSIR_ID)
    write_answers(niche, INFORMATIONAL_ANSWERS, TAFSIR_ID)
    return niche


def test_all_pending_approves_exactly_the_pages_with_answers_and_no_valid_approval(tmp_path, capsys):
    niche = two_pages(tmp_path)
    approve(capsys, niche)  # the first page is already approved
    write_answers(niche, {**INFORMATIONAL_ANSWERS, "angle": "تغيّرت"})  # ... then its answers changed
    code, out, _ = approve(capsys, niche, "interview:all-pending")
    assert code == 0 and PAGE_ID in out and TAFSIR_ID in out
    assert gates.approval(niche.paths, f"interview:{TAFSIR_ID}") is not None
    assert "interview:all-pending" not in read_json(niche.paths.approvals)


def test_all_pending_skips_a_page_that_is_already_approved(tmp_path, capsys):
    niche = two_pages(tmp_path)
    approve(capsys, niche)
    before = gates.approval(niche.paths, GATE)
    code, out, _ = approve(capsys, niche, "interview:all-pending")
    assert code == 0 and TAFSIR_ID in out and PAGE_ID not in out
    assert gates.approval(niche.paths, GATE) == before


def test_all_pending_refuses_everything_when_one_page_fails_and_names_it(tmp_path, capsys):
    niche = two_pages(tmp_path)
    write_answers(niche, {k: v for k, v in INFORMATIONAL_ANSWERS.items() if k != "cta"}, TAFSIR_ID)
    code, _, err = approve(capsys, niche, "interview:all-pending")
    assert code == 2 and TAFSIR_ID in err and "cta" in err
    assert gates.approval(niche.paths, GATE) is None
    assert gates.approval(niche.paths, f"interview:{TAFSIR_ID}") is None


def test_all_pending_names_every_failing_page(tmp_path, capsys):
    niche = two_pages(tmp_path)
    write_answers(niche, {}, TAFSIR_ID)
    write_answers(niche, {}, PAGE_ID)
    _, _, err = approve(capsys, niche, "interview:all-pending")
    assert TAFSIR_ID in err and PAGE_ID in err


def test_all_pending_with_nothing_pending_says_so(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    code, out, _ = approve(capsys, niche, "interview:all-pending")
    assert code == 0 and "No pending" in out


# ---- the classification choice

def test_the_reclassify_choice_is_applied_on_approval(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, classified_at=days_ago(90))
    fake.serps[FADL] = text_page_serp()
    run_cli(capsys, niche, "brief", "data", PAGE_ID)
    write_answers(niche, {**INFORMATIONAL_ANSWERS, "classification_choice": "reclassify"})
    code, _, _ = approve(capsys, niche)
    page = mapio.find_page(mapio.load_map(niche.paths.topical_map), PAGE_ID)
    assert code == 0 and page["classification"]["content_type"] == "text_page"
    assert page["history"][-1]["by"] == "Sara"


def test_the_keep_choice_is_applied_on_approval(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, classified_at=days_ago(90))
    fake.serps[FADL] = text_page_serp()
    run_cli(capsys, niche, "brief", "data", PAGE_ID)
    write_answers(niche, {**INFORMATIONAL_ANSWERS, "classification_choice": "keep"})
    assert approve(capsys, niche)[0] == 0
    page = mapio.find_page(mapio.load_map(niche.paths.topical_map), PAGE_ID)
    assert page["classification"]["content_type"] == "blog_post"
    assert read_json(niche.paths.brief_data(PAGE_ID))["classification_check"]["resolved"]["by"] == "Sara"


def test_an_unclear_classification_choice_blocks_the_approval(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, classified_at=days_ago(90))
    fake.serps[FADL] = text_page_serp()
    run_cli(capsys, niche, "brief", "data", PAGE_ID)
    write_answers(niche, {**INFORMATIONAL_ANSWERS, "classification_choice": "مش عارف"})
    code, _, err = approve(capsys, niche)
    assert code == 2 and "reclassify" in err and gates.approval(niche.paths, GATE) is None


# ---- fix round 1

def test_the_automatic_approval_stops_counting_when_the_answers_change_later(ready):
    interview.finalize(ready, PAGE_ID)
    gates.require(ready.paths, BRIEF_GATE)
    write_answers(ready, {**INFORMATIONAL_ANSWERS, "angle": "تغيّرت بعد الاعتماد"})
    assert gates.approval(ready.paths, BRIEF_GATE) is None
    with pytest.raises(GateNotApproved):
        gates.require(ready.paths, BRIEF_GATE)


def test_finalize_refuses_when_the_questions_changed_after_approval(ready):
    data = mapio.load_map(ready.paths.topical_map)
    mapio.save_map(ready.paths.topical_map, mapio.update_page(data, PAGE_ID, {"page_role": "money"}),
                   known_types=ready.known_types)
    with pytest.raises(UserFixableError, match="no answer for 'offer'"):
        interview.finalize(ready, PAGE_ID)
    assert gates.approval(ready.paths, BRIEF_GATE) is None


def test_a_brief_edited_between_the_check_and_the_record_is_not_approved(ready, monkeypatch):
    original = interview.brief.render_to_file

    def render_then_edit(niche, page_id):
        target = original(niche, page_id)
        stored = json.loads(niche.paths.brief_json(page_id).read_text(encoding="utf-8"))
        write_brief(niche, {**stored, "audience": "تعديل بعد الفحص"})
        return target

    monkeypatch.setattr(interview.brief, "render_to_file", render_then_edit)
    with pytest.raises(UserFixableError, match="changed while"):
        interview.finalize(ready, PAGE_ID)
    assert BRIEF_GATE not in (read_json(ready.paths.approvals) or {})


# ---- questions with options

def acuity_niche(tmp_path, tone):
    niche, _, _ = setup(tmp_path, niche_overrides=SEO_ACUITY)
    informational(niche, {**INFORMATIONAL_ANSWERS, "tone": tone})
    return niche


def test_check_shape_flags_a_free_text_tone(tmp_path):
    niche = acuity_niche(tmp_path, "Warm, respectful and clear")
    expected = f"'tone' must be one of {', '.join(ws.TONES)}."
    assert expected in interview.check_shape(niche, PAGE_ID)


@pytest.mark.parametrize("tone", ["friendly", " Friendly "])
def test_check_shape_accepts_a_tone_from_the_options(tmp_path, tone):
    niche = acuity_niche(tmp_path, tone)
    assert interview.check_shape(niche, PAGE_ID) == []


def test_approval_refuses_a_free_text_tone(tmp_path, capsys):
    niche = acuity_niche(tmp_path, "Warm, respectful and clear")
    code, _, err = approve(capsys, niche)
    assert code == 2 and "'tone' must be one of" in err and gates.approval(niche.paths, GATE) is None


# ---- a money page with no template: the person's template answer counts (final review I2)

def test_finalize_refuses_a_money_page_whose_person_chose_to_wait_for_a_template(tmp_path, capsys):
    niche, _, _ = setup(tmp_path, niche_overrides=SEO_ACUITY)
    money(niche, {"template": "wait"})
    assert approve(capsys, niche)[0] == 0
    with pytest.raises(UserFixableError, match="template capture") as caught:
        interview.finalize(niche, PAGE_ID)
    assert "wait" in str(caught.value) and gates.approval(niche.paths, BRIEF_GATE) is None


def test_finalize_refuses_a_brief_whose_format_is_not_the_one_the_person_named(tmp_path, capsys):
    niche, _, _ = setup(tmp_path, niche_overrides=SEO_ACUITY)
    money(niche, {"template": "service-page"})
    assert approve(capsys, niche)[0] == 0
    with pytest.raises(UserFixableError, match="service-page"):
        interview.finalize(niche, PAGE_ID)
    assert gates.approval(niche.paths, BRIEF_GATE) is None


@pytest.mark.parametrize("answer", ["no", "No", " لا ", "none", "مفيش", "NONE "])
@pytest.mark.parametrize("field", ["forbidden", "sources"])
def test_a_negative_answer_to_a_list_question_means_an_empty_list(tmp_path, capsys, field, answer):
    niche, _, _ = setup(tmp_path)
    informational(niche, {**INFORMATIONAL_ANSWERS, field: answer}, **{field: []})
    approve(capsys, niche)
    assert interview.finalize(niche, PAGE_ID)["mismatches"] == []


def test_a_negative_answer_does_not_match_a_list_that_still_has_items(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    informational(niche, {**INFORMATIONAL_ANSWERS, "forbidden": "لا"}, forbidden=["ادعاء ممنوع"])
    approve(capsys, niche)
    with pytest.raises(UserFixableError, match="forbidden"):
        interview.finalize(niche, PAGE_ID)


def test_the_literal_no_in_the_brief_list_is_not_what_a_no_answer_means(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    informational(niche, {**INFORMATIONAL_ANSWERS, "forbidden": "no"}, forbidden=["no"])
    approve(capsys, niche)
    with pytest.raises(UserFixableError, match="forbidden"):
        interview.finalize(niche, PAGE_ID)
