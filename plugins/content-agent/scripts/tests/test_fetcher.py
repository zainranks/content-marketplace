import pytest
from support import FakeDfs, blog_results, make_niche, make_serp

from contentlib import spend
from contentlib.errors import AccountError
from contentlib.fetcher import Fetcher
from contentlib.store import read_jsonl

KEYWORDS = ["فضل سورة الملك", "تفسير سورة الملك"]


def fetcher_for(tmp_path, fake, today=None, **niche_overrides):
    niche = make_niche(tmp_path, **niche_overrides)
    return Fetcher(niche, client_factory=lambda: fake, today=today), niche


def serps():
    return {k: make_serp(k, blog_results("site")) for k in KEYWORDS}


def test_serps_are_fetched_once_then_served_from_the_cache(tmp_path):
    fake = FakeDfs(serps=serps())
    fetcher, niche = fetcher_for(tmp_path, fake)
    assert fetcher.missing_serps(KEYWORDS) == KEYWORDS

    entries, errors = fetcher.fetch_serps(KEYWORDS)

    assert errors == {} and set(entries) == set(KEYWORDS)
    assert len(entries[KEYWORDS[0]]["result"]["items"]) == 10
    assert entries[KEYWORDS[0]]["fetched_at"]
    assert fake.count("serp") == 2
    assert ("serp", KEYWORDS[0], 2818, "ar", "mobile") in fake.calls
    assert fetcher.missing_serps(KEYWORDS) == []

    again, _ = fetcher.fetch_serps(KEYWORDS)
    assert fake.count("serp") == 2 and again == entries
    assert spend.summary(niche.paths.spend)["by_kind"]["serp"] == {"calls": 2, "cost": 0.007}


def test_refresh_and_expiry_force_a_new_fetch(tmp_path):
    fake = FakeDfs(serps=serps())
    fetcher, niche = fetcher_for(tmp_path, fake)
    fetcher.fetch_serps(KEYWORDS)
    fetcher.fetch_serps(KEYWORDS, refresh=True)
    assert fake.count("serp") == 4
    later = Fetcher(niche, client_factory=lambda: fake, today="2099-01-01")
    assert later.missing_serps(KEYWORDS) == KEYWORDS


def test_one_failing_keyword_does_not_stop_the_rest(tmp_path):
    fake = FakeDfs(serps=serps())
    fake.fail = {KEYWORDS[1]}
    fetcher, _ = fetcher_for(tmp_path, fake)
    entries, errors = fetcher.fetch_serps(KEYWORDS)
    assert list(entries) == [KEYWORDS[0]]
    assert "Invalid Field" in errors[KEYWORDS[1]]


def test_a_fully_cached_run_needs_no_credentials(tmp_path):
    fake = FakeDfs(serps=serps())
    fetcher, niche = fetcher_for(tmp_path, fake)
    fetcher.fetch_serps(KEYWORDS)

    def no_credentials():
        raise AccountError("DataForSEO credentials are not set")

    offline = Fetcher(niche, client_factory=no_credentials)
    entries, errors = offline.fetch_serps(KEYWORDS)
    assert len(entries) == 2 and errors == {}
    with pytest.raises(AccountError):
        offline.fetch_serps(["كلمة جديدة"])


def test_an_empty_serp_is_cached_too(tmp_path):
    fake = FakeDfs()
    fetcher, _ = fetcher_for(tmp_path, fake)
    entries, _ = fetcher.fetch_serps(["كلمة بلا نتائج"])
    assert entries["كلمة بلا نتائج"]["result"] == {"items": []}
    fetcher.fetch_serps(["كلمة بلا نتائج"])
    assert fake.count("serp") == 1


def test_overview_uses_labs_then_google_ads_for_the_keywords_labs_does_not_know(tmp_path):
    fake = FakeDfs(
        overview={KEYWORDS[0]: {"search_volume": 5400, "keyword_difficulty": 12, "intent": "informational", "cpc": 0}},
        ads={KEYWORDS[1]: 880},
    )
    fetcher, niche = fetcher_for(tmp_path, fake)
    metrics = fetcher.fetch_overview([*KEYWORDS, "كلمة ميتة"])
    assert metrics[KEYWORDS[0]] == {"search_volume": 5400, "keyword_difficulty": 12, "intent": "informational",
                                    "source": "labs"}
    assert metrics[KEYWORDS[1]] == {"search_volume": 880, "keyword_difficulty": None, "intent": None,
                                    "source": "google_ads"}
    assert metrics["كلمة ميتة"]["search_volume"] is None and metrics["كلمة ميتة"]["source"] == "none"
    assert fake.count("overview") == 1 and fake.count("ads") == 1
    assert ("ads", (KEYWORDS[1], "كلمة ميتة")) in fake.calls

    fetcher.fetch_overview([*KEYWORDS, "كلمة ميتة"])
    assert fake.count("overview") == 1 and fake.count("ads") == 1
    kinds = [entry["kind"] for entry in read_jsonl(niche.paths.spend)]
    assert kinds == ["overview", "ads_volume"]


