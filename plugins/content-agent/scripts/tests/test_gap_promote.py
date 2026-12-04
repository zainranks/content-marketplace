import pytest
from gapkit import (
    FADL_ID,
    HUB_ID,
    KIDS,
    KIDS_ID,
    MAIN_CLUSTER,
    PILLAR_ID,
    STORY,
    STORY_CLUSTER,
    STORY_ID,
    TABARAK,
    approved_gap,
    built_niche,
    edit_gap,
)
from mapkit import cluster, map_of, page, pillar
from support import FADL, SLEEP, make_niche

from contentlib import applied, decisions, gap, gap_promote, gates, mapbuild, mapio
from contentlib.errors import GateNotApproved, UserFixableError
from contentlib.store import read_csv, read_json, read_text, write_csv

GAP_COLUMNS = [*decisions.VALIDATION_COLUMNS, *decisions.GAP_EXTRA_COLUMNS]


def fetched(tmp_path):
    niche, fake, fetcher = built_niche(tmp_path)
    gap.fetch(niche, fetcher, approve_cost=True)
    return niche, fake, fetcher


def stopped(niche) -> str:
    with pytest.raises(UserFixableError) as caught:
        gap_promote.precheck(niche, "gap")
    return str(caught.value)


def places(data) -> dict[str, tuple[str, str]]:
    return {found["id"]: (owner["id"], group["id"]) for owner, group, found in mapio.iter_pages(data)}


def map_rows(niche) -> dict[str, dict]:
    return {row["page_id"]: row for row in read_csv(niche.paths.decisions / "map.csv")}


# ---- before the approval
def test_a_new_page_needs_a_place_in_the_map_before_the_file_is_approved(tmp_path):
    niche, _, _ = fetched(tmp_path)

    message = stopped(niche)
    assert STORY in message and "pillar_id" in message
    assert KIDS not in message and TABARAK not in message  # placed by the script / merged into a page of the map

    edit_gap(niche, STORY, pillar_id="no-such-pillar", cluster_id="Not A Slug")
    message = stopped(niche)
    assert "no-such-pillar" in message and "Not A Slug" in message

    edit_gap(niche, STORY, pillar_id=PILLAR_ID, cluster_id=STORY_CLUSTER)
    gap_promote.precheck(niche, "gap")


def test_rows_that_are_not_new_pages_need_no_place(tmp_path):
    niche, _, _ = fetched(tmp_path)
    edit_gap(niche, STORY, decision="not a fit")
    gap_promote.precheck(niche, "gap")

    edit_gap(niche, KIDS, decision="")
    assert "empty" in stopped(niche)


def test_a_cluster_belongs_to_one_pillar(tmp_path):
    niche = make_niche(tmp_path)
    data = map_of(pillar("a", "a-hub", [cluster("a-main", [page("a-hub", "موضوع اول", role="hub")])]),
                  pillar("b", "b-hub", [cluster("b-main", [page("b-hub", "موضوع ثاني", role="hub")])]))
    mapio.save_map(niche.paths.topical_map, data, known_types=niche.known_types)
    base = {column: "" for column in GAP_COLUMNS} | {
        "input_type": "gap", "content_type": "blog_post", "content_format": "guide", "status": "clear",
        "decision": "keep", "pillar_id": "a"}
    rows = [{**base, "keyword": "كلمة اولى", "cluster_id": "b-main"},
            {**base, "keyword": "كلمة ثانية", "cluster_id": "fresh"},
            {**base, "keyword": "كلمة ثالثة", "cluster_id": "fresh", "pillar_id": "b"}]
    write_csv(niche.paths.decisions / "gap.csv", rows, GAP_COLUMNS)

    message = stopped(niche)

    assert "'كلمة اولى'" in message and "b-main" in message
    assert "'كلمة ثالثة'" in message and "fresh" in message
    assert "'كلمة ثانية'" not in message
    with pytest.raises(UserFixableError, match="a-main"):
        gap_promote.place(niche, "كلمة ثانية", "b", "a-main", by="agent", reason="belongs with the second topic")


