import hashlib
from pathlib import Path

import pytest
from review_fixtures import (
    BRIEF,
    DRAFT,
    NICHE_MD,
    PAGE_ID,
    brief,
    make_niche,
    setup_page,
    skip_brief_standards,
    write_map,
)

from contentlib import factcheck, gates, mapio, review
from contentlib.errors import GateNotApproved, UserFixableError
from contentlib.store import read_json, write_json

QUOTE = "نص عام يشرح الفكرة بوضوح"  # the first words of every filler paragraph in the fixture draft
CHECK_ORDER = [
    "format_structure", "semantic_coverage", "paa_questions", "featured_snippet", "internal_links",
    "niche_rules", "information_gain", "main_keyword_placement", "fact_check", "over_optimization", "length", "meta",
    "answer_first", "lead_density", "sentence_length", "fact_density", "structure", "arabic_register",
]
ROUND_LIMIT_MD = NICHE_MD.replace("domain: example.com", "domain: example.com\nthresholds:\n  max_review_rounds: 2")


@pytest.fixture(autouse=True)
def quiet_factcheck(monkeypatch):
    monkeypatch.setattr(factcheck, "run_factcheck", lambda niche, text: [])


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def status_of(niche) -> str:
    return mapio.find_page(mapio.load_map(niche.paths.topical_map), PAGE_ID)["status"]


def fact(niche, draft: str = DRAFT, issues: tuple = ()) -> None:
    """What the fact-checker agent leaves behind."""
    write_json(niche.paths.factcheck(PAGE_ID), {"draft_sha256": sha(draft), "checked": ["الادعاءات"],
                                                "issues": list(issues)})


def judge(niche, draft: str = DRAFT, **parts) -> None:
    """Both reviewers answered: the content-reviewer's judgments and a clean fact check."""
    body = {
        "draft_sha256": sha(draft), "items": [],
        "niche_rules": {"checked": ["قاعدة"], "violations": []},
        "information_gain": {"present": True, "evidence": QUOTE},
        "language": {"issues": []}, "fact_check": {"issues": []},
    }
    write_json(niche.paths.judgments(PAGE_ID), {**body, **parts})
    fact(niche, draft)


def check_of(result: dict, check_id: str) -> dict:
    return next(c for c in result["checks"] if c["id"] == check_id)


@pytest.fixture()
def niche(tmp_path):
    found = make_niche(tmp_path)
    setup_page(found)
    return found


# ------------------------------------------------------------------ run_review

def test_run_writes_the_review_json_and_md(niche):
    result = review.run_review(niche, PAGE_ID)
    assert [c["id"] for c in result["checks"]] == CHECK_ORDER
    assert (result["page_id"], result["round"], result["verdict"], result["history"]) == (PAGE_ID, 1, "pending", [])
    assert result["draft_sha256"] == sha(DRAFT)
    assert result["needs_judgment"] == []
    assert check_of(result, "niche_rules")["status"] == "needs_judgment"
    assert check_of(result, "format_structure")["status"] == "pass"
    saved = read_json(niche.paths.reviews / f"{PAGE_ID}.review.json")
    assert saved == result
    assert (niche.paths.reviews / f"{PAGE_ID}.review.md").exists()


def test_run_lists_what_needs_judgment(niche):
    setup_page(niche, draft=DRAFT.replace("قراءتها قبل النوم", "قراءتها في المساء"))
    result = review.run_review(niche, PAGE_ID)
    assert result["needs_judgment"] == [{"id": "st3", "kind": "subtopic", "label": "وقت القراءة"}]
    assert check_of(result, "semantic_coverage")["status"] == "fail"


def test_run_requires_the_approved_brief(tmp_path):
    found = make_niche(tmp_path)
    setup_page(found, approve=False)
    with pytest.raises(GateNotApproved):
        review.run_review(found, PAGE_ID)


def test_run_requires_a_draft_and_a_reviewable_status(niche):
    niche.paths.draft(PAGE_ID).unlink()
    with pytest.raises(UserFixableError, match="draft"):
        review.run_review(niche, PAGE_ID)
    setup_page(niche)
    write_map(niche, "planned")
    with pytest.raises(UserFixableError, match="briefed or written"):
        review.run_review(niche, PAGE_ID)
    write_map(niche, "written")
    assert review.run_review(niche, PAGE_ID)["round"] == 1


