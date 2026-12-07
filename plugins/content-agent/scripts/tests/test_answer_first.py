from review_fixtures import filler

from contentlib import mdparse
from contentlib.answer_first import ANSWER_MAX_WORDS, ANSWER_MIN_WORDS, check
from contentlib.checkresult import FAIL, PASS

BRIEF = {"main_keyword": "what is tajweed"}
AFTER = "## Types\nbody text here\n"


def run(intro: str, brief: dict = BRIEF) -> dict:
    return check(mdparse.parse_draft(f"---\ntitle: T\n---\n# Title\n\n{intro}\n\n{AFTER}"), brief)


def reasons(result: dict) -> str:
    return " ".join(result["details"])


def test_constants_match_the_contract():
    assert (ANSWER_MIN_WORDS, ANSWER_MAX_WORDS) == (25, 90)


def test_passes_when_first_intro_paragraph_answers_with_keyword():
    take_away = "**What you'll learn**\n- a\n- b\n- c"
    answer = f"Tajweed is the set of rules, what is tajweed: {' '.join(['word'] * 38)}."
    assert run(f"{answer}\n\n{take_away}")["status"] == PASS


def test_fails_when_intro_opens_with_a_question_hook():
    intro = f"Ever wondered why reciters sound so beautiful?\n\nTajweed is what is tajweed {filler(40)}"
    result = run(intro)
    assert result["status"] == FAIL and "سؤال" in reasons(result)


def test_interrogative_opening_without_a_mark_is_a_question():
    result = run(f"How does tajweed what is tajweed work {filler(40)}")
    assert result["status"] == FAIL and "سؤال" in reasons(result)


def test_fails_when_first_paragraph_is_too_short():
    result = run("Tajweed is what is tajweed.")
    assert result["status"] == FAIL and str(ANSWER_MIN_WORDS) in reasons(result)


def test_fails_when_first_paragraph_is_too_long():
    result = run(f"what is tajweed {filler(ANSWER_MAX_WORDS)}")
    assert result["status"] == FAIL and str(ANSWER_MAX_WORDS) in reasons(result)


def test_fails_without_the_keyword():
    result = run(f"Reciting beautifully follows clear rules {filler(40)}")
    assert result["status"] == FAIL and "what is tajweed" in reasons(result)


def test_every_failure_is_reported():
    result = run("Why?")
    assert len(result["details"]) >= 2


def test_take_away_label_and_list_are_not_the_answer_paragraph():
    intro = "**What you'll learn**\n- a\n- b\n- c\n\nSomething short."
    result = run(intro)
    assert result["status"] == FAIL and str(ANSWER_MIN_WORDS) in reasons(result)


def test_label_first_then_answer_paragraph_is_skipped_to_the_hook_after_the_list():
    intro = f"**Take away**\n- what is tajweed {filler(40)}\n- b\n- c\n\nShort hook."
    assert run(intro)["status"] == FAIL


def test_arabic_keyword_matches_normalized_forms():
    answer = "أحكام التجويد هي القواعد التي تضبط نطق حروف القرآن، وهذا ما يجيب عن " + filler(30)
    assert run(answer, {"main_keyword": "احكام التجويد"})["status"] == PASS
    ta_marbuta = "هذه الفكرة هي مدرسة القراءة، " + filler(30)
    assert run(ta_marbuta, {"main_keyword": "مدرسه القراءه"})["status"] == PASS


def test_a_draft_without_an_intro_fails():
    result = check(mdparse.parse_draft("---\ntitle: T\n---\n# T\n\n## Only section\ntext\n"), BRIEF)
    assert result["status"] == FAIL


def test_an_answer_paragraph_that_ends_with_a_question_passes():
    answer = f"Tajweed is the set of rules, what is tajweed {filler(35)}. Want to know more?"
    assert run(answer)["status"] == PASS