def test_the_check_needs_the_gap_file(tmp_path):
    niche, _, _ = built_niche(tmp_path)
    assert "gap fetch" in stopped(niche)


# ---- giving a new page its place
def test_unplaced_lists_the_new_pages_still_waiting_for_a_place(tmp_path):
    niche, _, _ = fetched(tmp_path)
    assert gap_promote.unplaced(niche) == [STORY]

    edit_gap(niche, STORY, decision="not a fit")
    assert gap_promote.unplaced(niche) == []

    edit_gap(niche, KIDS, cluster_id="")
    assert gap_promote.unplaced(niche) == [KIDS]


def test_place_writes_a_checked_place_into_the_file_and_logs_who_chose_it(tmp_path):
    niche, _, _ = fetched(tmp_path)

    row = gap_promote.place(niche, STORY, PILLAR_ID, STORY_CLUSTER, by="agent", reason="a story told in the surah")

    assert (row["keyword"], row["pillar_id"], row["cluster_id"]) == (STORY, PILLAR_ID, STORY_CLUSTER)
    stored = {entry["keyword"]: entry for entry in read_csv(niche.paths.decisions / "gap.csv")}
    assert (stored[STORY]["pillar_id"], stored[STORY]["cluster_id"], stored[STORY]["decision"]) == (
        PILLAR_ID, STORY_CLUSTER, "keep")
    assert stored[KIDS]["cluster_id"] == MAIN_CLUSTER  # the other rows are left as they were
    assert gap_promote.unplaced(niche) == []
    gap_promote.precheck(niche, "gap")
    log = read_json(niche.paths.runs / "gap" / "placements.json")
    assert [(e["keyword"], e["pillar_id"], e["cluster_id"], e["by"], e["reason"]) for e in log] == [
        (STORY, PILLAR_ID, STORY_CLUSTER, "agent", "a story told in the surah")]


def test_place_refuses_what_the_approval_would_refuse(tmp_path):
    niche, _, _ = fetched(tmp_path)
    before = read_text(niche.paths.decisions / "gap.csv")

    with pytest.raises(UserFixableError, match="no-such-pillar"):
        gap_promote.place(niche, STORY, "no-such-pillar", STORY_CLUSTER, by="agent", reason="x")
    with pytest.raises(UserFixableError, match="Not A Slug"):
        gap_promote.place(niche, STORY, PILLAR_ID, "Not A Slug", by="agent", reason="x")
    with pytest.raises(UserFixableError, match="not in"):
        gap_promote.place(niche, "كلمة مش في الملف", PILLAR_ID, STORY_CLUSTER, by="agent", reason="x")
    with pytest.raises(UserFixableError, match="--reason"):
        gap_promote.place(niche, STORY, PILLAR_ID, STORY_CLUSTER, by="agent", reason=" ")
    with pytest.raises(UserFixableError, match="--by"):
        gap_promote.place(niche, STORY, PILLAR_ID, STORY_CLUSTER, by="", reason="x")

    assert read_text(niche.paths.decisions / "gap.csv") == before
    assert not (niche.paths.runs / "gap" / "placements.json").exists()


def test_placing_a_page_reopens_an_approved_gap_file(tmp_path):
    niche, _, _ = approved_gap(tmp_path)
    gap_promote.place(niche, STORY, PILLAR_ID, MAIN_CLUSTER, by="Khaled", reason="it belongs with the main pages")
    assert gates.approval(niche.paths, "gap") is None


# ---- after the approval
def test_promote_waits_for_the_gap_approval(tmp_path):
    niche, _, _ = fetched(tmp_path)
    with pytest.raises(GateNotApproved):
        gap_promote.promote(niche, by="Khaled")
    with pytest.raises(UserFixableError, match="--by"):
        gap_promote.promote(niche, by=" ")


