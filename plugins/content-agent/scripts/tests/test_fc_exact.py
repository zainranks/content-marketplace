"""`exact: true` on a corpus: a quote must match it character for character, tashkeel and marks included.
The corpus lines are the Quran.com Uthmani text (api.quran.com, text_uthmani), written as escapes so that
no editor or tool can reorder or drop a mark."""
import unicodedata

import pytest
from fc_support import write_niche

from contentlib.errors import UserFixableError
from contentlib.factcheck import run_factcheck

CORPUS = "# key|unit|text\n" + (
    "1|2|\u0671\u0644\u0652\u062d\u064e\u0645\u0652\u062f\u064f \u0644\u0650\u0644\u0651\u064e\u0647"
    "\u0650 \u0631\u064e\u0628\u0651\u0650 \u0671\u0644\u0652\u0639\u064e\u0640\u0670\u0644\u064e"
    "\u0645\u0650\u064a\u0646\u064e\n112|1|\u0642\u064f\u0644\u0652 \u0647\u064f\u0648\u064e \u0671"
    "\u0644\u0644\u0651\u064e\u0647\u064f \u0623\u064e\u062d\u064e\u062f\u064c\n112|2|\u0671\u0644"
    "\u0644\u0651\u064e\u0647\u064f \u0671\u0644\u0635\u0651\u064e\u0645\u064e\u062f\u064f\n112|3|"
    "\u0644\u064e\u0645\u0652 \u064a\u064e\u0644\u0650\u062f\u0652 \u0648\u064e\u0644\u064e\u0645"
    "\u0652 \u064a\u064f\u0648\u0644\u064e\u062f\u0652\n112|4|\u0648\u064e\u0644\u064e\u0645\u0652 "
    "\u064a\u064e\u0643\u064f\u0646 \u0644\u0651\u064e\u0647\u064f\u06e5 \u0643\u064f\u0641\u064f"
    "\u0648\u064b\u0627 \u0623\u064e\u062d\u064e\u062f\u064c\u06e2\n2|127|\u0648\u064e\u0625\u0650"
    "\u0630\u0652 \u064a\u064e\u0631\u0652\u0641\u064e\u0639\u064f \u0625\u0650\u0628\u0652\u0631"
    "\u064e\u0670\u0647\u0650\u0640\u06e7\u0645\u064f \u0671\u0644\u0652\u0642\u064e\u0648\u064e"
    "\u0627\u0639\u0650\u062f\u064e \u0645\u0650\u0646\u064e \u0671\u0644\u0652\u0628\u064e\u064a"
    "\u0652\u062a\u0650 \u0648\u064e\u0625\u0650\u0633\u0652\u0645\u064e\u0640\u0670\u0639\u0650"
    "\u064a\u0644\u064f \u0631\u064e\u0628\u0651\u064e\u0646\u064e\u0627 \u062a\u064e\u0642\u064e"
    "\u0628\u0651\u064e\u0644\u0652 \u0645\u0650\u0646\u0651\u064e\u0627\u0653 \u06d6 \u0625\u0650"
    "\u0646\u0651\u064e\u0643\u064e \u0623\u064e\u0646\u062a\u064e \u0671\u0644\u0633\u0651\u064e"
    "\u0645\u0650\u064a\u0639\u064f \u0671\u0644\u0652\u0639\u064e\u0644\u0650\u064a\u0645\u064f\n"
)
NAMES = "name,key\nAl-Fatihah,1\nAl-Ikhlas,112\nAl-Baqarah,2\n"
FACT_CHECK = {
    "corpora": [{
        "id": "quran",
        "file": "sources/quran.txt",
        "quote_pattern": "\ufd3f(?P<text>[^\ufd3e]+)\ufd3e",
        "citation_pattern": "\\((?:Quran)\\s+(?P<name>\\d{1,3}):(?P<ref>[0-9\\-]+)\\)",
        "names_file": "sources/names.csv",
        "require_citation": True,
        "exact": True,
    }],
}
NAMES_BY_NUMBER = "name,key\n1,1\n112,112\n2,2\n"
FATIHA_2 = (
    "\u0671\u0644\u0652\u062d\u064e\u0645\u0652\u062f\u064f \u0644\u0650\u0644\u0651\u064e\u0647"
    "\u0650 \u0631\u064e\u0628\u0651\u0650 \u0671\u0644\u0652\u0639\u064e\u0640\u0670\u0644\u064e"
    "\u0645\u0650\u064a\u0646\u064e"
)
IKHLAS_1 = (
    "\u0642\u064f\u0644\u0652 \u0647\u064f\u0648\u064e \u0671\u0644\u0644\u0651\u064e\u0647\u064f "
    "\u0623\u064e\u062d\u064e\u062f\u064c"
)
IKHLAS_4 = (
    "\u0648\u064e\u0644\u064e\u0645\u0652 \u064a\u064e\u0643\u064f\u0646 \u0644\u0651\u064e\u0647"
    "\u064f\u06e5 \u0643\u064f\u0641\u064f\u0648\u064b\u0627 \u0623\u064e\u062d\u064e\u062f\u064c"
    "\u06e2"
)
BAQARAH_127 = (
    "\u0648\u064e\u0625\u0650\u0630\u0652 \u064a\u064e\u0631\u0652\u0641\u064e\u0639\u064f \u0625"
    "\u0650\u0628\u0652\u0631\u064e\u0670\u0647\u0650\u0640\u06e7\u0645\u064f \u0671\u0644\u0652"
    "\u0642\u064e\u0648\u064e\u0627\u0639\u0650\u062f\u064e \u0645\u0650\u0646\u064e \u0671\u0644"
    "\u0652\u0628\u064e\u064a\u0652\u062a\u0650 \u0648\u064e\u0625\u0650\u0633\u0652\u0645\u064e"
    "\u0640\u0670\u0639\u0650\u064a\u0644\u064f \u0631\u064e\u0628\u0651\u064e\u0646\u064e\u0627 "
    "\u062a\u064e\u0642\u064e\u0628\u0651\u064e\u0644\u0652 \u0645\u0650\u0646\u0651\u064e\u0627"
    "\u0653 \u06d6 \u0625\u0650\u0646\u0651\u064e\u0643\u064e \u0623\u064e\u0646\u062a\u064e \u0671"
    "\u0644\u0633\u0651\u064e\u0645\u0650\u064a\u0639\u064f \u0671\u0644\u0652\u0639\u064e\u0644"
    "\u0650\u064a\u0645\u064f"
)
PART_127 = BAQARAH_127[BAQARAH_127.index("\u0631\u064e\u0628\u0651\u064e\u0646\u064e\u0627"):]
PLAIN_IKHLAS_1 = "\u0642\u0644 \u0647\u0648 \u0627\u0644\u0644\u0647 \u0623\u062d\u062f"


