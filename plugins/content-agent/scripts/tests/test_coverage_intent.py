import pytest
from covkit import FADL_KEYWORD, HUB_KEYWORD, SERVICE_RESULTS, TAFSIR_KEYWORD, TODAY, write_scenario
from support import FakeDfs, Fetcher, blog_results, make_niche, make_serp

from contentlib import coverage_intent, mapio
from contentlib.errors import ApprovalRequired


def setup(tmp_path, serps, fail=(), **niche_overrides):
    niche = make_niche(tmp_path, **niche_overrides)
    write_scenario(niche)
    fake = FakeDfs(serps=serps)
    fake.fail = set(fail)
    return niche, fake, Fetcher(niche, client_factory=lambda: fake), mapio.load_map(niche.paths.topical_map)


def serps(**overrides):
    base = {
        HUB_KEYWORD: make_serp(HUB_KEYWORD, blog_results("hub")),
        FADL_KEYWORD: make_serp(FADL_KEYWORD, SERVICE_RESULTS),
        TAFSIR_KEYWORD: make_serp(TAFSIR_KEYWORD, SERVICE_RESULTS),
    }
    return {**base, **overrides}


def recheck(niche, fetcher, data, approve=False):
    return coverage_intent.recheck_intent(niche, fetcher, data, approve_cost=approve, today=TODAY)


def test_a_published_page_whose_serp_changed_moves_to_needs_rewrite(tmp_path):
    niche, fake, fetcher, data = setup(tmp_path, serps())
    updated, section = recheck(niche, fetcher, data)
    fadl = mapio.find_page(updated, "fadl")
    assert fadl["status"] == "needs_rewrite"
    assert fadl["history"][-1]["by"] == "coverage-audit"
    assert fadl["history"][-1]["note"] == "intent shift: blog_post/guide -> service_page"
    assert mapio.find_page(data, "fadl")["status"] == "published"  # the input is untouched
    assert section["checked"] is True and section["unchanged"] == 1
    assert fake.count("serp") == 3


def test_a_written_page_that_shifted_is_only_reported(tmp_path):
    niche, _, fetcher, data = setup(tmp_path, serps())
    updated, section = recheck(niche, fetcher, data)
    assert mapio.find_page(updated, "tafsir")["status"] == "written"
    actions = {item["id"]: item["action"] for item in section["shifted"]}
    assert actions == {"fadl": "needs_rewrite", "tafsir": "reported"}
    assert section["shifted"][0]["old"] == "blog_post/guide" and section["shifted"][0]["new"] == "service_page"


def test_an_unsettled_serp_is_reported_and_never_acted_on(tmp_path):
    without_fadl = serps()
    del without_fadl[FADL_KEYWORD]  # the fake returns no SERP for it
    niche, _, fetcher, data = setup(tmp_path, without_fadl)
    updated, section = recheck(niche, fetcher, data)
    assert mapio.find_page(updated, "fadl")["status"] == "published"
    assert [u["id"] for u in section["unsettled"]] == ["fadl"] and section["unsettled"][0]["status"] == "no_serp"


def test_one_failing_keyword_does_not_stop_the_audit(tmp_path):
    niche, _, fetcher, data = setup(tmp_path, serps(), fail=[HUB_KEYWORD])
    updated, section = recheck(niche, fetcher, data)
    assert HUB_KEYWORD in section["errors"]
    assert mapio.find_page(updated, "fadl")["status"] == "needs_rewrite"


def test_cost_must_be_approved_before_any_paid_call(tmp_path):
    niche, fake, fetcher, data = setup(tmp_path, serps(), thresholds={"approval_request_threshold": 1})
    with pytest.raises(ApprovalRequired):
        recheck(niche, fetcher, data)
    assert fake.calls == []
    _, section = recheck(niche, fetcher, data, approve=True)
    assert section["estimate"]["requests"] == 3


def test_a_non_blog_page_ignores_the_format_when_comparing(tmp_path):
    niche, _, fetcher, data = setup(tmp_path, serps(**{FADL_KEYWORD: make_serp(FADL_KEYWORD, SERVICE_RESULTS)}))
    moved = mapio.update_page(data, "fadl", {"classification": {
        **mapio.find_page(data, "fadl")["classification"], "content_type": "service_page", "content_format": "guide"}})
    _, section = recheck(niche, fetcher, moved)
    assert "fadl" not in {item["id"] for item in section["shifted"]}


