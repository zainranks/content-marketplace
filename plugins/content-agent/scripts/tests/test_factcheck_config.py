import copy

import pytest
from fc_support import QURAN_CORPUS, QURAN_FACT_CHECK, QURAN_NAMES, quran_niche, write_niche

from contentlib.errors import UserFixableError
from contentlib.factcheck import run_factcheck

DRAFT = "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ [الإخلاص: 1]"


def with_corpus(**changes):
    corpus = {**QURAN_FACT_CHECK["corpora"][0], **changes}
    return {"corpora": [{k: v for k, v in corpus.items() if v is not None}]}


def fails(tmp_path, fact_check, match, files=None):
    niche = write_niche(
        tmp_path, fact_check,
        files if files is not None else {"sources/quran.txt": QURAN_CORPUS, "sources/names.csv": QURAN_NAMES},
    )
    with pytest.raises(UserFixableError, match=match):
        run_factcheck(niche, DRAFT)


def test_valid_config_loads(tmp_path):
    assert run_factcheck(quran_niche(tmp_path, copy.deepcopy(QURAN_FACT_CHECK)), DRAFT) == []


def test_fact_check_must_be_a_mapping(tmp_path):
    fails(tmp_path, ["corpora"], "fact_check must be a mapping")


def test_corpora_must_be_a_list(tmp_path):
    fails(tmp_path, {"corpora": "quran"}, "fact_check.corpora must be a list")


def test_missing_corpus_file(tmp_path):
    fails(tmp_path, with_corpus(), r"fact_check\.corpora\[0\]\.file.*sources/quran\.txt", files={})


def test_missing_names_file(tmp_path):
    fails(tmp_path, with_corpus(), r"names_file.*names\.csv", files={"sources/quran.txt": QURAN_CORPUS})


@pytest.mark.parametrize("key", ["id", "file", "quote_pattern"])
def test_required_corpus_keys(tmp_path, key):
    fails(tmp_path, with_corpus(**{key: None}), rf"fact_check\.corpora\[0\]\.{key}")


def test_quote_pattern_that_does_not_compile(tmp_path):
    fails(tmp_path, with_corpus(quote_pattern="﴿(?P<text>[^﴾]+"), r"quote_pattern.*not a valid regex")


def test_quote_pattern_without_text_group(tmp_path):
    fails(tmp_path, with_corpus(quote_pattern="﴿([^﴾]+)﴾"), r"quote_pattern.*\(\?P<text>")


def test_citation_pattern_without_name_group(tmp_path):
    fails(tmp_path, with_corpus(citation_pattern="\\[(?P<ref>[0-9]+)\\]"), r"citation_pattern.*\(\?P<name>")


def test_citation_pattern_without_ref_group(tmp_path):
    fails(tmp_path, with_corpus(citation_pattern="\\[(?P<name>[^\\]]+)\\]"), r"citation_pattern.*\(\?P<ref>")


def test_citation_pattern_that_does_not_compile(tmp_path):
    fails(tmp_path, with_corpus(citation_pattern="[(?P<name>x"), r"citation_pattern.*not a valid regex")


def test_citation_pattern_needs_names_file(tmp_path):
    fails(tmp_path, with_corpus(names_file=None), r"citation_pattern.*names_file")


def test_require_citation_needs_citation_pattern(tmp_path):
    fails(tmp_path, with_corpus(citation_pattern=None, names_file=None), r"require_citation.*citation_pattern")


def test_names_file_needs_name_and_key_columns(tmp_path):
    fails(tmp_path, with_corpus(), r"names_file.*name,key",
          files={"sources/quran.txt": QURAN_CORPUS, "sources/names.csv": "surah,number\nالفاتحة,1\n"})


def test_duplicate_corpus_ids(tmp_path):
    corpus = QURAN_FACT_CHECK["corpora"][0]
    fails(tmp_path, {"corpora": [corpus, corpus]}, r"duplicate.*quran")