def test_a_page_missing_from_the_map_is_a_fixable_error(niche):
    write_json(niche.paths.topical_map, {"niche": "q", "updated_at": "2026-12-01", "pillars": []})
    with pytest.raises(UserFixableError, match=PAGE_ID):
        review.run_review(niche, PAGE_ID)


def test_run_refuses_a_brief_format_id_that_is_not_the_page_format(niche):
    setup_page(niche, brief_data=brief(format_id="text_page"))
    with pytest.raises(UserFixableError, match="text_page") as caught:
        review.run_review(niche, PAGE_ID)
    assert "'guide'" in str(caught.value) and "brief check" in str(caught.value)


def test_run_falls_back_to_the_map_classification_without_format_id(niche):
    data = {k: v for k, v in BRIEF.items() if k != "format_id"}
    setup_page(niche, brief_data=data)
    assert check_of(review.run_review(niche, PAGE_ID), "format_structure")["status"] == "pass"


# ------------------------------------------------------------------ finalize_review

def test_finalize_passes_and_moves_the_page_to_written(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche)
    result = review.finalize_review(niche, PAGE_ID, by="reviewer-1")
    assert result["verdict"] == "pass"
    assert check_of(result, "niche_rules")["status"] == "pass"
    assert check_of(result, "information_gain")["status"] == "pass"
    assert status_of(niche) == "written"
    page = mapio.find_page(mapio.load_map(niche.paths.topical_map), PAGE_ID)
    assert page["history"][-1]["by"] == "reviewer-1" and page["history"][-1]["note"] == "review passed"
    assert result["history"][-1]["verdict"] == "pass"
    text = (niche.paths.reviews / f"{PAGE_ID}.review.md").read_text(encoding="utf-8")
    assert "## الناقص بالتحديد" in text and "هيكل الفورمات" in text


def test_finalize_requires_a_judgments_file_and_says_what_to_write(niche):
    review.run_review(niche, PAGE_ID)
    with pytest.raises(UserFixableError) as info:
        review.finalize_review(niche, PAGE_ID)
    assert f"{PAGE_ID}.judgments.json" in str(info.value)
    assert "niche_rules" in str(info.value) and "information_gain" in str(info.value)


def test_finalize_needs_a_prior_run_and_cannot_repeat(niche):
    with pytest.raises(UserFixableError, match="review run"):
        review.finalize_review(niche, PAGE_ID)
    review.run_review(niche, PAGE_ID)
    judge(niche)
    review.finalize_review(niche, PAGE_ID)
    with pytest.raises(UserFixableError, match="already"):
        review.finalize_review(niche, PAGE_ID)


def test_judgments_for_another_draft_are_rejected(niche):
    review.run_review(niche, PAGE_ID)
    write_json(niche.paths.judgments(PAGE_ID), {"draft_sha256": "0" * 64})
    with pytest.raises(UserFixableError, match="different version of the draft"):
        review.finalize_review(niche, PAGE_ID)


def test_a_draft_edited_after_the_run_must_be_rerun(niche):
    review.run_review(niche, PAGE_ID)
    edited = DRAFT + "\nسطر جديد\n"
    setup_page(niche, draft=edited)
    judge(niche, edited)
    with pytest.raises(UserFixableError, match="review run"):
        review.finalize_review(niche, PAGE_ID)


def test_malformed_judgments_are_rejected(niche):
    review.run_review(niche, PAGE_ID)
    write_json(niche.paths.judgments(PAGE_ID), {"draft_sha256": sha(DRAFT), "items": "nope"})
    with pytest.raises(UserFixableError, match="items"):
        review.finalize_review(niche, PAGE_ID)


def paraphrased(niche):
    draft = DRAFT.replace("قراءتها قبل النوم", "قراءتها في المساء")
    setup_page(niche, draft=draft)
    review.run_review(niche, PAGE_ID)
    return draft


