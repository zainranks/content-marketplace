"""Which keywords belong on one page (plan §4-B step 4).

Two keywords share a page when their top-10 results share at least `min_shared_urls` URLs AND
Google rewards the same page type and format for both. Groups are anchored on a head keyword
(the highest volume; the team's `main` keyword wins a near tie), never chained: every member
must overlap the head itself.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from contentlib.config import VOLUME_TIE_RATIO
from contentlib.serp_parse import Snapshot
from contentlib.textutils import normalize_url

MAIN = "main"


@dataclass(frozen=True)
class Item:
    keyword: str
    volume: int | None
    input_type: str
    urls: frozenset[str]
    kind: tuple[str, str | None] | None  # (type, format) of a clear SERP; None = never grouped


@dataclass(frozen=True)
class Placement:
    head: str
    shared_with_head: int


def result_urls(snapshot: Snapshot) -> frozenset[str]:
    return frozenset(normalize_url(result.url) for result in snapshot.organic if result.url)


def _overlaps(items: list[Item]) -> dict[int, Counter[int]]:
    """shared[i][j] = number of top-10 URLs keywords i and j have in common."""
    by_url: dict[str, list[int]] = defaultdict(list)
    for index, entry in enumerate(items):
        for url in entry.urls:
            by_url[url].append(index)
    shared: dict[int, Counter[int]] = defaultdict(Counter)
    for indexes in by_url.values():
        for i in indexes:
            for j in indexes:
                if i != j:
                    shared[i][j] += 1
    return shared


def _volume(entry: Item) -> int:
    return entry.volume or 0


def _order(items: list[Item], fixed_heads: tuple[str, ...]) -> list[int]:
    fixed = {keyword: rank for rank, keyword in enumerate(fixed_heads)}
    return sorted(
        range(len(items)),
        key=lambda i: (
            fixed.get(items[i].keyword, len(fixed)),
            -_volume(items[i]),
            items[i].input_type != MAIN,
            items[i].keyword,
        ),
    )


def _members(head: int, items: list[Item], shared: dict[int, Counter[int]], grouped: set[int],
             min_shared: int) -> list[int]:
    if items[head].kind is None:
        return []
    return [
        other for other, count in shared[head].items()
        if other not in grouped and count >= min_shared and items[other].kind == items[head].kind
    ]


def _preferred_head(head: int, members: list[int], items: list[Item], tie_ratio: float) -> int:
    """A keyword the team marked `main` takes the lead when its volume is within the tie range."""
    if items[head].input_type == MAIN:
        return head
    floor = _volume(items[head]) * (1 - tie_ratio)
    mains = [m for m in members if items[m].input_type == MAIN and _volume(items[m]) >= floor]
    return max(mains, key=lambda m: (_volume(items[m]), items[m].keyword), default=head)


def group_keywords(items: list[Item], min_shared: int, tie_ratio: float = VOLUME_TIE_RATIO,
                   fixed_heads: tuple[str, ...] = ()) -> dict[str, Placement]:
    """Keyword → its group head and how many URLs it shares with that head."""
    shared = _overlaps(items)
    grouped: set[int] = set()
    placements: dict[str, Placement] = {}
    for candidate in _order(items, fixed_heads):
        if candidate in grouped:
            continue
        members = _members(candidate, items, shared, grouped | {candidate}, min_shared)
        head = candidate
        if items[candidate].keyword not in fixed_heads:
            head = _preferred_head(candidate, members, items, tie_ratio)
        if head != candidate:
            members = _members(head, items, shared, grouped | {head}, min_shared)
        grouped.add(head)
        placements[items[head].keyword] = Placement(items[head].keyword, len(items[head].urls))
        for member in members:
            grouped.add(member)
            placements[items[member].keyword] = Placement(items[head].keyword, shared[head][member])
    return placements


def nearest(items: list[Item]) -> dict[str, tuple[str, int]]:
    """For the report: the keyword whose SERP overlaps most with each keyword (any type)."""
    shared = _overlaps(items)
    found: dict[str, tuple[str, int]] = {}
    for index, entry in enumerate(items):
        if not shared[index]:
            continue
        best = max(shared[index].items(), key=lambda pair: (pair[1], _volume(items[pair[0]]), items[pair[0]].keyword))
        found[entry.keyword] = (items[best[0]].keyword, best[1])
    return found
