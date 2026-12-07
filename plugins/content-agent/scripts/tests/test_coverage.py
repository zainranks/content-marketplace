from covkit import TODAY, scenario_map, write_draft, write_scenario
from support import make_niche

from contentlib import coverage, mapio


def audit(tmp_path, **kwargs):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    return niche, coverage.build_audit(niche, mapio.load_map(niche.paths.topical_map), today=TODAY, **kwargs)


def test_coverage_per_pillar_and_overall(tmp_path):
    _, found = audit(tmp_path)
    mulk, yasin = found["coverage"]["pillars"]
    assert mulk["id"] == "mulk" and mulk["total"] == 5
    assert mulk["by_status"]["published"] == 2 and mulk["by_status"]["written"] == 1
    assert mulk["written_share"] == 0.6 and mulk["published_share"] == 0.4
    assert mulk["hub"] == {"id": "mulk-hub", "status": "published"}
    assert yasin["written_share"] == 0.0 and yasin["hub"]["status"] == "proposed"
    overall = found["coverage"]["overall"]
    assert overall["total"] == 7 and overall["written_share"] == 0.43 and overall["published_share"] == 0.29


def test_missing_pages_are_ordered_by_priority(tmp_path):
    _, found = audit(tmp_path)
    assert [p["id"] for p in found["missing_pages"]] == ["sleep", "text-page", "yasin-hub", "yasin-fadl"]
    assert found["missing_pages"][0]["status"] == "planned" and found["missing_pages"][0]["pillar_id"] == "mulk"


def test_links_broken_missing_waiting_and_orphans(tmp_path):
    _, found = audit(tmp_path)
    links = found["links"]
    assert links["drafts_checked"] == 2
    assert links["broken"] == [{"page": "fadl", "target": "ghost"}]
    assert links["missing"] == [{"page": "tafsir", "target": "fadl"}]
    assert links["waiting"] == [{"page": "fadl", "target": "tafsir", "target_status": "written"}]
    assert links["orphans"] == ["text-page"]


def test_pages_without_a_draft_are_not_link_checked(tmp_path):
    niche = make_niche(tmp_path)
    write_scenario(niche, with_drafts=False)
    found = coverage.build_audit(niche, mapio.load_map(niche.paths.topical_map), today=TODAY)
    assert found["links"]["drafts_checked"] == 0 and found["links"]["broken"] == []


def test_a_draft_that_has_every_planned_link_is_not_missing_any(tmp_path):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    write_draft(niche, "tafsir", ["mulk-hub", "fadl"])
    found = coverage.build_audit(niche, mapio.load_map(niche.paths.topical_map), today=TODAY)
    assert found["links"]["missing"] == []


def test_stale_classifications_use_the_niche_threshold(tmp_path):
    _, found = audit(tmp_path)
    assert [s["id"] for s in found["stale"]] == ["yasin-fadl"] and found["stale"][0]["age_days"] == 337
    niche = make_niche(tmp_path / "other", thresholds={"classification_max_age_days": 0})
    write_scenario(niche)
    again = coverage.build_audit(niche, mapio.load_map(niche.paths.topical_map), today=TODAY)
    assert len(again["stale"]) == 7


def test_without_recheck_the_audit_counts_pages_due_and_names_the_command(tmp_path):
    _, found = audit(tmp_path)
    shift = found["intent_shift"]
    assert shift["checked"] is False and shift["due"] == 3
    assert shift["command"] == "content-agent coverage audit --recheck-serp"


def test_a_page_whose_serp_is_younger_than_the_cache_life_is_not_due(tmp_path):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    data = mapio.load_map(niche.paths.topical_map)
    fadl = mapio.find_page(data, "fadl")
    data = mapio.update_page(data, "fadl", {"classification": {**fadl["classification"], "classified_at": TODAY}})
    found = coverage.build_audit(niche, data, today=TODAY)
    assert found["intent_shift"]["due"] == 2
    assert [p["id"] for p in coverage.recheck_candidates(data, TODAY, 30)] == ["mulk-hub", "tafsir"]


def test_audit_is_deterministic_and_does_not_change_its_input(tmp_path):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    data = mapio.load_map(niche.paths.topical_map)
    before = repr(data)
    assert coverage.build_audit(niche, data, today=TODAY) == coverage.build_audit(niche, data, today=TODAY)
    assert repr(data) == before and scenario_map()["niche"] == data["niche"]