def test_promote_adds_the_new_pages_as_proposed_and_joins_the_merged_keywords(tmp_path):
    niche, _, _ = approved_gap(tmp_path)

    summary = gap_promote.promote(niche, by="Khaled")

    data = mapio.load_map(niche.paths.topical_map)
    kids = mapio.find_page(data, KIDS_ID)
    assert (kids["status"], kids["source"], kids["role"], kids["url"]) == ("proposed", "gap", "supporting", None)
    assert kids["search_volume"] == 1300 and kids["keyword_difficulty"] == 10
    found = kids["classification"]
    assert (found["content_type"], found["featured_snippet"]) == ("blog_post", "none") and found["confidence"] > 0
    assert [(e["from"], e["to"], e["by"]) for e in kids["history"]] == [("", "proposed", "Khaled")]
    assert "rival-one.com" in kids["history"][0]["note"]
    assert HUB_ID in kids["links_to"] and KIDS_ID in mapio.find_page(data, HUB_ID)["links_to"]
    assert places(data)[KIDS_ID] == (PILLAR_ID, MAIN_CLUSTER)
    assert places(data)[STORY_ID] == (PILLAR_ID, STORY_CLUSTER)
    fadl = mapio.find_page(data, FADL_ID)
    assert fadl["secondary_keywords"] == [SLEEP, TABARAK] and fadl["status"] == "planned"
    assert summary == {"added": [KIDS_ID, STORY_ID], "joined": {FADL_ID: [TABARAK]}, "dismissed": []}


def test_promote_mirrors_the_change_into_the_map_file_and_reopens_its_gate(tmp_path):
    niche, _, _ = approved_gap(tmp_path)
    assert gates.approval(niche.paths, "map") is not None

    gap_promote.promote(niche, by="Khaled")

    rows = map_rows(niche)
    kids, story = rows[KIDS_ID], rows[STORY_ID]
    assert (kids["main_keyword"], kids["source"], kids["role"], kids["decision"]) == (KIDS, "gap", "supporting", "keep")
    assert (kids["pillar_id"], kids["cluster_id"], kids["pillar_title"]) == (PILLAR_ID, MAIN_CLUSTER, "سورة الملك")
    assert (kids["search_volume"], kids["content_type"], kids["content_format"]) == ("1300", "blog_post", "guide")
    assert (story["cluster_id"], story["cluster_title"]) == (STORY_CLUSTER, STORY)
    assert rows[FADL_ID]["secondary_keywords"] == f"{SLEEP} | {TABARAK}"
    assert mapbuild.check_rows(list(rows.values()), niche) == []
    assert gates.approval(niche.paths, "map") is None  # a person reviews the new rows before the next build


def test_promote_can_be_repeated_without_duplicating_anything(tmp_path):
    niche, _, _ = approved_gap(tmp_path)
    gap_promote.promote(niche, by="Khaled")
    before = read_text(niche.paths.topical_map), read_text(niche.paths.decisions / "map.csv")

    again = gap_promote.promote(niche, by="Khaled")

    assert again == {"added": [], "joined": {}, "dismissed": []}
    assert (read_text(niche.paths.topical_map), read_text(niche.paths.decisions / "map.csv")) == before


def test_a_promote_that_stopped_halfway_is_completed_by_the_next_one(tmp_path):
    niche, _, _ = approved_gap(tmp_path)
    untouched = read_text(niche.paths.decisions / "map.csv")
    gap_promote.promote(niche, by="Khaled")
    (niche.paths.decisions / "map.csv").write_text(untouched, encoding="utf-8")  # the mirror never got written

    gap_promote.promote(niche, by="Khaled")

    rows = map_rows(niche)
    assert KIDS_ID in rows and STORY_ID in rows and TABARAK in rows[FADL_ID]["secondary_keywords"]


def test_dismissed_keywords_are_remembered_and_not_proposed_again(tmp_path):
    niche, _, fetcher = fetched(tmp_path)
    edit_gap(niche, KIDS, decision="not a fit")
    edit_gap(niche, STORY, decision="drop (wrong intent)")
    gates.approve(niche.paths, "gap", by="Khaled")

    summary = gap_promote.promote(niche, by="Khaled")

    assert summary == {"added": [], "joined": {FADL_ID: [TABARAK]}, "dismissed": [KIDS, STORY]}
    assert gap.dismissed(niche) == [KIDS, STORY]
    assert gap.fetch(niche, fetcher)["records"] == []
    assert gap.dismissed(niche) == [KIDS, STORY]