def test_a_verified_judgment_covers_a_subtopic(niche):
    draft = paraphrased(niche)
    judge(niche, draft, items=[{"id": "st3", "covered": True, "evidence": "قراءتها في المساء"}])
    result = review.finalize_review(niche, PAGE_ID)
    assert check_of(result, "semantic_coverage")["status"] == "pass"
    assert result["verdict"] == "pass"
    assert result["judgments"]["accepted"] == ["st3"]


def test_evidence_with_diacritics_and_punctuation_is_still_verified(niche):
    draft = paraphrased(niche)
    judge(niche, draft, items=[{"id": "st3", "covered": True, "evidence": "«قِراءَتُها في المَساءِ»،"}])
    assert review.finalize_review(niche, PAGE_ID)["verdict"] == "pass"


def test_invented_evidence_is_rejected_with_a_reason(niche):
    draft = paraphrased(niche)
    judge(niche, draft, items=[{"id": "st3", "covered": True, "evidence": "جملة لم تكتب في الدرافت أبدا"}])
    result = review.finalize_review(niche, PAGE_ID)
    assert result["verdict"] == "revise"
    assert result["judgments"]["rejected"][0]["id"] == "st3"
    assert "draft" in result["judgments"]["rejected"][0]["reason"]
    assert "st3" in " ".join(check_of(result, "semantic_coverage")["missing"])


def test_short_evidence_is_rejected_unless_the_item_is_itself_short(niche):
    long_label = brief(must_cover={"subtopics": [
        {"id": "st1", "label": "الحماية من عذاب القبر", "terms": ["غير موجودة هنا"]}], "entities": [], "questions": []})
    setup_page(niche, brief_data=long_label)
    review.run_review(niche, PAGE_ID)
    judge(niche, items=[{"id": "st1", "covered": True, "evidence": "عذاب القبر"}])
    result = review.finalize_review(niche, PAGE_ID)
    assert result["judgments"]["rejected"][0]["id"] == "st1" and "4" in result["judgments"]["rejected"][0]["reason"]


def test_a_one_word_item_may_be_confirmed_by_a_one_word_quote(niche):
    short = brief(must_cover={"subtopics": [{"id": "st1", "label": "تبارك", "terms": ["غير موجودة هنا"]}],
                              "entities": [], "questions": []})
    setup_page(niche, brief_data=short)
    review.run_review(niche, PAGE_ID)
    judge(niche, items=[{"id": "st1", "covered": True, "evidence": "تبارك"}])
    assert review.finalize_review(niche, PAGE_ID)["judgments"]["accepted"] == ["st1"]


def test_entities_and_unknown_ids_cannot_be_confirmed_by_judgment(niche):
    draft = DRAFT.replace("تبارك", "الملك")
    setup_page(niche, draft=draft)
    review.run_review(niche, PAGE_ID)
    judge(niche, draft, items=[
        {"id": "en1", "covered": True, "evidence": QUOTE}, {"id": "zz9", "covered": True, "evidence": QUOTE},
        {"id": "st1", "covered": False, "evidence": QUOTE},
    ])
    result = review.finalize_review(niche, PAGE_ID)
    reasons = {r["id"]: r["reason"] for r in result["judgments"]["rejected"]}
    assert "script" in reasons["en1"] and "unknown" in reasons["zz9"] and "not covered" in reasons["st1"]
    assert check_of(result, "semantic_coverage")["missing"] == ["en1: تبارك"]


def test_a_confirmed_question_satisfies_paa(niche):
    draft = DRAFT.replace("كم عدد آيات سورة الملك؟", "كم آية فيها؟")
    setup_page(niche, draft=draft)
    review.run_review(niche, PAGE_ID)
    assert check_of(read_json(niche.paths.reviews / f"{PAGE_ID}.review.json"), "paa_questions")["status"] == "fail"
    judge(niche, draft, items=[{"id": "q2", "covered": True, "evidence": "كم آية فيها بوضوح"}])
    result = review.finalize_review(niche, PAGE_ID)
    assert check_of(result, "paa_questions")["status"] == "pass", result["judgments"]
    assert result["verdict"] == "pass", [c for c in result["checks"] if c["status"] != "pass"]


