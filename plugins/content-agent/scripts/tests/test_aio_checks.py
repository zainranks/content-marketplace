from review_fixtures import filler

from contentlib import aio_checks, mdparse
from contentlib.checkresult import FAIL, PASS, WARN
from contentlib.config import Thresholds

T = Thresholds()
SHORT = "Tajweed is the craft of reciting well. " * 3
LONG_LEAD = " ".join(["word"] * 70) + "."


def draft_of(body: str) -> mdparse.Draft:
    return mdparse.parse_draft(f"---\ntitle: T\n---\n# Title\n\n{body}")


def by_id(results: list[dict], check_id: str) -> dict:
    return next(r for r in results if r["id"] == check_id)


def sections(*leads: str, markers: tuple = ()) -> str:
    parts = []
    for i, lead in enumerate(leads):
        marker = f"<!-- section: {markers[i]} -->\n" if i < len(markers) and markers[i] else ""
        parts.append(f"{marker}## Heading {i}\n{lead}\n\nMore text.\n")
    return "\n".join(parts)


def lead(body: str) -> dict:
    return by_id(aio_checks.run(draft_of(body), "en", T), "lead_density")


def test_ids_returned():
    ids = [r["id"] for r in aio_checks.run(draft_of(sections(SHORT)), "en", T)]
    assert ids == ["lead_density", "sentence_length", "fact_density", "structure"]


def test_lead_density_fails_when_fewer_than_80_percent_of_h2_open_short():
    result = lead(sections(SHORT, SHORT, SHORT, LONG_LEAD, LONG_LEAD))
    assert result["status"] == FAIL and result["score"] == 0.6
    assert "Heading 3" in " ".join(result["details"]) and "Heading 4" in " ".join(result["details"])
    assert "Heading 0" not in " ".join(result["details"])


def test_lead_density_passes_at_threshold():
    assert lead(sections(SHORT, SHORT, SHORT, SHORT, LONG_LEAD))["status"] == PASS


def test_lead_density_ignores_cta_conclusion_faq_sections():
    body = sections(SHORT, LONG_LEAD, LONG_LEAD, LONG_LEAD, LONG_LEAD,
                    markers=("", "hard_cta", "conclusion", "faq", "sources"))
    assert lead(body)["status"] == PASS


def test_lead_density_passes_with_no_eligible_h2():
    assert lead(sections(LONG_LEAD, markers=("faq",)))["status"] == PASS
    assert lead("")["status"] == PASS


def test_lead_density_skips_a_bold_label_to_find_the_first_paragraph():
    body = f"## H\n**Key points**\n\n{SHORT}\n"
    assert lead(body)["status"] == PASS


def results_for(text: str, lang: str = "en") -> list[dict]:
    return aio_checks.run(draft_of(f"## H\n{text}\n"), lang, T)


def sentences(words: int, count: int) -> str:
    return " ".join(" ".join(["word"] * words) + "." for _ in range(count))


def test_sentence_length_warns_over_the_english_limit_and_lists_the_longest():
    result = by_id(results_for(sentences(22, 3)), "sentence_length")
    assert result["status"] == WARN and result["details"]


def test_sentence_length_uses_arabic_limit_for_ar():
    text = sentences(22, 3)
    assert by_id(results_for(text, "en"), "sentence_length")["status"] == WARN
    assert by_id(results_for(text, "ar"), "sentence_length")["status"] == PASS
    assert by_id(results_for(sentences(27, 3), "ar"), "sentence_length")["status"] == WARN


def test_sentence_length_splits_on_arabic_marks():
    assert by_id(results_for("جملة قصيرة؟ وأخرى قصيرة۔ وثالثة.", "ar"), "sentence_length")["status"] == PASS


def test_sentence_length_lists_at_most_five_truncated_sentences():
    details = by_id(results_for(sentences(60, 8)), "sentence_length")["details"]
    assert len(details) <= 5 + 1 and all(len(d) < 200 for d in details[-5:])


def test_fact_density_warns_below_threshold():
    result = by_id(results_for(filler(100)), "fact_density")
    assert result["status"] == WARN and result["score"] == 0.0


def test_fact_density_counts_digits_and_english_names():
    text = "The rule appeared in 1998. Then Ibn Al Jazari wrote more " + " ".join(["plain"] * 90) + "."
    result = by_id(results_for(text), "fact_density")
    assert result["status"] == PASS and result["score"] > 0.005


def test_sentence_initial_capitals_are_not_names():
    text = "Good Morning everyone " + " ".join(["plain"] * 100) + "."
    assert by_id(results_for(text), "fact_density")["score"] == 0.0


def test_capitalised_names_are_not_facts_in_arabic():
    assert by_id(results_for("نص Ibn Al Jazari " + filler(100), "ar"), "fact_density")["score"] == 0.0


def test_structure_warns_without_list_or_table():
    assert by_id(results_for("plain text only."), "structure")["status"] == WARN


def test_structure_passes_with_list_or_table():
    assert by_id(results_for("a\n\n- one\n- two"), "structure")["status"] == PASS
    assert by_id(results_for("a\n\n| x | y |\n|---|---|\n| 1 | 2 |"), "structure")["status"] == PASS
