"""First-draft grouping of approved pages into pillars and clusters (plan 4-C).

Deterministic and keyword-only: a pillar is a phrase (1 to 3 meaningful words) that at least two
main keywords share; a cluster is the first word that is left once the phrase is removed. This is
a starting point that a human and an agent refine in decisions/map.csv, not a final answer.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from contentlib.textutils import STOPWORDS, normalize_text, stem

MAX_PHRASE_WORDS = 3
MIN_PAGES_PER_PHRASE = 2
_EDGE_PUNCTUATION = re.compile(r"^\W+|\W+$")

Phrase = tuple[str, ...]


@dataclass(frozen=True)
class Group:
    """Pages that share a phrase. The phrase is empty for the leftover group."""

    phrase: Phrase
    title: str
    members: tuple[int, ...]
    hub: int | None


def _words(keyword: str) -> list[tuple[int, str, str]]:
    """(position among the written words, word as written, stem) for every meaningful word."""
    found = []
    for position, raw in enumerate(keyword.split()):
        written = _EDGE_PUNCTUATION.sub("", raw)
        found += [(position, written, stem(token)) for token in normalize_text(raw).split() if token not in STOPWORDS]
    return found


def _phrases(stems: list[str]) -> set[Phrase]:
    return {
        tuple(stems[start:start + size])
        for size in range(1, MAX_PHRASE_WORDS + 1)
        for start in range(len(stems) - size + 1)
    }


def _find_run(stems: list[str], phrase: Phrase) -> int:
    size = len(phrase)
    return next((i for i in range(len(stems) - size + 1) if tuple(stems[i:i + size]) == phrase), -1)


def _best_phrase(shared: dict[int, set[Phrase]], remaining: list[int]) -> Phrase | None:
    counts = Counter(phrase for index in remaining for phrase in shared[index])
    eligible = [(count, len(phrase), phrase) for phrase, count in counts.items() if count >= MIN_PAGES_PER_PHRASE]
    if not eligible:
        return None
    best = max(eligible, key=lambda item: (item[0], item[1], tuple(reversed(item[2]))))
    return best[2]


def _title(pages: list[dict], members: list[int], phrase: Phrase) -> str:
    """The phrase as it is written in the highest-volume keyword that contains it."""
    leader = max(members, key=lambda i: ((pages[i].get("search_volume") or 0), -i))
    keyword = pages[leader]["main_keyword"]
    words = _words(keyword)
    start = _find_run([w[2] for w in words], phrase)
    first, last = words[start][0], words[start + len(phrase) - 1][0]
    span = keyword.split()[first:last + 1]
    return " ".join(w for w in (_EDGE_PUNCTUATION.sub("", raw) for raw in span) if w)


def group_pages(pages: list[dict]) -> list[Group]:
    """Greedy pillars: the phrase covering the most pages first (longer phrase on ties);
    pages that share nothing end up in a final leftover group with an empty phrase."""
    stems = {i: [w[2] for w in _words(p["main_keyword"])] for i, p in enumerate(pages)}
    shared = {i: _phrases(s) for i, s in stems.items()}
    remaining = list(range(len(pages)))
    groups: list[Group] = []
    while remaining:
        phrase = _best_phrase(shared, remaining)
        if phrase is None:
            groups.append(Group((), "", tuple(remaining), None))
            break
        members = [i for i in remaining if phrase in shared[i]]
        hub = next((i for i in members if tuple(stems[i]) == phrase), None)
        groups.append(Group(phrase, _title(pages, members, phrase), tuple(members), hub))
        remaining = [i for i in remaining if i not in members]
    return groups


def cluster_of(keyword: str, phrase: Phrase) -> tuple[str, str]:
    """(stem, word as written) of the first meaningful word left after removing the phrase;
    ('', '') when nothing is left (the keyword is the phrase itself)."""
    words = _words(keyword)
    stems = [w[2] for w in words]
    start = _find_run(stems, phrase) if phrase else -1
    if start >= 0:
        words = words[:start] + words[start + len(phrase):]
    return (words[0][2], words[0][1]) if words else ("", "")