def test_niche_rule_violations_need_verified_evidence(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche, niche_rules={"checked": ["a", "b"], "violations": [
        {"rule": "لا تنسب حديثًا بلا مصدر", "evidence": QUOTE, "fix": "أضف المصدر"},
        {"rule": "قاعدة وهمية", "evidence": "اقتباس غير موجود في المقال إطلاقا", "fix": "x"},
    ]})
    result = review.finalize_review(niche, PAGE_ID)
    rules = check_of(result, "niche_rules")
    assert rules["status"] == "fail" and len(rules["missing"]) == 1
    assert "لا تنسب حديثًا بلا مصدر" in rules["missing"][0] and "أضف المصدر" in rules["missing"][0]
    assert any("unverified" in line and "قاعدة وهمية" in line for line in rules["details"])
    assert result["verdict"] == "revise"


def test_an_unverified_violation_alone_does_not_fail_niche_rules(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche, niche_rules={"checked": [], "violations": [
        {"rule": "قاعدة وهمية", "evidence": "اقتباس غير موجود في المقال إطلاقا", "fix": "x"}]})
    result = review.finalize_review(niche, PAGE_ID)
    assert check_of(result, "niche_rules")["status"] == "pass"
    assert any("unverified" in line for line in check_of(result, "niche_rules")["details"])


def test_information_gain_needs_present_true_with_verified_evidence(niche):
    for gain, expected in [
        ({"present": False, "evidence": ""}, "fail"),
        ({"present": True, "evidence": "اقتباس غير موجود في المقال إطلاقا"}, "fail"),
        ({"present": True, "evidence": QUOTE}, "pass"),
    ]:
        setup_page(niche)
        review.run_review(niche, PAGE_ID)
        judge(niche, information_gain=gain)
        assert check_of(review.finalize_review(niche, PAGE_ID), "information_gain")["status"] == expected


def test_missing_niche_rules_or_gain_keeps_needs_judgment_and_blocks_a_pass(niche):
    review.run_review(niche, PAGE_ID)
    write_json(niche.paths.judgments(PAGE_ID), {"draft_sha256": sha(DRAFT), "items": []})
    fact(niche)
    result = review.finalize_review(niche, PAGE_ID)
    assert check_of(result, "niche_rules")["status"] == "needs_judgment"
    assert check_of(result, "information_gain")["status"] == "needs_judgment"
    assert result["verdict"] == "revise"


def test_fact_check_judgment_errors_fail_and_warnings_do_not(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche, fact_check={"issues": [{"claim": QUOTE, "problem": "معلومة خاطئة", "severity": "error"}]})
    result = review.finalize_review(niche, PAGE_ID)
    assert check_of(result, "fact_check")["status"] == "fail"
    assert "معلومة خاطئة" in " ".join(check_of(result, "fact_check")["missing"])
    setup_page(niche)
    review.run_review(niche, PAGE_ID)
    judge(niche, fact_check={"issues": [{"claim": QUOTE, "problem": "تحقق منها", "severity": "warning"}]})
    result = review.finalize_review(niche, PAGE_ID)
    assert check_of(result, "fact_check")["status"] == "warn" and result["verdict"] == "pass"


def test_finalize_requires_the_fact_checkers_file_and_says_who_writes_it(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche)
    niche.paths.factcheck(PAGE_ID).unlink()
    with pytest.raises(UserFixableError) as info:
        review.finalize_review(niche, PAGE_ID)
    assert f"{PAGE_ID}.factcheck.json" in str(info.value) and "fact-checker" in str(info.value)
    assert sha(DRAFT) in str(info.value) and "issues" in str(info.value)


def test_a_fact_check_of_another_draft_is_rejected(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche)
    write_json(niche.paths.factcheck(PAGE_ID), {"draft_sha256": "0" * 64, "issues": []})
    with pytest.raises(UserFixableError, match="fact check is for a different version of the draft"):
        review.finalize_review(niche, PAGE_ID)


