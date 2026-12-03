import pytest
from fc_support import (
    ENGLISH_CORPUS,
    ENGLISH_FACT_CHECK,
    ENGLISH_NAMES,
    QURAN_CORPUS,
    QURAN_FACT_CHECK,
    quran_niche,
    write_niche,
)

from contentlib.errors import UserFixableError
from contentlib.factcheck import run_factcheck


def kinds(issues):
    return [i["kind"] for i in issues]


@pytest.fixture
def niche(tmp_path):
    return quran_niche(tmp_path)


def test_empty_config_gives_no_issues(tmp_path):
    assert run_factcheck(write_niche(tmp_path, {}), "﴿أي شيء﴾") == []


def test_correct_quote_and_citation_passes_with_diacritics(niche):
    draft = "قال تعالى: ﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ [الإخلاص: 1]"
    assert run_factcheck(niche, draft) == []


def test_quote_spanning_two_consecutive_verses_with_marks_and_digits(niche):
    draft = "﴿قُلْ هُوَ اللَّهُ أَحَدٌ ۝ اللَّهُ الصَّمَدُ ۝﴾ [سورة الإخلاص: ١-٢]"
    assert run_factcheck(niche, draft) == []


def test_span_cited_with_a_list_of_verses(niche):
    draft = "﴿لَمْ يَلِدْ وَلَمْ يُولَدْ ٣ وَلَمْ يَكُنْ لَهُ كُفُوًا أَحَدٌ﴾ [الإخلاص: ٣، ٤]"
    assert run_factcheck(niche, draft) == []


def test_quote_does_not_span_units_of_different_keys(niche):
    draft = "﴿الرَّحِيمِ قُلْ هُوَ﴾ [الفاتحة: 3]"
    assert kinds(run_factcheck(niche, draft)) == ["misquote"]


def test_wrong_word_is_a_misquote_with_closest_verse_as_suggestion(niche):
    draft = "﴿قُلْ هُوَ اللَّهُ واحِدٌ﴾ [الإخلاص: 1]"
    [issue] = run_factcheck(niche, draft)
    assert issue["kind"] == "misquote"
    assert issue["id"] == "quran"
    assert issue["severity"] == "error"
    assert issue["suggestion"] == "112:1 قل هو الله احد"
    assert "واحِدٌ" in issue["quote"]


def test_misquote_without_close_unit_has_empty_suggestion(niche):
    [issue] = run_factcheck(niche, "﴿كلام لا علاقة له بالمصحف﴾ [الإخلاص: 1]")
    assert issue["kind"] == "misquote"
    assert issue["suggestion"] == ""


def test_correct_quote_cited_to_wrong_verse(niche):
    [issue] = run_factcheck(niche, "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ [الإخلاص: 2]")
    assert issue["kind"] == "wrong_citation"
    assert issue["severity"] == "error"
    assert issue["suggestion"] == "الإخلاص: 1"


def test_unknown_surah_name_is_a_wrong_citation(niche):
    [issue] = run_factcheck(niche, "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ [البقرة: 1]")
    assert issue["kind"] == "wrong_citation"
    assert "البقرة" in issue["message"]
    assert issue["suggestion"] == "الإخلاص: 1"


def test_citation_to_another_surah_is_wrong(niche):
    [issue] = run_factcheck(niche, "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ [الفاتحة: 1]")
    assert issue["kind"] == "wrong_citation"


def test_missing_citation_suggests_where_it_is(niche):
    [issue] = run_factcheck(niche, "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾")
    assert issue["kind"] == "missing_citation"
    assert issue["suggestion"] == "الإخلاص: 1"


def test_missing_citation_is_fine_when_not_required(tmp_path):
    corpus = {**QURAN_FACT_CHECK["corpora"][0], "require_citation": False}
    niche = quran_niche(tmp_path, {"corpora": [corpus]})
    assert run_factcheck(niche, "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾") == []


def test_citation_beyond_the_window_does_not_count(niche):
    draft = "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ " + "كلمة " * 40 + "[الإخلاص: 1]"
    assert kinds(run_factcheck(niche, draft)) == ["missing_citation"]


def test_citation_in_the_next_paragraph_does_not_count(niche):
    draft = "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾\n\n[الإخلاص: 1]"
    assert kinds(run_factcheck(niche, draft)) == ["missing_citation"]


def test_citation_after_next_quote_belongs_to_the_next_quote(niche):
    draft = "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ ثم ﴿اللَّهُ الصَّمَدُ﴾ [الإخلاص: 2]"
    [issue] = run_factcheck(niche, draft)
    assert issue["kind"] == "missing_citation"
    assert "أَحَدٌ" in issue["quote"]


