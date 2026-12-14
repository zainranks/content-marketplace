"""The Quran corpus a niche quotes from: the Quran.com Uthmani text with full tashkeel.

Quran.com's API returns every verse as `verse_key` ("2:255") and `text_uthmani`. The corpus file keeps that
text byte for byte, one verse per line as `sura|aya|text`, so that a quote copied from it matches Quran.com
character for character and the fact check (with `exact: true`) can hold a draft to it.
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

from contentlib.errors import UserFixableError
from contentlib.store import write_text

QURAN_COM_UTHMANI_URL = "https://api.quran.com/api/v4/quran/verses/uthmani"
DEFAULT_CORPUS_FILE = "sources/quran-uthmani-qurancom.txt"
VERSE_COUNT = 6236
SURA_COUNT = 114
USER_AGENT = "content-agent/1.0 (Quran corpus)"
TIMEOUT_SECONDS = 60
HEADER = (
    "# Quran.com text_uthmani ({url}), {count} verses.\n"
    "# Format: sura|aya|text. Copy verses character for character: diacritics, pause marks and tatweel included.\n"
)


def corpus_lines(payload: dict) -> str:
    """The corpus file text for Quran.com's `verses/uthmani` response. Refuses an incomplete answer."""
    verses = payload.get("verses") if isinstance(payload, dict) else None
    if not isinstance(verses, list):
        raise UserFixableError("Quran.com answered without a `verses` list; try again later")
    lines, seen = [], set()
    for verse in verses:
        key, text = str(verse.get("verse_key", "")), str(verse.get("text_uthmani", "")).strip()
        sura, _, aya = key.partition(":")
        if not (sura.isdigit() and aya.isdigit()) or not text or "|" in text or "\n" in text:
            raise UserFixableError(f"Quran.com returned an unexpected verse {key!r}; nothing was written")
        seen.add((int(sura), int(aya)))
        lines.append(f"{int(sura)}|{int(aya)}|{text}")
    suras = {sura for sura, _ in seen}
    if len(seen) != VERSE_COUNT or len(lines) != VERSE_COUNT or len(suras) != SURA_COUNT:
        raise UserFixableError(
            f"Quran.com returned {len(seen)} verses in {len(suras)} suras, expected {VERSE_COUNT} in {SURA_COUNT}; "
            "nothing was written"
        )
    return HEADER.format(url=QURAN_COM_UTHMANI_URL, count=VERSE_COUNT) + "\n".join(lines) + "\n"


def fetch_payload(url: str = QURAN_COM_UTHMANI_URL) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 (fixed https URL)
            return json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise UserFixableError(f"Could not download the Quran text from Quran.com ({exc}); try again") from exc


def write_corpus(root: Path, relative: str = DEFAULT_CORPUS_FILE, payload: dict | None = None) -> Path:
    """Download (unless a payload is given) and write the corpus file inside the niche folder."""
    target = (root / relative).resolve()
    if root.resolve() not in target.parents:
        raise UserFixableError(f"{relative} is outside the niche folder; give a path under sources/")
    text = corpus_lines(payload if payload is not None else fetch_payload())
    write_text(target, text)
    return target
