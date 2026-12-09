"""`map from-import`: decisions on secondary rows (code review H2) and page ids across re-imports (H6)."""
import pytest
from test_mapimport import build, map_pages, sheet_page, vrow

from contentlib import mapimport

# ---- approved decisions on secondary rows (H2)


@pytest.mark.parametrize("decision", ["separate page", "different page type"])
def test_a_secondary_decided_as_its_own_page_becomes_one_and_leaves_its_sheet_page(tmp_path, decision):
    secondary = ["quran for kids", "learn quran online"]
    pages = [sheet_page("Courses#2", "online quran course", "Quran", secondary=secondary)]
    rows = [vrow("online quran course", "keep"), vrow("quran for kids", decision, input_type="secondary"),
            vrow("learn quran online", "merge → online quran course", input_type="secondary")]
    niche = build(tmp_path, pages=pages, rows=rows)
    mapimport.run(niche)
    found = map_pages(niche)
    assert sorted(found) == ["online quran course", "quran for kids"]
    assert found["online quran course"]["secondary_keywords"] == ["learn quran online"]
    assert found["quran for kids"]["secondary_keywords"] == []
    by_keyword = {r["main_keyword"]: r for r in mapimport.rows_from_import(niche)}
    assert (by_keyword["quran for kids"]["pillar_title"], by_keyword["quran for kids"]["cluster_title"]) == (
        "Courses", "Quran")


def test_a_secondary_merged_into_another_page_belongs_to_that_page_only(tmp_path):
    pages = [sheet_page("Courses#2", "online quran course", "Quran", secondary=["tajweed rules"]),
             sheet_page("Courses#3", "tajweed course", "Quran")]
    rows = [vrow("online quran course", "keep"), vrow("tajweed course", "keep"),
            vrow("tajweed rules", "merge → tajweed course", input_type="secondary")]
    niche = build(tmp_path, pages=pages, rows=rows)
    mapimport.run(niche)
    found = map_pages(niche)
    assert found["online quran course"]["secondary_keywords"] == []
    assert found["tajweed course"]["secondary_keywords"] == ["tajweed rules"]


def test_a_secondary_kept_or_merged_into_its_own_page_stays_there(tmp_path):
    pages = [sheet_page("Courses#2", "online quran course", "Quran", secondary=["quran classes", "learn quran"])]
    rows = [vrow("online quran course", "keep"), vrow("quran classes", "keep", input_type="secondary"),
            vrow("learn quran", "merge → online quran course", input_type="secondary")]
    niche = build(tmp_path, pages=pages, rows=rows)
    mapimport.run(niche)
    assert sorted(map_pages(niche)["online quran course"]["secondary_keywords"]) == ["learn quran", "quran classes"]


def test_a_page_may_merge_into_a_secondary_that_became_its_own_page(tmp_path):
    pages = [sheet_page("Courses#2", "online quran course", "Quran", secondary=["quran for kids"]),
             sheet_page("Courses#3", "kids quran", "Quran")]
    rows = [vrow("online quran course", "keep"), vrow("kids quran", "merge → quran for kids"),
            vrow("quran for kids", "separate page", input_type="secondary")]
    niche = build(tmp_path, pages=pages, rows=rows)
    mapimport.run(niche)
    found = map_pages(niche)
    assert sorted(found) == ["online quran course", "quran for kids"]
    assert found["quran for kids"]["secondary_keywords"] == ["kids quran"]


def test_a_secondary_merged_into_a_head_that_loses_the_survivor_vote_is_not_lost(tmp_path):
    """The group's survivor is the page whose URL ranks; what was merged into the named target moves with it."""
    live = "https://example.com/courses/tajweed/"
    pages = [sheet_page("Courses#2", "online quran course", "Quran", secondary=["quran rules"]),
             sheet_page("Courses#3", "tajweed course", "Quran", live, "existing"),
             sheet_page("Courses#4", "makharij", "Quran")]
    rows = [vrow("online quran course", "keep"), vrow("tajweed course", "merge → makharij"), vrow("makharij", "keep"),
            vrow("quran rules", "merge → makharij", input_type="secondary")]
    recs = [{"keyword": "tajweed course", "input_type": "main", "page_ref": "Courses#3",
             "results": [{"position": 1, "url": live}]}]
    niche = build(tmp_path, pages=pages, rows=rows, records=recs)
    mapimport.run(niche)
    found = map_pages(niche)
    assert sorted(found) == ["online quran course", "tajweed course"]
    assert found["online quran course"]["secondary_keywords"] == []
    assert set(found["tajweed course"]["secondary_keywords"]) == {"makharij", "quran rules"}
