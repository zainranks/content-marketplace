import pytest

from contentlib import quran_corpus
from contentlib.errors import UserFixableError

# Al-Ikhlas 112:4 as Quran.com sends it (shadda before the vowel, small waw, small high meem).
IKHLAS_4 = (
    "وَلَمْ يَكُن لَّهُۥ "
    "كُفُوًا أَحَدٌۢ"
)


def full_payload():
    """6236 verses in 114 suras, the shape of api.quran.com's verses/uthmani answer."""
    base, extra = divmod(quran_corpus.VERSE_COUNT, quran_corpus.SURA_COUNT)
    verses = [{"verse_key": f"{sura}:{aya}", "text_uthmani": f"t{sura}-{aya}"}
              for sura in range(1, quran_corpus.SURA_COUNT + 1)
              for aya in range(1, base + (2 if sura <= extra else 1))]
    for verse in verses:
        if verse["verse_key"] == "112:4":
            verse["text_uthmani"] = IKHLAS_4
    return {"verses": verses}


def test_corpus_lines_keep_the_text_byte_for_byte():
    text = quran_corpus.corpus_lines(full_payload())
    assert f"112|4|{IKHLAS_4}\n" in text
    body = [line for line in text.splitlines() if not line.startswith("#")]
    assert len(body) == quran_corpus.VERSE_COUNT
    assert text.startswith("# Quran.com text_uthmani")


def test_incomplete_answer_is_refused():
    payload = full_payload()
    payload["verses"] = payload["verses"][:-1]
    with pytest.raises(UserFixableError, match="expected 6236"):
        quran_corpus.corpus_lines(payload)


def test_unexpected_verse_is_refused():
    payload = full_payload()
    payload["verses"][0] = {"verse_key": "1:1", "text_uthmani": "a|b"}
    with pytest.raises(UserFixableError, match="unexpected verse"):
        quran_corpus.corpus_lines(payload)


def test_answer_without_verses_is_refused():
    with pytest.raises(UserFixableError, match="without a `verses` list"):
        quran_corpus.corpus_lines({"error": "busy"})


def test_write_corpus_writes_inside_the_niche(tmp_path):
    target = quran_corpus.write_corpus(tmp_path, payload=full_payload())
    assert target == (tmp_path / quran_corpus.DEFAULT_CORPUS_FILE).resolve()
    assert f"112|4|{IKHLAS_4}" in target.read_text(encoding="utf-8")


def test_write_corpus_refuses_a_path_outside_the_niche(tmp_path):
    with pytest.raises(UserFixableError, match="outside the niche folder"):
        quran_corpus.write_corpus(tmp_path / "niche", "../elsewhere.txt", payload=full_payload())
