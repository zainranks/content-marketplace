"""`map from-import`: decisions on secondary rows (code review H2) and page ids across re-imports (H6)."""
import pytest
from test_mapimport import build, map_pages, sheet_page, vrow

from contentlib import decisions, gates, mapimport, mapio
from contentlib.errors import UserFixableError
from contentlib.store import write_csv, write_json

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


def test_a_keyword_that_is_another_page_s_main_keyword_is_never_also_its_secondary(tmp_path):
    """Older imports list a page's main keyword among an earlier page's secondaries (one validation row)."""
    pages = [sheet_page("Courses#2", "online quran course", "Quran", secondary=["tajweed course", "quran classes"]),
             sheet_page("Courses#3", "tajweed course", "Quran")]
    niche = build(tmp_path, pages=pages, rows=[vrow("online quran course", "keep"), vrow("tajweed course", "keep"),
                                               vrow("quran classes", "keep", input_type="secondary")])
    mapimport.run(niche)
    found = map_pages(niche)
    assert sorted(found) == ["online quran course", "tajweed course"]
    assert found["online quran course"]["secondary_keywords"] == ["quran classes"]


# ---- page ids stay with their page across re-imports (H6)

SURAH, PICTURE = "سورة الملك", "صورة الملك"  # both transliterate to swra-almlk
ONLINE_URL = "https://example.com/courses/online/"


def reimport(niche, pages, rows=None):
    """The person re-imports a changed sheet, re-approves validation and rebuilds the map."""
    write_json(niche.paths.import_json, {"source": "m.xlsx", "imported_at": "2026-12-09", "pages": pages})
    write_csv(niche.paths.decisions / "validation.csv", rows or [vrow(p["main_keyword"], "keep") for p in pages],
              decisions.VALIDATION_COLUMNS)
    gates.approve(niche.paths, "validation", by="Sara")
    mapimport.run(niche)


def ids_and_status(niche):
    return {keyword: (page["id"], page["status"]) for keyword, page in map_pages(niche).items()}


def set_status(niche, page_id, status):
    data = mapio.set_status(mapio.load_map(niche.paths.topical_map), page_id, status, by="Sara")
    mapio.save_map(niche.paths.topical_map, data, known_types=niche.known_types)


def test_colliding_slugs_get_two_distinct_ids(tmp_path):
    pages = [sheet_page("Blog#2", SURAH, "c"), sheet_page("Blog#3", PICTURE, "c")]
    niche = build(tmp_path, pages=pages)
    mapimport.run(niche)
    assert ids_and_status(niche) == {SURAH: ("swra-almlk", "planned"), PICTURE: ("swra-almlk-2", "planned")}


def test_a_reordered_sheet_with_a_dropped_page_keeps_every_surviving_id_and_status(tmp_path):
    surah, picture = sheet_page("Blog#2", SURAH, "c"), sheet_page("Blog#3", PICTURE, "c")
    other, gone = sheet_page("Blog#4", "tafsir", "c"), sheet_page("Blog#5", "gone page", "c")
    niche = build(tmp_path, pages=[surah, picture, other, gone])
    mapimport.run(niche)
    set_status(niche, "swra-almlk", "briefed")
    set_status(niche, "tafsir", "briefed")
    before = ids_and_status(niche)
    reimport(niche, [other, picture, surah])
    after = ids_and_status(niche)
    assert after == {k: v for k, v in before.items() if k != "gone page"}
    assert after[SURAH] == ("swra-almlk", "briefed")


def test_the_page_that_kept_a_suffix_keeps_it_when_the_first_collider_is_dropped(tmp_path):
    surah, picture = sheet_page("Blog#2", SURAH, "c"), sheet_page("Blog#3", PICTURE, "c")
    niche = build(tmp_path, pages=[surah, picture])
    mapimport.run(niche)
    set_status(niche, "swra-almlk-2", "briefed")
    reimport(niche, [picture])
    assert ids_and_status(niche) == {PICTURE: ("swra-almlk-2", "briefed")}


def test_a_new_page_never_takes_an_id_another_page_already_has(tmp_path):
    niche = build(tmp_path, pages=[sheet_page("Blog#2", SURAH, "c")])
    mapimport.run(niche)
    reimport(niche, [sheet_page("Blog#2", PICTURE, "c"), sheet_page("Blog#3", SURAH, "c")])
    assert ids_and_status(niche) == {SURAH: ("swra-almlk", "planned"), PICTURE: ("swra-almlk-2", "planned")}


def test_a_page_whose_keyword_was_renamed_keeps_its_id_by_its_url(tmp_path):
    live = sheet_page("Courses#2", "online quran course", "Quran", ONLINE_URL, "existing")
    niche = build(tmp_path, pages=[live])
    mapimport.run(niche)
    reimport(niche, [{**live, "main_keyword": "quran lessons online"}])
    assert ids_and_status(niche) == {"quran lessons online": ("online-quran-course", "needs_rewrite")}


def test_a_briefed_page_whose_keyword_was_renamed_goes_back_to_be_briefed_again(tmp_path):
    live = sheet_page("Courses#2", "online quran course", "Quran", ONLINE_URL, "existing")
    niche = build(tmp_path, pages=[live])
    mapimport.run(niche)
    set_status(niche, "online-quran-course", "briefed")
    reimport(niche, [{**live, "main_keyword": "quran lessons online"}])
    assert ids_and_status(niche) == {"quran lessons online": ("online-quran-course", "needs_rewrite")}
    last = map_pages(niche)["quran lessons online"]["history"][-1]
    assert last["from"] == "briefed" and "online quran course" in last["note"]


def test_a_written_page_without_a_url_renamed_in_the_sheet_is_refused_not_silently_replaced(tmp_path):
    niche = build(tmp_path, pages=[sheet_page("Blog#2", SURAH, "c")])
    mapimport.run(niche)
    set_status(niche, "swra-almlk", "briefed")
    set_status(niche, "swra-almlk", "written")
    with pytest.raises(UserFixableError, match="swra-almlk \\(written\\)"):
        reimport(niche, [sheet_page("Blog#2", PICTURE, "c")])


def test_a_briefed_page_whose_keyword_did_not_change_keeps_its_status(tmp_path):
    niche = build(tmp_path, pages=[sheet_page("Blog#2", SURAH, "c")])
    mapimport.run(niche)
    set_status(niche, "swra-almlk", "briefed")
    reimport(niche, [sheet_page("Blog#2", SURAH, "c")])
    assert ids_and_status(niche) == {SURAH: ("swra-almlk", "briefed")}