@pytest.mark.parametrize("ref", ["١", "1", "١-٤", "1–4", "٣، ١"])
def test_arabic_indic_digits_ranges_and_lists_in_references(niche, ref):
    assert run_factcheck(niche, f"﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ [الإخلاص: {ref}]") == []


def test_quote_in_two_places_is_accepted_for_either_citation(niche):
    quote = "﴿بِسْمِ اللَّهِ الرَّحْمَنِ الرَّحِيمِ﴾"
    assert run_factcheck(niche, f"{quote} [الفاتحة: 1]") == []
    assert run_factcheck(niche, f"{quote} [النمل: 30]") == []
    [issue] = run_factcheck(niche, f"{quote} [الإخلاص: 1]")
    assert issue["kind"] == "wrong_citation"
    assert "الفاتحة: 1" in issue["suggestion"] and "النمل: 30" in issue["suggestion"]


def test_repeated_verse_inside_one_surah_keeps_every_location(niche):
    quote = "﴿فَبِأَيِّ آلَاءِ رَبِّكُمَا تُكَذِّبَانِ﴾"
    assert run_factcheck(niche, f"{quote} [الرحمن: 16]") == []
    assert run_factcheck(niche, f"{quote} [الرحمن: 13]") == []
    assert kinds(run_factcheck(niche, f"{quote} [الرحمن: 14]")) == ["wrong_citation"]


def test_several_quotes_report_each_problem_in_order(niche):
    draft = "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ [الإخلاص: 1]\n\n﴿اللَّهُ الصَّمَدُ﴾ [الإخلاص: 4]\n\n﴿كلام ملفق﴾ [الإخلاص: 1]"
    assert kinds(run_factcheck(niche, draft)) == ["wrong_citation", "misquote"]


def test_quotes_inside_fenced_code_are_ignored(niche):
    draft = "نص\n\n```\n﴿كلام ملفق﴾\n```\n"
    assert run_factcheck(niche, draft) == []


def test_issue_shape(niche):
    [issue] = run_factcheck(niche, "﴿كلام ملفق﴾")
    assert set(issue) == {"id", "severity", "kind", "message", "quote", "suggestion"}


def test_generic_english_corpus(tmp_path):
    niche = write_niche(
        tmp_path, ENGLISH_FACT_CHECK,
        {"sources/poems.txt": ENGLISH_CORPUS, "sources/names.csv": ENGLISH_NAMES},
    )
    assert run_factcheck(niche, 'He wrote "Shall I compare thee, to a SUMMER day?" (Ode 1)') == []
    [wrong] = run_factcheck(niche, 'He wrote "Shall I compare thee to a winter day" (Ode 1)')
    assert (wrong["kind"], wrong["suggestion"]) == ("misquote", "ode:1 Shall I compare thee to a summer day")
    [cited] = run_factcheck(niche, 'He wrote "Thou art more lovely and more temperate" (Ode 1)')
    assert cited["kind"] == "wrong_citation"
    [missing] = run_factcheck(niche, 'He wrote "Thou art more lovely and more temperate"')
    assert (missing["kind"], missing["suggestion"]) == ("missing_citation", "Ode: 2")


def test_corpus_without_citation_pattern_only_verifies(tmp_path):
    quote_pattern = ENGLISH_FACT_CHECK["corpora"][0]["quote_pattern"]
    corpus = {"id": "poems", "file": "sources/poems.txt", "quote_pattern": quote_pattern}
    niche = write_niche(tmp_path, {"corpora": [corpus]}, {"sources/poems.txt": ENGLISH_CORPUS})
    assert run_factcheck(niche, '"Shall I compare thee to a summer day"') == []
    assert kinds(run_factcheck(niche, '"nothing like it"')) == ["misquote"]


def test_corpus_is_reloaded_when_the_file_changes(niche):
    draft = "﴿جملة جديدة﴾ [الإخلاص: 1]"
    assert kinds(run_factcheck(niche, draft)) == ["misquote"]
    path = niche.root / "sources" / "quran.txt"
    stat = path.stat()
    path.write_text(QURAN_CORPUS + "112|5|جملة جديدة\n", encoding="utf-8")
    import os
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
    assert kinds(run_factcheck(niche, draft)) == ["wrong_citation"]


@pytest.mark.parametrize("line", ["112|x|نص", "112|1", "|1|نص", "112|1|", "112|1.5|نص"])
def test_malformed_corpus_line_names_file_and_line(tmp_path, line):
    niche = quran_niche(tmp_path)
    (niche.root / "sources" / "quran.txt").write_text(f"112|1|نص\n\n# comment\n{line}\n", encoding="utf-8")
    with pytest.raises(UserFixableError, match=r"quran\.txt.*line 4"):
        run_factcheck(niche, "نص")
