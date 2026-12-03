import pytest

from contentlib import costs, spend
from contentlib.cache import Cache
from contentlib.errors import ApprovalRequired


def test_cache_returns_what_was_stored(tmp_path):
    cache = Cache(tmp_path)
    key = cache.key("فضل سورة الملك", 2818, "ar", "mobile")
    cache.put("serp", key, request={"keyword": "فضل سورة الملك"}, result={"items": []}, cost=0.0035)
    entry = cache.get("serp", key, max_age_days=30)
    assert entry["result"] == {"items": []} and entry["cost"] == 0.0035


def test_cache_misses_when_nothing_was_stored(tmp_path):
    cache = Cache(tmp_path)
    assert cache.get("serp", cache.key("x", 1, "ar", "mobile"), max_age_days=30) is None


def test_cache_treats_entries_older_than_ttl_as_missing(tmp_path):
    cache = Cache(tmp_path)
    key = cache.key("x", 2818, "ar", "mobile")
    cache.put("serp", key, request={}, result={"items": []}, cost=0, fetched_at="2026-11-01T00:00:00+00:00")
    assert cache.get("serp", key, max_age_days=30, today="2026-12-03") is None
    assert cache.get("serp", key, max_age_days=60, today="2026-12-03") is not None


def test_cache_key_ignores_case_and_extra_spaces_but_not_market(tmp_path):
    cache = Cache(tmp_path)
    assert cache.key("SEO  Tools", 2840, "en", "mobile") == cache.key("seo tools", 2840, "en", "mobile")
    assert cache.key("seo tools", 2840, "en", "mobile") != cache.key("seo tools", 2840, "en", "desktop")


def test_cache_keeps_kinds_in_separate_folders(tmp_path):
    cache = Cache(tmp_path)
    key = cache.key("x")
    cache.put("serp", key, request={}, result=1, cost=0)
    assert cache.get("onpage", key, max_age_days=30) is None
    assert (tmp_path / "serp" / f"{key}.json").exists()


def test_spend_summary_totals_calls_and_cost_per_kind(tmp_path):
    path = tmp_path / "spend.jsonl"
    spend.record(path, "serp", "kw one", 0.0035, user="zain")
    spend.record(path, "serp", "kw two", 0.0035, user="zain")
    spend.record(path, "overview", "batch", 0.0102, user="zain")
    summary = spend.summary(path)
    assert summary["by_kind"]["serp"] == {"calls": 2, "cost": 0.007}
    assert summary["total_cost"] == 0.0172 and summary["total_calls"] == 3


def test_spend_summary_is_empty_without_a_log(tmp_path):
    assert spend.summary(tmp_path / "none.jsonl") == {"by_kind": {}, "total_cost": 0.0, "total_calls": 0}


def test_estimate_counts_requests_and_cost_for_a_validation_run():
    plan = costs.estimate_validation(new_serps=120, new_overview_keywords=120)
    assert plan.requests == 120 + 1 + 1  # serps + one overview batch + one ads-volume fallback
    assert plan.usd == pytest.approx(120 * costs.SERP_USD + costs.OVERVIEW_REQUEST_USD
                                     + 120 * costs.OVERVIEW_KEYWORD_USD + costs.ADS_VOLUME_REQUEST_USD)


def test_estimate_is_free_when_everything_is_cached():
    plan = costs.estimate_validation(new_serps=0, new_overview_keywords=0)
    assert (plan.requests, plan.usd) == (0, 0)


def test_ensure_approved_blocks_large_unapproved_runs():
    plan = costs.CostPlan(requests=51, usd=0.2, detail="51 SERPs")
    with pytest.raises(ApprovalRequired, match="51 requests"):
        costs.ensure_approved(plan, approved=False, threshold=50)


def test_ensure_approved_allows_small_runs_and_approved_large_runs():
    costs.ensure_approved(costs.CostPlan(requests=50, usd=0.2, detail=""), approved=False, threshold=50)
    costs.ensure_approved(costs.CostPlan(requests=500, usd=2, detail=""), approved=True, threshold=50)
