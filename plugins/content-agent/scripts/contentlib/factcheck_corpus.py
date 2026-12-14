"""Corpus loading and quote matching for the fact check.

A corpus file has one unit per line, `<key>|<unit>|<text>`. A quote is verified when its word tokens
appear contiguously inside one unit or across consecutive units of the same key. The token index is
built once per (path, mtime), so a lookup only touches the postings of the quote's rarest word.
"""
from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from contentlib.config import FACTCHECK_SUGGESTION_MIN_SHARE
from contentlib.errors import UserFixableError
from contentlib.textutils import normalize_text

COMMENT_PREFIX = "#"
FIELD_SEPARATOR = "|"
FIELD_COUNT = 3
VERSE_END_MARK = "۝"  # glued to the next word in some sources; make it a separator before normalizing


@dataclass(frozen=True)
class Unit:
    key: str
    number: int
    text: str


@dataclass(frozen=True)
class Location:
    """Where a quote was found: its key and the first and last unit it covers."""

    key: str
    first: int
    last: int


@dataclass(frozen=True)
class Corpus:
    units: tuple[Unit, ...]
    stream_tokens: dict[str, tuple[str, ...]]  # key -> every token of its units, in file order
    stream_units: dict[str, tuple[int, ...]]  # key -> unit number of each token
    postings: dict[str, tuple[tuple[str, int], ...]]  # token -> (key, position in the stream)
    unit_postings: dict[str, tuple[int, ...]]  # token -> indexes into `units`


def tokenize(text: str) -> list[str]:
    """Word tokens only: diacritics, punctuation, verse marks and bare numbers never break a match."""
    words = normalize_text((text or "").replace(VERSE_END_MARK, " ")).split()
    return [w for w in words if not w.isdigit()]


def load_corpus(path: Path, config_key: str) -> Corpus:
    """The corpus at `path`, parsed once per (path, mtime)."""
    try:
        mtime = path.stat().st_mtime_ns
    except OSError as exc:
        raise UserFixableError(
            f"{config_key}: corpus file {path} cannot be read ({exc.strerror}); create it or fix the path"
        ) from exc
    return _load_cached(str(path), mtime)


@lru_cache(maxsize=16)
def _load_cached(path_text: str, mtime_ns: int) -> Corpus:  # mtime_ns is only the cache key
    path = Path(path_text)
    return _build(_parse_units(path.read_text(encoding="utf-8-sig"), path.name))


def _parse_units(text: str, name: str) -> list[Unit]:
    units = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith(COMMENT_PREFIX):
            continue
        parts = line.split(FIELD_SEPARATOR, FIELD_COUNT - 1)
        key, unit, body = (p.strip() for p in parts) if len(parts) == FIELD_COUNT else ("", "", "")
        if not key or not body or not unit.isdigit():
            raise UserFixableError(
                f"{name}, line {number}: expected '<key>|<unit number>|<text>' (e.g. 112|1|text), got {line[:60]!r}"
            )
        units.append(Unit(key=key, number=int(unit), text=body))
    return units


def _build(units: list[Unit]) -> Corpus:
    stream_tokens: dict[str, list[str]] = {}
    stream_units: dict[str, list[int]] = {}
    postings: dict[str, list[tuple[str, int]]] = {}
    unit_postings: dict[str, list[int]] = {}
    for index, unit in enumerate(units):
        words = tokenize(unit.text)
        tokens = stream_tokens.setdefault(unit.key, [])
        for word in words:
            postings.setdefault(word, []).append((unit.key, len(tokens)))
            tokens.append(word)
        stream_units.setdefault(unit.key, []).extend([unit.number] * len(words))
        for word in set(words):
            unit_postings.setdefault(word, []).append(index)
    return Corpus(
        units=tuple(units),
        stream_tokens={k: tuple(v) for k, v in stream_tokens.items()},
        stream_units={k: tuple(v) for k, v in stream_units.items()},
        postings={k: tuple(v) for k, v in postings.items()},
        unit_postings={k: tuple(v) for k, v in unit_postings.items()},
    )


def find_locations(corpus: Corpus, quote_tokens: list[str]) -> list[Location]:
    """Every place where the token sequence appears (empty when it is nowhere or has no tokens)."""
    if not quote_tokens or any(t not in corpus.postings for t in quote_tokens):
        return []
    anchor = min(range(len(quote_tokens)), key=lambda i: len(corpus.postings[quote_tokens[i]]))
    span = len(quote_tokens)
    found: dict[tuple[str, int, int], Location] = {}
    for key, position in corpus.postings[quote_tokens[anchor]]:
        start = position - anchor
        stream = corpus.stream_tokens[key]
        if start < 0 or tuple(stream[start:start + span]) != tuple(quote_tokens):
            continue
        units = corpus.stream_units[key]
        place = (key, units[start], units[start + span - 1])
        found.setdefault(place, Location(*place))
    return list(found.values())


def closest_unit(corpus: Corpus, quote_tokens: list[str]) -> Unit | None:
    """The unit holding the largest share of the quote's words, if that share is at least the minimum."""
    distinct = set(quote_tokens)
    if not distinct:
        return None
    hits: Counter[int] = Counter()
    for token in distinct:
        hits.update(corpus.unit_postings.get(token, ()))
    if not hits:
        return None
    best = max(hits.items(), key=lambda item: (item[1], -item[0]))
    if best[1] / len(distinct) < FACTCHECK_SUGGESTION_MIN_SHARE:
        return None
    return corpus.units[best[0]]


def exact_form(text: str) -> str:
    """Text for a character-for-character comparison: canonical Unicode order (NFC), single spaces.
    Diacritics, Quranic marks and tatweel are kept, so a quote without them does not match."""
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def location_text(corpus: Corpus, location: Location) -> str:
    """The raw text of the units a location covers, joined by spaces, exactly as the corpus file has it."""
    return " ".join(
        unit.text for unit in corpus.units
        if unit.key == location.key and location.first <= unit.number <= location.last
    )