def test_a_google_ads_failure_is_a_warning_not_a_crash(tmp_path):
    fake = FakeDfs()
    fake.ads_error = True
    fetcher, _ = fetcher_for(tmp_path, fake)
    metrics = fetcher.fetch_overview(KEYWORDS)
    assert metrics[KEYWORDS[0]]["search_volume"] is None
    assert any("Google Ads" in warning for warning in fetcher.warnings)
    fetcher.fetch_overview(KEYWORDS)
    assert fake.count("ads") == 2  # nothing was cached for the failed lookup, so it is tried again


def test_keywords_google_ads_would_reject_are_not_sent_to_it(tmp_path):
    fake = FakeDfs()
    fetcher, _ = fetcher_for(tmp_path, fake)
    long_keyword = " ".join(["كلمة"] * 11)
    fetcher.fetch_overview(["عادي", long_keyword, "what is seo?"])
    assert ("ads", ("عادي",)) in fake.calls


def test_pages_are_parsed_once(tmp_path):
    page = {"page_content": {"main_topic": [{"h_title": "فضل سورة الملك", "level": 1}]}}
    fake = FakeDfs(pages={"https://a.com/x": page})
    fetcher, niche = fetcher_for(tmp_path, fake)
    assert fetcher.missing_pages(["https://a.com/x", "https://b.com/y"]) == ["https://a.com/x", "https://b.com/y"]
    assert fetcher.fetch_page("https://a.com/x") == page
    assert fetcher.fetch_page("https://a.com/x") == page
    assert fetcher.fetch_page("https://b.com/y") is None
    assert fetcher.fetch_page("https://b.com/y") is None
    assert fake.count("page") == 2
    assert spend.summary(niche.paths.spend)["by_kind"]["content_parsing"]["calls"] == 2


GAP_ROW = {"keyword": "سورة الملك للاطفال", "search_volume": 1300, "keyword_difficulty": 8,
           "intent": "informational", "rank": 3, "url": "https://rival-one.com/kids"}
RIVALS = ["rival-one.com", "rival-two.com"]


def test_a_competitors_gap_is_bought_once_and_logged(tmp_path):
    fake = FakeDfs(gaps={"rival-one.com": [GAP_ROW]})
    fetcher, niche = fetcher_for(tmp_path, fake)
    assert fetcher.missing_gaps(RIVALS, 200) == RIVALS

    assert fetcher.fetch_gap("rival-one.com", 200) == [GAP_ROW]
    assert fetcher.fetch_gap("rival-one.com", 200) == [GAP_ROW]

    assert fake.calls == [("gap", "rival-one.com", "example.com", 10, 20, 200)]
    assert fetcher.missing_gaps(RIVALS, 200) == ["rival-two.com"]
    assert fetcher.missing_gaps(RIVALS, 200, refresh=True) == RIVALS
    assert fetcher.missing_gaps(RIVALS, 50) == RIVALS  # another limit is another request
    assert spend.summary(niche.paths.spend)["by_kind"]["gap"] == {"calls": 1, "cost": 0.02}
    fetcher.fetch_gap("rival-one.com", 200, refresh=True)
    assert fake.count("gap") == 2


def test_a_failed_intersection_falls_back_to_the_competitors_ranked_keywords(tmp_path):
    fake = FakeDfs(ranked={"rival-one.com": [GAP_ROW]})
    fake.fail = {"rival-one.com"}
    fetcher, niche = fetcher_for(tmp_path, fake)

    assert fetcher.fetch_gap("rival-one.com", 200) == [GAP_ROW]

    assert ("ranked", "rival-one.com", 10, 20, 200) in fake.calls
    assert any("rival-one.com" in warning and "ranked keywords" in warning for warning in fetcher.warnings)
    assert fetcher.fetch_gap("rival-one.com", 200) == [GAP_ROW] and fake.count("ranked") == 1
    assert spend.summary(niche.paths.spend)["by_kind"]["gap"] == {"calls": 1, "cost": 0.03}


def test_estimate_counts_only_what_is_not_cached(tmp_path):
    fake = FakeDfs(serps=serps())
    fetcher, _ = fetcher_for(tmp_path, fake)
    assert fetcher.estimate(KEYWORDS).requests == 4  # 2 SERPs + 1 overview + 1 possible Google Ads
    fetcher.fetch_serps(KEYWORDS)
    fetcher.fetch_overview(KEYWORDS)
    assert fetcher.estimate(KEYWORDS).requests == 0
    assert fetcher.estimate(KEYWORDS, refresh=True).requests == 2