def with_classification(data, page_id, **changes):
    found = mapio.find_page(data, page_id)["classification"]
    return mapio.update_page(data, page_id, {"classification": {**found, **changes}})


def mixed_serp(keyword):
    rows = [row for pair in zip(blog_results("a", 5), SERVICE_RESULTS[:5], strict=True) for row in pair]
    return make_serp(keyword, rows)


def test_an_unchanged_page_gets_the_fresh_reading_recorded(tmp_path):
    niche, _, fetcher, data = setup(tmp_path, serps())
    updated, _ = recheck(niche, fetcher, data)
    hub = mapio.find_page(updated, "mulk-hub")["classification"]
    assert hub["classified_at"] == TODAY and hub["serp_observed"] == "blog_post/guide"
    assert (hub["content_type"], hub["content_format"]) == ("blog_post", "guide")


def test_a_shift_is_not_recorded_as_seen_before_a_person_decides(tmp_path):
    niche, _, fetcher, data = setup(tmp_path, serps())
    updated, _ = recheck(niche, fetcher, data)
    assert mapio.find_page(updated, "fadl")["classification"] == mapio.find_page(data, "fadl")["classification"]


def test_a_kind_a_person_kept_is_not_a_shift_while_the_serp_stays_put(tmp_path):
    niche, _, fetcher, data = setup(tmp_path, serps())
    kept = with_classification(data, "fadl", serp_observed="service_page")  # they stayed a guide on purpose
    updated, section = recheck(niche, fetcher, kept)
    assert mapio.find_page(updated, "fadl")["status"] == "published"
    assert "fadl" not in {item["id"] for item in section["shifted"]} and section["unchanged"] == 2


def test_a_serp_that_was_never_clear_is_left_alone(tmp_path):
    niche, _, fetcher, data = setup(tmp_path, serps(**{FADL_KEYWORD: mixed_serp(FADL_KEYWORD)}))
    never_clear = with_classification(data, "fadl", serp_observed=None)
    updated, section = recheck(niche, fetcher, never_clear)
    after = mapio.find_page(updated, "fadl")
    found = after["classification"]
    assert section["unclear"] == 1 and section["unsettled"] == []
    assert "fadl" not in {item["id"] for item in section["shifted"]}
    assert after["status"] == "published" and found["serp_observed"] is None
    assert (found["content_type"], found["content_format"]) == ("blog_post", "guide")
    assert found["classified_at"] == TODAY  # it was looked at today: not stale any more


def test_a_serp_that_stopped_being_clear_is_reported_with_its_reading(tmp_path):
    niche, _, fetcher, data = setup(tmp_path, serps(**{FADL_KEYWORD: mixed_serp(FADL_KEYWORD)}))
    updated, section = recheck(niche, fetcher, data)
    found = section["unsettled"][0]
    assert found["id"] == "fadl" and found["status"] != "clear" and found["reading"]["status"] == found["status"]
    assert mapio.find_page(updated, "fadl")["status"] == "published"


def test_a_kind_nobody_measured_is_reported_and_not_moved(tmp_path):
    niche, _, fetcher, data = setup(tmp_path, serps())
    by_hand = with_classification(data, "fadl", confidence=0, serp_observed=None)
    updated, section = recheck(niche, fetcher, by_hand)
    found = next(item for item in section["shifted"] if item["id"] == "fadl")
    assert found["action"] == "reported" and found["first_reading"] is True
    assert mapio.find_page(updated, "fadl")["status"] == "published"


def test_a_finding_carries_the_reading_a_person_decides_on(tmp_path):
    niche, _, fetcher, data = setup(tmp_path, serps())
    _, section = recheck(niche, fetcher, data)
    found = section["shifted"][0]
    assert found["first_reading"] is False and found["page_status"] == "published"
    assert found["reading"]["content_type"] == "service_page" and found["reading"]["status"] == "clear"
    assert found["reading"]["confidence"] > 0


def test_only_pages_due_are_fetched_again(tmp_path):
    niche, fake, fetcher, data = setup(tmp_path, serps())
    fresh = with_classification(data, "fadl", classified_at=TODAY)
    _, section = recheck(niche, fetcher, fresh)
    assert section["due"] == 2
    assert [call[1] for call in fake.calls if call[0] == "serp"] == [HUB_KEYWORD, TAFSIR_KEYWORD]
