import pytest
from gapkit import (
    BRAND,
    FADL_CLUSTER,
    KIDS,
    MAIN_CLUSTER,
    PILLAR_ID,
    STORY,
    TABARAK,
    built_niche,
    edit_gap,
)
from support import FADL, MP3, FakeDfs, make_niche, make_serp

from contentlib import config, gap, gates, validate
from contentlib.errors import ApprovalRequired, UserFixableError
from contentlib.fetcher import Fetcher
from contentlib.store import read_csv, read_json, read_text, write_json

WEAK_RESULTS = [(f"https://plain{n}.net/some-page", "عنوان") for n in range(10)]


def by_keyword(state):
    return {record["keyword"]: record for record in state["records"]}


def test_competitor_keywords_become_proposals_checked_against_the_map(tmp_path):
    niche, _, fetcher = built_niche(tmp_path)

    state = gap.fetch(niche, fetcher, approve_cost=True)

    records = by_keyword(state)
    assert list(records) == [KIDS, TABARAK, STORY]  # found at both competitors first, then by volume
    assert {k: r["suggested_decision"] for k, r in records.items()} == {
        KIDS: "keep", TABARAK: f"merge → {FADL}", STORY: "keep"}
    kids = records[KIDS]
    assert (kids["input_type"], kids["search_volume"], kids["keyword_difficulty"]) == ("gap", 1300, 10)
    assert kids["classification"]["content_type"] == "blog_post" and len(kids["results"]) == 10
    assert state["found"] == {"competitor_keywords": 6, "already_covered": 2, "brand": 1, "low_volume": 0,
                              "over_cap": 0}
    assert state["competitors"] == ["rival-one.com", "rival-two.com"]


def test_every_proposal_says_who_ranks_and_where_it_would_go_in_the_map(tmp_path):
    niche, _, fetcher = built_niche(tmp_path)
    records = by_keyword(gap.fetch(niche, fetcher, approve_cost=True))

    assert records[KIDS]["extra"] == {"competitors": "rival-one.com; rival-two.com", "best_rank": 1,
                                      "pillar_id": PILLAR_ID, "cluster_id": MAIN_CLUSTER}
    assert records[TABARAK]["extra"] == {"competitors": "rival-one.com", "best_rank": 2,
                                         "pillar_id": PILLAR_ID, "cluster_id": FADL_CLUSTER}
    assert records[STORY]["extra"]["pillar_id"] == "" and records[STORY]["extra"]["cluster_id"] == ""


def test_fetch_leaves_the_decision_file_the_reports_and_the_state(tmp_path):
    niche, _, fetcher = built_niche(tmp_path)
    gap.fetch(niche, fetcher, approve_cost=True)

    rows = {row["keyword"]: row for row in read_csv(niche.paths.decisions / "gap.csv")}
    assert rows[TABARAK]["decision"] == f"merge → {FADL}" and rows[TABARAK]["shared_urls_with_head"] == "7"
    assert rows[KIDS]["competitors"] == "rival-one.com; rival-two.com" and rows[KIDS]["best_rank"] == "1"
    assert rows[KIDS]["pillar_id"] == PILLAR_ID and rows[STORY]["pillar_id"] == ""
    report = read_text(niche.paths.reports / "gap.md")
    assert "rival-one.com" in report and KIDS in report and "صفحة موجودة في الخريطة" in report
    assert "gap promote" in report and "approve gap" in report and "pillar_id" in report
    assert KIDS in read_text(niche.paths.reports / "gap-classification.md")
    stored = read_json(niche.paths.runs / "gap" / "records.json")
    assert [anchor["keyword"] for anchor in stored["anchors"]].count(FADL) == 1
    assert gates.approval(niche.paths, "gap") is None


def test_nothing_is_bought_before_the_cost_is_approved(tmp_path):
    niche, fake, fetcher = built_niche(tmp_path)

    with pytest.raises(ApprovalRequired, match="103 requests"):  # 2 competitors + up to 100 candidates + the hub
        gap.fetch(niche, fetcher)
    assert fake.calls == []

    gap.fetch(niche, fetcher, approve_cost=True)
    assert fake.count("gap") == 2 and fake.count("serp") == 4  # three candidates and the hub page
    bought = len(fake.calls)
    gap.fetch(niche, fetcher)  # everything is cached: nothing to approve and nothing to buy
    assert len(fake.calls) == bought


def test_estimate_says_what_a_run_would_buy_without_buying_it(tmp_path):
    niche, fake, fetcher = built_niche(tmp_path)

    plan = gap.estimate(niche, fetcher)

    assert plan.requests == 103 and "up to" in plan.detail and fake.calls == []
    assert gap.estimate(niche, fetcher, limit=10).requests == 23  # 2 competitors + up to 20 candidates + the hub
    with pytest.raises(UserFixableError, match="--limit"):
        gap.estimate(niche, fetcher, limit=0)


def test_a_cached_gap_is_estimated_exactly(tmp_path):
    niche, fake, fetcher = built_niche(tmp_path, thresholds={"approval_request_threshold": 3})
    for competitor in niche.competitors:
        fetcher.fetch_gap(competitor, config.GAP_LIMIT_PER_COMPETITOR)

    with pytest.raises(ApprovalRequired, match="4 requests"):
        gap.fetch(niche, fetcher)
    assert fake.count("serp") == 0


