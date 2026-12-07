"""Main-keyword candidates from outside the sheet (spec §6.2).

A sheet keyword ("coffee machine for beginners") can differ from the phrase the SERP is really
built around ("espresso machine for beginners"). `propose` finds such phrases in the keyword's own
top-10 titles and related searches; `decide` compares one candidate with the sheet keyword using
data only (shared URLs, volume, title usage), so the person gets a decision and its reason.
"""
from __future__ import annotations

from contentlib import group
from contentlib.config import ANGLE_MIN_TITLES
from contentlib.serp_parse import OrganicResult, Snapshot
from contentlib.textutils import STOPWORDS, content_tokens, normalize_text, phrase_match, tokens

CANDIDATES_PER_KEYWORD = 2
MIN_PHRASE_TOKENS = 2
MAX_PHRASE_TOKENS = 4
EXACT = "exact"


def _grams(title: str) -> set[str]:
    """Every phrase of MIN..MAX words of a title that starts and ends on a meaningful word."""
    words = tokens(title)
    found = set()
    for size in range(MIN_PHRASE_TOKENS, MAX_PHRASE_TOKENS + 1):
        for start in range(len(words) - size + 1):
            span = words[start:start + size]
            if span[0] not in STOPWORDS and span[-1] not in STOPWORDS:
                found.add(" ".join(span))
    return found


def title_usage(phrase: str, titles: list[str]) -> int:
    """How many of the titles contain the phrase (words together, in order; Arabic-aware)."""
    return sum(1 for title in titles if phrase_match(phrase, title) == EXACT)


def _on_topic(phrase: str, keyword: str) -> bool:
    """A different phrase about the same thing: it shares a meaningful word with the keyword, is not the
    keyword and is not just a piece of it."""
    if normalize_text(phrase) == normalize_text(keyword) or phrase_match(phrase, keyword) == EXACT:
        return False
    return bool(set(content_tokens(phrase)) & set(content_tokens(keyword)))


def _overlapping(a: str, b: str) -> bool:
    return phrase_match(a, b) == EXACT or phrase_match(b, a) == EXACT


def propose(record: dict, limit: int = CANDIDATES_PER_KEYWORD) -> list[str]:
    """Phrases shared by at least ANGLE_MIN_TITLES top-10 titles (related searches count first),
    normalized, different from the keyword, longest and best supported first."""
    keyword = record["keyword"]
    titles = [row["title"] for row in record.get("results") or [] if row.get("title")]
    related = {normalize_text(text) for text in record.get("related") or []}
    pool = set().union(*(_grams(title) for title in titles)) | related if titles else set()
    scored = []
    for phrase in pool:
        if not phrase or not _on_topic(phrase, keyword):
            continue
        used = title_usage(phrase, titles)
        if used >= ANGLE_MIN_TITLES:
            scored.append((phrase in related, used, len(tokens(phrase)), phrase))
    chosen: list[str] = []
    for *_, phrase in sorted(scored, key=lambda s: (-s[0], -s[1], -s[2], s[3])):
        if not any(_overlapping(phrase, kept) for kept in chosen):
            chosen.append(phrase)
    return chosen[:limit]


def _urls(record: dict) -> frozenset[str]:
    organic = tuple(
        OrganicResult(position=row.get("position", rank), url=row.get("url", ""),
                      domain=row.get("domain", ""), title=row.get("title", ""))
        for rank, row in enumerate(record.get("results") or [], start=1))
    return group.result_urls(Snapshot(record["keyword"], organic, (), (), (), None))


def _wins(volume: int, keyword_volume: int, usage: int, keyword_usage: int, tie_ratio: float) -> bool:
    """Volume first; when the volumes are within the tie range, the phrase more titles use."""
    top = max(volume, keyword_volume)
    if top and abs(volume - keyword_volume) > tie_ratio * top:
        return volume > keyword_volume
    return usage > keyword_usage


def _reason(replace: bool, shared: int, min_shared: int, facts: str) -> str:
    if shared < min_shared:
        return f"نتائج جوجل مختلفة (مشترك {shared} روابط والمطلوب {min_shared})، فالعبارة تحتاج صفحة منفصلة"
    if replace:
        return f"نتائج جوجل متطابقة والعبارة أقوى: {facts}"
    return f"كلمة الشيت أقوى أو مساوية: {facts}"


def decide(keyword: dict, candidate: dict, min_shared: int, tie_ratio: float = group.VOLUME_TIE_RATIO) -> dict:
    """Whether `candidate` should replace the sheet `keyword` (both: keyword, search_volume, results).

    Title usage is measured on the sheet keyword's own top-10 titles, the SERP the page competes in.
    """
    shared = len(_urls(keyword) & _urls(candidate))
    volume, keyword_volume = candidate.get("search_volume") or 0, keyword.get("search_volume") or 0
    titles = [row.get("title", "") for row in keyword.get("results") or []]
    usage, keyword_usage = title_usage(candidate["keyword"], titles), title_usage(keyword["keyword"], titles)
    replace = shared >= min_shared and _wins(volume, keyword_volume, usage, keyword_usage, tie_ratio)
    facts = (f"الحجم {volume} مقابل {keyword_volume}، والعناوين التي تحتويها {usage} مقابل {keyword_usage}، "
             f"والروابط المشتركة {shared}")
    return {"candidate": candidate["keyword"], "shared_urls": shared, "volume": volume,
            "keyword_volume": keyword_volume, "title_usage": usage, "replace": replace,
            "reason": _reason(replace, shared, min_shared, facts)}


def best_replacement(decisions: list[dict]) -> dict | None:
    """The replacing candidate with the highest volume (then the most titles), or None."""
    winners = [d for d in decisions if d["replace"]]
    return max(winners, key=lambda d: (d["volume"], d["title_usage"]), default=None)