@pytest.mark.parametrize("body", [["not", "an", "object"], {"issues": "nope"}, {"issues": ["text"]}])
def test_a_malformed_fact_check_file_is_rejected(niche, body):
    review.run_review(niche, PAGE_ID)
    judge(niche)
    shaped = {"draft_sha256": sha(DRAFT), **body} if isinstance(body, dict) else body
    write_json(niche.paths.factcheck(PAGE_ID), shaped)
    with pytest.raises(UserFixableError, match="factcheck.json"):
        review.finalize_review(niche, PAGE_ID)


def test_an_error_of_the_fact_checker_fails_the_review(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche)
    fact(niche, issues=({"claim": QUOTE, "problem": "ادعاء بلا مصدر", "severity": "error"},))
    result = review.finalize_review(niche, PAGE_ID)
    found = check_of(result, "fact_check")
    assert found["status"] == "fail" and "ادعاء بلا مصدر" in " ".join(found["missing"])
    assert result["verdict"] == "revise" and status_of(niche) == "briefed"


def test_a_warning_of_the_fact_checker_is_shown_and_does_not_fail(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche)
    fact(niche, issues=({"claim": QUOTE, "problem": "راجعها مع متخصص", "severity": "warning"},))
    result = review.finalize_review(niche, PAGE_ID)
    found = check_of(result, "fact_check")
    assert found["status"] == "warn" and "راجعها مع متخصص" in " ".join(found["details"])
    assert result["verdict"] == "pass"


def test_issues_of_the_reviewer_and_of_the_fact_checker_are_both_counted(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche, fact_check={"issues": [{"claim": QUOTE, "problem": "من المراجِع", "severity": "warning"}]})
    fact(niche, issues=({"claim": QUOTE, "problem": "من مدقق المعلومات", "severity": "warning"},))
    details = " ".join(check_of(review.finalize_review(niche, PAGE_ID), "fact_check")["details"])
    assert "من المراجِع" in details and "من مدقق المعلومات" in details


def test_script_fact_check_errors_survive_finalize(niche, monkeypatch):
    monkeypatch.setattr(factcheck, "run_factcheck",
                        lambda n, t: [{"id": "r", "severity": "error", "message": "آية غير صحيحة", "quote": "ق"}])
    review.run_review(niche, PAGE_ID)
    judge(niche)
    assert review.finalize_review(niche, PAGE_ID)["verdict"] == "revise"


def test_language_issues_are_warnings_only(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche, language={"issues": [{"evidence": QUOTE, "problem": "ركاكة", "fix": "أعد الصياغة"}]})
    result = review.finalize_review(niche, PAGE_ID)
    assert result["verdict"] == "pass"
    assert "ركاكة" in " ".join(result["warnings"])
    assert "ركاكة" in (niche.paths.reviews / f"{PAGE_ID}.review.md").read_text(encoding="utf-8")


def test_revise_moves_a_written_page_back_to_briefed_and_keeps_history(niche):
    write_map(niche, "written")
    review.run_review(niche, PAGE_ID)
    judge(niche, information_gain={"present": False, "evidence": ""})
    result = review.finalize_review(niche, PAGE_ID)
    assert result["verdict"] == "revise" and status_of(niche) == "briefed"
    again = review.run_review(niche, PAGE_ID)
    assert again["round"] == 2 and again["history"] == result["history"] and len(again["history"]) == 1
    assert again["verdict"] == "pending"


def test_a_failed_round_drops_the_hash_of_an_earlier_pass(niche):
    """A failed or escalated round sends the page back to briefed; a person who then accepts it by hand
    accepts the current draft, so the old pass must not block its export."""
    write_map(niche, "written")
    write_json(niche.paths.review_json(PAGE_ID), {"verdict": "pass", "passed_draft_sha256": "old", "history": []})
    assert review.run_review(niche, PAGE_ID)["passed_draft_sha256"] == "old"
    judge(niche, information_gain={"present": False, "evidence": ""})
    result = review.finalize_review(niche, PAGE_ID)
    assert result["verdict"] == "revise" and "passed_draft_sha256" not in result
    assert "passed_draft_sha256" not in read_json(niche.paths.review_json(PAGE_ID))
    assert review.passed_sha(read_json(niche.paths.review_json(PAGE_ID))) is None


