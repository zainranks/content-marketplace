"""The scripted pre-check (failures no judgment can change) and the copy of the judged draft."""
import pytest
from review_fixtures import DRAFT, PAGE_ID, make_niche, setup_page
from test_review import judge

from contentlib import factcheck, review
from contentlib.checkresult import FAIL, NEEDS_JUDGMENT, PASS, WARN
from contentlib.store import content_digest


@pytest.fixture(autouse=True)
def quiet_factcheck(monkeypatch):
    monkeypatch.setattr(factcheck, "run_factcheck", lambda niche, text: [])


@pytest.fixture()
def niche(tmp_path):
    found = make_niche(tmp_path)
    setup_page(found)
    return found


def check(check_id: str, status: str, missing: tuple = (), details: tuple = ()) -> dict:
    return {"id": check_id, "label": check_id, "status": status, "score": 0, "threshold": 0,
            "missing": list(missing), "details": list(details)}


def test_a_failure_the_judgments_cannot_change_is_scripted():
    checks = [check("internal_links", FAIL, missing=("no link to tafsir",)), check("length", WARN),
              check("meta", PASS)]
    assert review.scripted_failures(checks) == [
        {"id": "internal_links", "label": "internal_links", "items": ["no link to tafsir"]},
    ]


def test_checks_the_judgments_decide_are_never_scripted():
    judged = ["semantic_coverage", "paa_questions", "fanout_coverage", "niche_rules", "information_gain",
              "standards_judgment"]
    checks = [check(check_id, FAIL, missing=("x",)) for check_id in judged]
    checks.append(check("niche_rules", NEEDS_JUDGMENT))
    assert review.scripted_failures(checks) == []


def test_a_scripted_fact_check_failure_counts_because_finalize_keeps_it():
    checks = [check("fact_check", FAIL, missing=("quote does not match the corpus",))]
    assert [item["id"] for item in review.scripted_failures(checks)] == ["fact_check"]


def test_details_stand_in_when_a_failure_lists_nothing_missing():
    checks = [check("standards_style", FAIL, details=("a sentence of 40 words",))]
    assert review.scripted_failures(checks)[0]["items"] == ["a sentence of 40 words"]


def test_run_reports_no_scripted_failure_for_a_clean_draft(niche):
    assert review.run_review(niche, PAGE_ID)["scripted_failures"] == []


def test_run_reports_a_missing_internal_link_before_any_agent_runs(tmp_path):
    niche = make_niche(tmp_path)
    setup_page(niche, draft=DRAFT.replace("[تفسير سورة الملك](page:tafsir-surah-al-mulk)", "تفسير سورة الملك"))
    result = review.run_review(niche, PAGE_ID)
    assert "internal_links" in [item["id"] for item in result["scripted_failures"]]


def test_finalize_keeps_a_copy_of_the_judged_draft(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche)
    review.finalize_review(niche, PAGE_ID)
    assert niche.paths.reviewed_draft(PAGE_ID).read_text(encoding="utf-8") == DRAFT


def test_a_finalized_round_records_the_brief_and_niche_it_was_judged_against(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche)
    entry = review.finalize_review(niche, PAGE_ID)["history"][-1]
    assert entry["brief_sha256"] == content_digest(niche.paths.brief_json(PAGE_ID))
    assert entry["niche_sha256"] == content_digest(niche.paths.niche_file)


def test_a_colloquial_arabic_word_is_a_scripted_failure(tmp_path):
    niche = make_niche(tmp_path)
    setup_page(niche, draft=DRAFT.replace("وتسمى أيضا سورة تبارك.", "وتسمى أيضا سورة تبارك عشان كده."))
    result = review.run_review(niche, PAGE_ID)
    register = next(item for item in result["scripted_failures"] if item["id"] == "arabic_register")
    assert any("«عشان»" in line for line in register["items"]) and any("«كده»" in line for line in register["items"])