def niche_for(tmp_path, exact=True):
    fact_check = {"corpora": [{**FACT_CHECK["corpora"][0], "exact": exact}]}
    files = {"sources/quran.txt": CORPUS, "sources/names.csv": NAMES_BY_NUMBER}
    return write_niche(tmp_path, fact_check, files)


def quote(text, ref):
    return f"\ufd3f{text}\ufd3e (Quran {ref})"


def test_exact_copy_passes(tmp_path):
    assert run_factcheck(niche_for(tmp_path), quote(IKHLAS_4, "112:4")) == []


def test_contiguous_part_of_a_verse_with_its_pause_mark_passes(tmp_path):
    assert "\u06d6" in PART_127
    assert run_factcheck(niche_for(tmp_path), quote(PART_127, "2:127")) == []


def test_canonically_equivalent_mark_order_passes(tmp_path):
    reordered = unicodedata.normalize("NFC", IKHLAS_4)
    assert reordered != IKHLAS_4  # the Quran.com text puts shadda before the vowel; NFC swaps them
    assert run_factcheck(niche_for(tmp_path), quote(reordered, "112:4")) == []


def test_quote_without_tashkeel_is_an_error_that_suggests_the_exact_text(tmp_path):
    [issue] = run_factcheck(niche_for(tmp_path), quote(PLAIN_IKHLAS_1, "112:1"))
    assert issue["kind"] in ("inexact_quote", "misquote")
    assert issue["severity"] == "error"
    assert IKHLAS_1 in issue["suggestion"]


def test_dropped_pause_mark_is_an_inexact_quote(tmp_path):
    without_mark = " ".join(w for w in PART_127.split() if w != "\u06d6")
    [issue] = run_factcheck(niche_for(tmp_path), quote(without_mark, "2:127"))
    assert issue["kind"] == "inexact_quote"
    assert issue["suggestion"] == "2:127 " + BAQARAH_127


def test_dropped_tatweel_is_an_inexact_quote(tmp_path):
    assert "\u0640" in FATIHA_2
    [issue] = run_factcheck(niche_for(tmp_path), quote(FATIHA_2.replace("\u0640", ""), "1:2"))
    assert issue["kind"] == "inexact_quote"


def test_without_exact_the_same_quote_passes(tmp_path):
    without_mark = " ".join(w for w in PART_127.split() if w != "\u06d6")
    assert run_factcheck(niche_for(tmp_path, exact=False), quote(without_mark, "2:127")) == []


def test_exact_must_be_a_boolean(tmp_path):
    with pytest.raises(UserFixableError, match="exact must be true or false"):
        run_factcheck(niche_for(tmp_path, exact="yes"), quote(IKHLAS_4, "112:4"))