def test_escalates_when_failed_rounds_reach_the_limit(tmp_path):
    found = make_niche(tmp_path, ROUND_LIMIT_MD)
    setup_page(found)
    verdicts = []
    for _ in range(2):
        review.run_review(found, PAGE_ID)
        judge(found, information_gain={"present": False, "evidence": ""})
        verdicts.append(review.finalize_review(found, PAGE_ID)["verdict"])
    assert verdicts == ["revise", "escalate"]
    assert "إنسان" in (found.paths.reviews / f"{PAGE_ID}.review.md").read_text(encoding="utf-8")


def test_a_pass_after_failures_still_passes(tmp_path):
    found = make_niche(tmp_path, ROUND_LIMIT_MD)
    setup_page(found)
    review.run_review(found, PAGE_ID)
    judge(found, information_gain={"present": False, "evidence": ""})
    review.finalize_review(found, PAGE_ID)
    review.run_review(found, PAGE_ID)
    judge(found)
    result = review.finalize_review(found, PAGE_ID)
    assert result["verdict"] == "pass" and status_of(found) == "written"
    assert [h["verdict"] for h in result["history"]] == ["revise", "pass"]


def test_failing_deterministic_check_means_revise_with_the_missing_list(niche):
    draft = DRAFT.replace("[تفسير سورة الملك](page:tafsir-surah-al-mulk)", "تفسير سورة الملك")
    setup_page(niche, draft=draft)
    review.run_review(niche, PAGE_ID)
    judge(niche, draft)
    result = review.finalize_review(niche, PAGE_ID)
    assert result["verdict"] == "revise"
    text = (niche.paths.reviews / f"{PAGE_ID}.review.md").read_text(encoding="utf-8")
    assert "tafsir-surah-al-mulk" in text and "الجولة" in text


# ------------------------------------------------------------------ score

def test_score_needs_no_gate_and_reports_coverage(tmp_path):
    found = make_niche(tmp_path)
    setup_page(found, approve=False, draft=DRAFT.replace("قراءتها قبل النوم", "قراءتها في المساء"))
    report = review.score(found, PAGE_ID)
    assert report["covered"] == 5 and report["total"] == 6 and report["needs_judgment"][0]["id"] == "st3"


def test_score_requires_brief_and_draft(tmp_path):
    found = make_niche(tmp_path)
    with pytest.raises(UserFixableError, match="brief"):
        review.score(found, PAGE_ID)
    write_json(found.paths.brief_json(PAGE_ID), BRIEF)
    with pytest.raises(UserFixableError, match="draft"):
        review.score(found, PAGE_ID)


# ------------------------------------------------------------------ seo-acuity profile

STANDARDS_IDS = ["standards_structure", "standards_style", "standards_headings", "standards_media",
                 "standards_judgment"]
GUIDE_TEMPLATE = (Path(review.__file__).resolve().parents[2] / "skills" / "write-content" / "references"
                  / "formats" / "guide.md")