def test_known_brand_and_dismissed_keywords_are_left_out(tmp_path):
    niche, _, fetcher = built_niche(tmp_path, brand_terms=["rival-one", "أصحاب الجنة"])
    write_json(niche.paths.runs / "gap" / "dismissed.json", [KIDS])

    state = gap.fetch(niche, fetcher, approve_cost=True)

    assert list(by_keyword(state)) == [TABARAK]
    assert state["found"]["already_covered"] == 3 and state["found"]["brand"] == 2
    for keyword in (FADL, MP3, BRAND, KIDS, STORY):
        assert keyword not in by_keyword(state)


def test_only_the_strongest_candidates_are_kept_per_run(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "GAP_MAX_PROPOSALS", 2)
    niche, _, fetcher = built_niche(tmp_path)
    state = gap.fetch(niche, fetcher, approve_cost=True)
    assert list(by_keyword(state)) == [KIDS, TABARAK] and state["found"]["over_cap"] == 1
    assert "فوق حد" in read_text(niche.paths.reports / "gap.md")


def test_a_rerun_keeps_the_decisions_and_places_a_person_chose(tmp_path):
    niche, _, fetcher = built_niche(tmp_path)
    gap.fetch(niche, fetcher, approve_cost=True)
    edit_gap(niche, STORY, decision="not a fit", pillar_id=PILLAR_ID, cluster_id="stories")

    gap.fetch(niche, fetcher)

    story = {row["keyword"]: row for row in read_csv(niche.paths.decisions / "gap.csv")}[STORY]
    assert (story["decision"], story["pillar_id"], story["cluster_id"]) == ("not a fit", PILLAR_ID, "stories")


def test_settling_a_gap_keyword_by_hand_keeps_the_links_to_existing_pages(tmp_path):
    niche, fake, fetcher = built_niche(tmp_path)
    gap.fetch(niche, fetcher, approve_cost=True)
    calls = len(fake.calls)

    state = validate.set_override(niche, KIDS, "blog_post", "how_to", None, by="agent", reason="step by step pages",
                                  target=gap.GAP)

    records = by_keyword(state)
    assert records[KIDS]["classification"]["content_format"] == "how_to"
    assert records[TABARAK]["suggested_decision"] == f"merge → {FADL}"
    assert records[KIDS]["extra"]["competitors"] == "rival-one.com; rival-two.com"
    assert len(fake.calls) == calls


def test_groups_show_the_map_page_a_gap_keyword_joins(tmp_path):
    niche, _, fetcher = built_niche(tmp_path)

    found = {entry["head"]: entry for entry in validate.groups(gap.fetch(niche, fetcher, approve_cost=True))}

    assert set(found) == {FADL, KIDS, STORY}  # pages of the map that nothing joins are not listed
    assert found[FADL]["existing_page"] is True and found[FADL]["members"] == [{"keyword": TABARAK, "shared_urls": 7}]
    assert (found[FADL]["search_volume"], found[FADL]["content_type"], found[FADL]["content_format"]) == (
        5400, "blog_post", "guide")
    assert found[KIDS]["existing_page"] is False and found[KIDS]["members"] == []


def test_the_report_names_the_gap_commands(tmp_path):
    niche, fake, fetcher = built_niche(tmp_path)
    fake.serps[STORY] = make_serp(STORY, WEAK_RESULTS)

    state = gap.fetch(niche, fetcher, approve_cost=True)

    assert by_keyword(state)[STORY]["classification"]["status"] == "uncertain"
    report = read_text(niche.paths.reports / "gap.md")
    assert "content-agent gap onpage" in report and "validate onpage" not in report


def test_a_command_that_needs_a_gap_run_names_the_command_to_run(tmp_path):
    niche, _, _ = built_niche(tmp_path)
    with pytest.raises(UserFixableError, match="content-agent gap fetch"):
        validate.load_state(niche, gap.GAP)
    with pytest.raises(UserFixableError, match="content-agent validate run"):
        validate.load_state(make_niche(tmp_path / "empty"))


def test_the_gap_needs_a_map_and_competitors(tmp_path):
    niche = make_niche(tmp_path / "no-map")
    fetcher = Fetcher(niche, client_factory=FakeDfs)
    with pytest.raises(UserFixableError, match="topical-map.json"):
        gap.fetch(niche, fetcher, approve_cost=True)

    lonely, _, lonely_fetcher = built_niche(tmp_path / "no-rivals", competitors=[])
    with pytest.raises(UserFixableError, match="competitors"):
        gap.fetch(lonely, lonely_fetcher, approve_cost=True)


def test_a_failed_intersection_is_reported_and_the_run_goes_on(tmp_path):
    niche, fake, fetcher = built_niche(tmp_path)
    fake.fail = {"rival-one.com"}
    fake.ranked = {"rival-one.com": [row for row in fake.gaps["rival-one.com"] if row["keyword"] == KIDS]}

    state = gap.fetch(niche, fetcher, approve_cost=True)

    assert list(by_keyword(state)) == [KIDS, STORY]
    assert any("ranked keywords" in warning for warning in state["warnings"])
    assert "ranked keywords" in read_text(niche.paths.reports / "gap.md")