def test_promote_refuses_a_place_that_no_longer_exists(tmp_path):
    niche, _, _ = fetched(tmp_path)
    edit_gap(niche, STORY, pillar_id="gone", cluster_id=STORY_CLUSTER)
    gates.approve(niche.paths, "gap", by="Khaled")  # recorded without the check the command runs
    before = read_text(niche.paths.topical_map)

    with pytest.raises(UserFixableError, match="gone"):
        gap_promote.promote(niche, by="Khaled")

    assert read_text(niche.paths.topical_map) == before


def test_promote_needs_the_map_file_it_mirrors_into(tmp_path):
    niche, _, _ = approved_gap(tmp_path)
    (niche.paths.decisions / "map.csv").unlink()
    with pytest.raises(UserFixableError, match="map.csv"):
        gap_promote.promote(niche, by="Khaled")
    assert mapio.find_page(mapio.load_map(niche.paths.topical_map), KIDS_ID) is None


# ---- the map afterwards
def test_the_next_approved_map_build_turns_proposed_pages_into_planned(tmp_path):
    niche, _, _ = approved_gap(tmp_path)
    gap_promote.promote(niche, by="Khaled")
    proposed = mapio.find_page(mapio.load_map(niche.paths.topical_map), KIDS_ID)
    gates.approve(niche.paths, "map", by="Mona")

    built = mapbuild.build_map(niche)

    kids = mapio.find_page(built, KIDS_ID)
    assert kids["status"] == "planned" and kids["source"] == "gap"
    assert [(e["from"], e["to"], e["by"]) for e in kids["history"]] == [
        ("", "proposed", "Khaled"), ("proposed", "planned", "Mona")]
    assert kids["classification"] == proposed["classification"]  # what the gap measured is kept
    assert mapio.find_page(built, FADL_ID)["secondary_keywords"] == [SLEEP, TABARAK]
    assert mapio.find_page(built, FADL_ID)["history"] == []  # pages that were already planned do not move


def test_a_new_map_draft_keeps_the_gap_pages_and_the_joined_keywords(tmp_path):
    niche, _, _ = approved_gap(tmp_path)
    gap_promote.promote(niche, by="Khaled")

    mapbuild.write_draft(niche)

    rows = map_rows(niche)
    assert (rows[KIDS_ID]["source"], rows[KIDS_ID]["cluster_id"]) == ("gap", MAIN_CLUSTER)
    assert rows[STORY_ID]["cluster_id"] == STORY_CLUSTER
    assert rows[FADL_ID]["secondary_keywords"] == f"{SLEEP} | {TABARAK}"
    assert mapbuild.check_rows(list(rows.values()), niche) == []


def test_keywords_dropped_in_the_map_file_are_not_proposed_again(tmp_path):
    niche, _, fetcher = approved_gap(tmp_path)
    gap_promote.promote(niche, by="Khaled")
    rows = [{**row, "decision": "drop"} if row["page_id"] == KIDS_ID else row for row in map_rows(niche).values()]
    write_csv(niche.paths.decisions / "map.csv", rows, mapbuild.MAP_COLUMNS)
    gates.approve(niche.paths, "map", by="Mona")
    mapio.save_map(niche.paths.topical_map, mapbuild.build_map(niche), known_types=niche.known_types)
    assert mapio.find_page(mapio.load_map(niche.paths.topical_map), KIDS_ID) is None

    state = gap.fetch(niche, fetcher)

    assert KIDS not in [record["keyword"] for record in state["records"]]
    assert FADL in [anchor["keyword"] for anchor in state["anchors"]]


def test_promote_records_the_approved_gap_file_it_applied(tmp_path):
    niche, _, _ = approved_gap(tmp_path)
    assert applied.is_due(niche, "gap_promote") is True
    gap_promote.promote(niche, by="Khaled")
    assert applied.is_due(niche, "gap_promote") is False