def seo_acuity_niche(tmp_path, links: str = "false"):
    tmp_path.mkdir(parents=True, exist_ok=True)
    md = NICHE_MD.replace("language_code: ar", f"language_code: ar\nwriting_standards: seo-acuity\n"
                                                f"internal_links: {links}")
    found = make_niche(tmp_path, md)
    found.paths.formats.mkdir(parents=True, exist_ok=True)
    (found.paths.formats / "guide.md").write_text(GUIDE_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    setup_page(found)
    return found


def test_seo_acuity_appends_the_standards_checks_after_meta(tmp_path, monkeypatch):
    skip_brief_standards(monkeypatch)
    result = review.run_review(seo_acuity_niche(tmp_path), PAGE_ID)
    assert [c["id"] for c in result["checks"]] == [*CHECK_ORDER, *STANDARDS_IDS]
    assert check_of(result, "standards_judgment")["status"] == "needs_judgment"


def test_a_brief_approved_before_the_switch_to_seo_acuity_is_refused(tmp_path):
    with pytest.raises(UserFixableError, match="approve it again") as caught:
        review.run_review(seo_acuity_niche(tmp_path), PAGE_ID)
    assert "search_intent_statement" in str(caught.value)


def test_internal_links_off_fails_a_draft_that_links(tmp_path, monkeypatch):
    skip_brief_standards(monkeypatch)
    found = seo_acuity_niche(tmp_path)
    assert check_of(review.run_review(found, PAGE_ID), "internal_links")["status"] == "fail"
    linked = seo_acuity_niche(tmp_path / "on", links="true")
    assert check_of(review.run_review(linked, PAGE_ID), "internal_links")["status"] == "pass"


def test_the_default_profile_has_no_standards_checks(niche):
    ids = [c["id"] for c in review.run_review(niche, PAGE_ID)["checks"]]
    assert not set(STANDARDS_IDS) & set(ids)


# ------------------------------------------------------------------ answer_first

def _strict_format(niche, strict: bool) -> None:
    guide = (Path(__file__).resolve().parents[2] / "skills/write-content/references/formats/guide.md")
    text = guide.read_text(encoding="utf-8").replace("snippet_target: paragraph",
                                                     f"snippet_target: paragraph\nstrict: {str(strict).lower()}", 1)
    niche.paths.formats.mkdir(parents=True, exist_ok=True)
    (niche.paths.formats / "guide.md").write_text(text, encoding="utf-8")
    if strict:
        gates.approve(niche.paths, "template:guide", by="tester")


def test_a_non_strict_format_gets_the_answer_first_check(niche):
    _strict_format(niche, False)
    assert check_of(review.run_review(niche, PAGE_ID), "answer_first")["status"] == "pass"


def test_a_strict_format_does_not_get_the_answer_first_check(niche):
    _strict_format(niche, True)
    ids = [c["id"] for c in review.run_review(niche, PAGE_ID)["checks"]]
    assert "answer_first" not in ids
    assert not {"lead_density", "sentence_length", "fact_density", "structure"} & set(ids)


# ------------------------------------------------------------------ fan-out

FANOUT = [
    {"id": f"fo{n}", "type": "temporal", "query": f"سؤال {n}", "terms": [term]}
    for n, term in enumerate(["قبل النوم", "عذاب القبر", "نزول السورة", "غائب أول", "غائب ثان"], start=1)
]


def fanout_brief(*extra: dict) -> dict:
    found = brief()
    found["must_cover"] = {**found["must_cover"], "fanout": [*FANOUT, *extra]}
    return found


def test_without_fanout_in_the_brief_no_fanout_check_is_emitted(niche):
    assert all(c["id"] != "fanout_coverage" for c in review.run_review(niche, PAGE_ID)["checks"])


def test_fanout_coverage_fails_below_threshold_and_ids_need_judgment(niche):
    setup_page(niche, brief_data=fanout_brief())
    result = review.run_review(niche, PAGE_ID)
    fan = check_of(result, "fanout_coverage")
    assert fan["status"] == "fail" and fan["score"] == 0.6 and len(fan["missing"]) == 2
    assert {"id": "fo4", "kind": "fanout", "label": "سؤال 4"} in result["needs_judgment"]
    assert check_of(result, "semantic_coverage")["status"] == "pass"  # fan-out is outside the ratio


def test_a_verified_judgment_covers_fanout_items_on_finalize(niche):
    setup_page(niche, brief_data=fanout_brief())
    review.run_review(niche, PAGE_ID)
    judge(niche, items=[{"id": "fo4", "covered": True, "evidence": QUOTE}])
    result = review.finalize_review(niche, PAGE_ID)
    fan = check_of(result, "fanout_coverage")
    assert fan["score"] == 0.8 and fan["status"] == "pass"
    assert "fo4" in result["judgments"]["accepted"]
    assert check_of(result, "semantic_coverage")["status"] == "pass"


def test_a_strict_format_emits_no_fanout_check_and_lists_no_fanout_ids(niche):
    setup_page(niche, brief_data=fanout_brief())
    _strict_format(niche, True)
    result = review.run_review(niche, PAGE_ID)
    assert "fanout_coverage" not in [c["id"] for c in result["checks"]]
    assert not [p for p in result["needs_judgment"] if p["kind"] == "fanout"]
