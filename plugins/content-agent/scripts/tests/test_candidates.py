from contentlib import candidates
from contentlib.textutils import normalize_text

KEYWORD = "coffee machine for beginners"
CANDIDATE = "espresso machine for beginners"


def rows(prefix: str, titles: list[str]) -> list[dict]:
    return [{"position": n, "url": f"https://{prefix}{n}.com/post", "domain": f"{prefix}{n}.com", "title": title}
            for n, title in enumerate(titles, start=1)]


def serp(keyword: str, volume: int | None, titles: list[str], prefix: str = "site", shared: int = 10,
         related: list[str] | None = None) -> dict:
    """`shared` of the 10 URLs are the common ones (prefix 'site'), the rest are unique to this keyword."""
    found = rows("site", titles)[:shared] + rows(f"own-{keyword[:3]}", titles)[shared:]
    return {"keyword": keyword, "search_volume": volume, "results": found, "related": related or []}


TITLES = ["Best espresso machine for beginners"] * 6 + ["Coffee machine for beginners"] * 2 + ["Top picks"] * 2


def test_propose_finds_the_phrase_the_titles_share_and_skips_the_keyword():
    record = serp(KEYWORD, 300, TITLES, related=[CANDIDATE])
    assert candidates.propose(record) == [CANDIDATE, "best espresso machine"]
    assert candidates.propose(record, limit=1) == [CANDIDATE]
    assert candidates.CANDIDATES_PER_KEYWORD == 2


def test_propose_needs_enough_titles_and_a_word_in_common_with_the_keyword():
    few = serp(KEYWORD, 300, ["Espresso machine for beginners"] * 2 + ["Other"] * 8)
    assert candidates.propose(few) == []
    unrelated = serp(KEYWORD, 300, ["Tea kettle review"] * 10)
    assert candidates.propose(unrelated) == []


def test_propose_reads_arabic_titles():
    record = serp("ماكينة قهوة للمبتدئين", 100, ["ماكينة اسبريسو للمبتدئين"] * 5 + ["شيء آخر"] * 5)
    assert candidates.propose(record) == [normalize_text("ماكينة اسبريسو للمبتدئين")]


def test_replace_on_enough_shared_urls_and_higher_volume():
    keyword = serp(KEYWORD, 300, TITLES)
    result = candidates.decide(keyword, serp(CANDIDATE, 900, TITLES, shared=5), min_shared=4, tie_ratio=0.2)
    assert result["replace"] is True and result["shared_urls"] == 5
    assert result["candidate"] == CANDIDATE and result["volume"] == 900 and result["keyword_volume"] == 300
    assert result["title_usage"] == 6 and result["reason"]


def test_keep_when_the_serps_share_too_few_urls():
    keyword = serp(KEYWORD, 300, TITLES)
    result = candidates.decide(keyword, serp(CANDIDATE, 900, TITLES, shared=3), min_shared=4, tie_ratio=0.2)
    assert result["replace"] is False and result["shared_urls"] == 3


def test_a_volume_tie_goes_to_the_phrase_more_titles_use():
    keyword = serp(KEYWORD, 1000, TITLES)
    result = candidates.decide(keyword, serp(CANDIDATE, 1100, TITLES), min_shared=4, tie_ratio=0.2)
    assert result["replace"] is True  # 6 titles use the candidate, 2 use the keyword


def test_a_full_tie_keeps_the_sheet_keyword():
    titles = ["Espresso machine for beginners", "Coffee machine for beginners"] * 5
    keyword = serp(KEYWORD, 1000, titles)
    result = candidates.decide(keyword, serp(CANDIDATE, 1000, titles), min_shared=4, tie_ratio=0.2)
    assert result["title_usage"] == 5 and result["replace"] is False


def test_best_replacement_prefers_volume_and_is_none_without_a_winner():
    keep = {"candidate": "a", "replace": False, "volume": 9000, "title_usage": 9}
    small = {"candidate": "b", "replace": True, "volume": 500, "title_usage": 3}
    large = {"candidate": "c", "replace": True, "volume": 800, "title_usage": 1}
    assert candidates.best_replacement([keep, small, large]) == large
    assert candidates.best_replacement([keep]) is None
