from review_fixtures import BRIEF, DRAFT, brief

from contentlib import mdparse, semantic
from contentlib.config import Thresholds

THRESHOLDS = Thresholds()


def parsed(text: str = DRAFT) -> mdparse.Draft:
    return mdparse.parse_draft(text)


def test_full_coverage_passes_with_no_judgment_needed():
    check, pending = semantic.semantic_coverage(parsed(), BRIEF, THRESHOLDS)
    assert check["id"] == "semantic_coverage"
    assert check["label"] == "Semantic Coverage"
    assert (check["status"], check["score"], check["threshold"]) == ("pass", 1.0, 0.85)
    assert check["missing"] == [] and pending == []


def test_unmatched_subtopic_fails_and_goes_to_judgment():
    text = DRAFT.replace("قراءتها قبل النوم", "قراءتها في المساء")
    check, pending = semantic.semantic_coverage(parsed(text), BRIEF, THRESHOLDS)
    assert check["status"] == "fail"
    assert check["score"] == round(5 / 6, 4)
    assert check["missing"] == ["st3: وقت القراءة"]
    assert pending == [{"id": "st3", "kind": "subtopic", "label": "وقت القراءة"}]


def test_entities_are_script_only_and_never_sent_to_judgment():
    text = DRAFT.replace("تبارك", "الملك")
    check, pending = semantic.semantic_coverage(parsed(text), BRIEF, THRESHOLDS)
    assert "en1: تبارك" in check["missing"]
    assert all(item["kind"] != "entity" for item in pending)


def test_unmatched_question_goes_to_judgment_with_its_text():
    text = DRAFT.replace("كم عدد آيات سورة الملك؟", "كم آية فيها؟")
    _, pending = semantic.semantic_coverage(parsed(text), BRIEF, THRESHOLDS)
    assert {"id": "q2", "kind": "question", "label": "كم عدد آيات سورة الملك؟"} in pending


def test_accepted_judgments_count_for_subtopics_and_questions_only():
    text = DRAFT.replace("قراءتها قبل النوم", "قراءتها في المساء").replace("تبارك", "الملك")
    check, _ = semantic.semantic_coverage(parsed(text), BRIEF, THRESHOLDS, accepted=frozenset({"st3", "en1"}))
    assert check["missing"] == ["en1: تبارك"]  # st3 accepted, en1 ignored


def test_threshold_comes_from_the_niche():
    text = DRAFT.replace("قراءتها قبل النوم", "قراءتها في المساء")
    strict = Thresholds.from_mapping({"semantic_coverage": 0.9})
    lenient = Thresholds.from_mapping({"semantic_coverage": 0.8})
    assert semantic.semantic_coverage(parsed(text), BRIEF, strict)[0]["status"] == "fail"
    assert semantic.semantic_coverage(parsed(text), BRIEF, lenient)[0]["status"] == "pass"


def test_arabic_matching_survives_article_prepositions_and_diacritics():
    custom = brief(must_cover={
        "subtopics": [{"id": "st1", "label": "الصلاة", "terms": ["الصلاة"]},
                      {"id": "st2", "label": "القبر", "terms": ["عذاب القبر"]}],
        "entities": [], "questions": [],
    })
    text = DRAFT + "\n\nنقرأها للصلاة وهي تحمي مِنْ عَذَابِ الْقَبْرِ\n"
    check, _ = semantic.semantic_coverage(parsed(text), custom, THRESHOLDS)
    assert check["status"] == "pass"


def test_arabic_indic_digits_match_western_digits():
    custom = brief(must_cover={
        "subtopics": [{"id": "st1", "label": "عدد الآيات", "terms": ["٣٠ آية"]}], "entities": [], "questions": [],
    })
    check, _ = semantic.semantic_coverage(parsed(DRAFT + "\n\nعدد آياتها 30 آية فقط\n"), custom, THRESHOLDS)
    assert check["status"] == "pass"


def test_label_is_used_when_there_are_no_terms():
    custom = brief(must_cover={
        "subtopics": [{"id": "st1", "label": "نزول السورة"}], "entities": [], "questions": [],
    })
    assert semantic.semantic_coverage(parsed(), custom, THRESHOLDS)[0]["status"] == "pass"


def test_empty_must_cover_passes():
    check, pending = semantic.semantic_coverage(parsed(), brief(must_cover={}), THRESHOLDS)
    assert (check["status"], check["score"], pending) == ("pass", 1.0, [])


def test_paa_requires_every_question_in_the_draft():
    assert semantic.paa_questions(parsed(), BRIEF)["status"] == "pass"
    text = DRAFT.replace("كم عدد آيات سورة الملك؟", "كم آية فيها؟")
    check = semantic.paa_questions(parsed(text), BRIEF)
    assert (check["status"], check["score"], check["threshold"]) == ("fail", 0.5, 1.0)
    assert check["missing"] == ["q2: كم عدد آيات سورة الملك؟"]
    assert check["label"] == "أسئلة PAA المختارة"


def test_paa_accepts_a_verified_judgment_and_passes_without_questions():
    text = DRAFT.replace("كم عدد آيات سورة الملك؟", "كم آية فيها؟")
    assert semantic.paa_questions(parsed(text), BRIEF, accepted=frozenset({"q2"}))["status"] == "pass"
    assert semantic.paa_questions(parsed(), brief(must_cover={}))["status"] == "pass"


def test_coverage_report_for_the_score_command():
    text = DRAFT.replace("قراءتها قبل النوم", "قراءتها في المساء")
    report = semantic.coverage_report(parsed(text), BRIEF, THRESHOLDS)
    assert report["covered"] == 5 and report["total"] == 6
    assert report["needs_judgment"][0]["id"] == "st3"
    assert report["status"] == "fail" and report["threshold"] == 0.85
