import pytest
from mapkit import cluster, map_of, page, pillar

from contentlib import decisions, gates, inventory, mapbuild, mapio
from contentlib.errors import GateNotApproved, UserFixableError
from contentlib.niche import load_niche
from contentlib.store import read_csv, write_csv, write_json
from contentlib.textutils import slugify_ascii

NICHE_MD = """---
name: quran
domain: example.com
language_code: ar
location_code: 2818
supported_types: [blog_post, hub, text_page]
custom_types:
  - id: text_page
    label: صفحة نص
    intent: informational
---
# Niche
"""
PILLAR = "سورة الملك"
PILLAR_ID = slugify_ascii(PILLAR)


def vrow(keyword, decision, **cells):
    base = {
        "keyword": keyword, "input_type": "main", "search_volume": "1000", "keyword_difficulty": "10",
        "intent": "informational", "content_type": "blog_post", "content_format": "guide",
        "content_angle": "", "confidence": "0.8", "status": "clear", "group": keyword,
        "shared_urls_with_head": "10", "flags": "", "suggested_decision": decision, "decision": decision,
        "final_type": "", "final_format": "", "final_angle": "", "reviewer_notes": "",
    }
    return {**base, **cells}


PLAN_EXAMPLE = [
    vrow("فضل سورة الملك", "keep", search_volume="5400", keyword_difficulty="12"),
    vrow("فضل قراءة سورة الملك قبل النوم", "merge → فضل سورة الملك", input_type="secondary", search_volume="300"),
    vrow("سورة الملك مكتوبة", "different page type", final_type="text_page", search_volume="2000"),
    vrow("تفسير سورة الملك", "separate page", final_format="what_is", search_volume="1800"),
]
RECORDS = [{"keyword": "فضل سورة الملك", "classification": {
    "serp_features": ["people_also_ask"], "featured_snippet": "paragraph", "classified_at": "2026-12-01"}}]


def make_niche(tmp_path, rows=None, records=RECORDS, approve=True):
    (tmp_path / "niche.md").write_text(NICHE_MD, encoding="utf-8")
    niche = load_niche(tmp_path)
    write_csv(niche.paths.decisions / "validation.csv", rows or PLAN_EXAMPLE, decisions.VALIDATION_COLUMNS)
    if records is not None:
        write_json(niche.paths.runs / "validation" / "records.json", {"records": records})
    if approve:
        gates.approve(niche.paths, "validation", by="K")
    return niche


def by_keyword(rows):
    return {r["main_keyword"]: r for r in rows}


def test_draft_follows_the_worked_example(tmp_path):
    rows = mapbuild.draft_rows(make_niche(tmp_path))
    assert len(rows) == 4
    kw = by_keyword(rows)
    placeholder = next(r for r in rows if r["role"] == "hub")
    assert placeholder["page_id"] == f"{PILLAR_ID}-hub"
    assert placeholder["main_keyword"] == PILLAR and placeholder["content_type"] == "hub"
    assert placeholder["source"] == "manual" and "placeholder" in placeholder["notes"].lower()
    assert placeholder["content_format"] == "" and placeholder["decision"] == "keep"
    fadl = kw["فضل سورة الملك"]
    assert fadl["page_id"] == slugify_ascii("فضل سورة الملك")
    assert fadl["pillar_id"] == PILLAR_ID and fadl["pillar_title"] == PILLAR
    assert fadl["cluster_title"] == "فضل"
    assert fadl["cluster_id"] == f"{PILLAR_ID}-{slugify_ascii('فضل')}"
    assert fadl["secondary_keywords"] == "فضل قراءة سورة الملك قبل النوم"
    assert fadl["search_volume"] == "5400" and fadl["source"] == "input" and fadl["decision"] == "keep"
    assert (fadl["role"], kw["تفسير سورة الملك"]["role"], kw["سورة الملك مكتوبة"]["role"]) == (
        "core", "supporting", "core")
    assert kw["سورة الملك مكتوبة"]["content_type"] == "text_page" and kw["سورة الملك مكتوبة"]["content_format"] == ""
    assert set(rows[0]) == set(mapbuild.MAP_COLUMNS)


def test_a_page_named_exactly_like_the_pillar_becomes_the_hub(tmp_path):
    rows = [vrow("سورة الملك", "keep", search_volume="9000"), vrow("فضل سورة الملك", "keep"),
            vrow("تفسير سورة الملك", "keep")]
    drafted = mapbuild.draft_rows(make_niche(tmp_path, rows))
    assert len(drafted) == 3
    hubs = [r for r in drafted if r["role"] == "hub"]
    assert [h["main_keyword"] for h in hubs] == ["سورة الملك"]
    assert hubs[0]["cluster_id"] == f"{PILLAR_ID}-main" and hubs[0]["source"] == "input"


def test_leftover_pages_go_to_a_general_pillar_with_its_own_hub(tmp_path):
    rows = [vrow("فضل سورة الملك", "keep"), vrow("تفسير سورة الملك", "keep"), vrow("حكم الصيام", "keep")]
    drafted = mapbuild.draft_rows(make_niche(tmp_path, rows))
    general = [r for r in drafted if r["pillar_id"] == "general"]
    assert {r["role"] for r in general} == {"hub", "core"} and len(general) == 2
    assert {r["cluster_id"] for r in general if r["role"] != "hub"} == {"general-misc"}
    assert any(r["page_id"] == "general-hub" for r in general)


def test_page_ids_are_unique(tmp_path):
    rows = [vrow("ظ", "keep"), vrow("ز", "keep"), vrow("z", "keep")]  # three keywords, one slug
    ids = [r["page_id"] for r in mapbuild.draft_rows(make_niche(tmp_path, rows)) if r["role"] != "hub"]
    assert ids == ["z", "z-2", "z-3"]


def test_ids_of_pages_already_in_the_map_are_kept(tmp_path):
    niche = make_niche(tmp_path)
    existing = map_of(pillar("old", "my-custom-id", [cluster("old-c", [page("my-custom-id", "فضل  سورة الملك")])]))
    mapio.save_map(niche.paths.topical_map, existing)
    kw = by_keyword(mapbuild.draft_rows(niche))
    assert kw["فضل سورة الملك"]["page_id"] == "my-custom-id"


def test_hub_type_falls_back_to_the_default_type_when_the_niche_has_no_hub(tmp_path):
    (tmp_path / "niche.md").write_text(NICHE_MD.replace("[blog_post, hub, text_page]", "[blog_post, text_page]"),
                                       encoding="utf-8")
    niche = load_niche(tmp_path)
    write_csv(niche.paths.decisions / "validation.csv", PLAN_EXAMPLE, decisions.VALIDATION_COLUMNS)
    gates.approve(niche.paths, "validation", by="K")
    placeholder = next(r for r in mapbuild.draft_rows(niche) if r["role"] == "hub")
    assert (placeholder["content_type"], placeholder["content_format"]) == ("blog_post", "guide")


def test_existing_urls_come_from_the_inventory(tmp_path):
    niche = make_niche(tmp_path)
    inventory.save_inventory(niche, [
        {"url": "https://example.com/فضل-سورة-الملك/", "slug": "فضل-سورة-الملك", "title": "", "lastmod": ""}])
    kw = by_keyword(mapbuild.draft_rows(niche))
    assert kw["فضل سورة الملك"]["existing_url"] == "https://example.com/فضل-سورة-الملك/"
    assert kw["تفسير سورة الملك"]["existing_url"] == ""


def test_draft_needs_the_validation_gate(tmp_path):
    with pytest.raises(GateNotApproved):
        mapbuild.draft_rows(make_niche(tmp_path, approve=False))


def test_redraft_keeps_human_edits_adds_new_pages_and_drops_removed_ones(tmp_path):
    niche = make_niche(tmp_path)
    first = mapbuild.draft_rows(niche)
    edited = []
    for row in first:
        if row["main_keyword"] == "فضل سورة الملك":
            row = {**row, "pillar_title": "سورة الملك الكريمة", "role": "hub", "notes": "mine",
                   "related_pages": "x", "existing_url": "https://example.com/a", "decision": "drop"}
        edited.append(row)
    manual = {**first[0], "page_id": "my-manual", "main_keyword": "صفحة يدوية", "source": "manual", "role": "core",
              "pillar_id": "manual-pillar", "cluster_id": "manual-pillar-c"}
    write_csv(niche.paths.decisions / "map.csv", [*edited, manual], mapbuild.MAP_COLUMNS)

    new_rows = [*PLAN_EXAMPLE[:4], vrow("فوائد سورة الملك", "keep")]
    # the second run no longer approves "تفسير سورة الملك"
    new_rows[3] = vrow("تفسير سورة الملك", "drop (no volume)")
    write_csv(niche.paths.decisions / "validation.csv", new_rows, decisions.VALIDATION_COLUMNS)
    gates.approve(niche.paths, "validation", by="K")

    second = by_keyword(mapbuild.draft_rows(niche))
    fadl = second["فضل سورة الملك"]
    assert (fadl["pillar_title"], fadl["role"], fadl["notes"], fadl["decision"]) == (
        "سورة الملك الكريمة", "hub", "mine", "drop")
    assert fadl["existing_url"] == "https://example.com/a" and fadl["related_pages"] == "x"
    assert "تفسير سورة الملك" not in second
    assert "فوائد سورة الملك" in second and second["فوائد سورة الملك"]["pillar_id"] == fadl["pillar_id"]
    assert "صفحة يدوية" in second and second["صفحة يدوية"]["page_id"] == "my-manual"


def test_redraft_drops_a_placeholder_hub_once_the_pillar_has_a_real_hub(tmp_path):
    niche = make_niche(tmp_path)
    write_csv(niche.paths.decisions / "map.csv", mapbuild.draft_rows(niche), mapbuild.MAP_COLUMNS)
    rows = [*PLAN_EXAMPLE, vrow("سورة الملك", "keep", search_volume="9000")]
    write_csv(niche.paths.decisions / "validation.csv", rows, decisions.VALIDATION_COLUMNS)
    gates.approve(niche.paths, "validation", by="K")
    drafted = mapbuild.draft_rows(niche)
    hubs = [r for r in drafted if r["role"] == "hub"]
    assert len(hubs) == 1 and hubs[0]["main_keyword"] == "سورة الملك" and hubs[0]["source"] == "input"


def test_write_draft_writes_the_csv_and_summarises(tmp_path):
    niche = make_niche(tmp_path)
    summary = mapbuild.write_draft(niche)
    rows = read_csv(niche.paths.decisions / "map.csv")
    assert len(rows) == summary.rows == 4
    assert (summary.pillars, summary.placeholder_hubs, summary.with_existing_url) == (1, 1, 0)


def approve_map(niche, edit=None):
    rows = mapbuild.draft_rows(niche)
    if edit:
        rows = edit(rows)
    write_csv(niche.paths.decisions / "map.csv", rows, mapbuild.MAP_COLUMNS)
    gates.approve(niche.paths, "map", by="K")
    return rows


def link_fadl_and_tafsir(rows):
    tafsir = slugify_ascii("تفسير سورة الملك")
    return [{**r, "related_pages": tafsir} if r["main_keyword"] == "فضل سورة الملك" else r for r in rows]


def pages_of(data):
    return {p["main_keyword"]: p for _, _, p in mapio.iter_pages(data)}


def test_worked_example_end_to_end(tmp_path):
    niche = make_niche(tmp_path)
    approve_map(niche, link_fadl_and_tafsir)
    data = mapbuild.build_map(niche)
    assert mapio.validate_map(data, niche.known_types) == []
    mapio.save_map(niche.paths.topical_map, data, known_types=niche.known_types)

    assert len(data["pillars"]) == 1
    pillar = data["pillars"][0]
    assert (pillar["id"], pillar["title"], pillar["hub_page"]) == (PILLAR_ID, PILLAR, f"{PILLAR_ID}-hub")
    pages = pages_of(data)
    hub, fadl = pages[PILLAR], pages["فضل سورة الملك"]
    tafsir, text = pages["تفسير سورة الملك"], pages["سورة الملك مكتوبة"]
    assert set(hub["links_to"]) == {fadl["id"], tafsir["id"], text["id"]}
    for member in (fadl, tafsir, text):
        assert member["links_to"][0] == hub["id"]
    assert tafsir["id"] in fadl["links_to"] and fadl["id"] in tafsir["links_to"]
    assert tafsir["id"] not in text["links_to"]
    assert sorted(p["priority"] for p in pages.values()) == [1, 2, 3, 4]
    assert all(p["status"] == "planned" and p["url"] is None for p in pages.values())
    assert fadl["secondary_keywords"] == ["فضل قراءة سورة الملك قبل النوم"]
    assert fadl["classification"]["serp_features"] == ["people_also_ask"]
    assert fadl["classification"]["featured_snippet"] == "paragraph"
    assert fadl["classification"]["classified_at"] == "2026-12-01"
    assert text["classification"]["content_type"] == "text_page"
    assert tafsir["classification"]["content_format"] == "what_is"
    assert hub["classification"]["content_type"] == "hub" and hub["classification"]["confidence"] == 0
    assert hub["source"] == "manual" and hub["search_volume"] is None


def test_build_needs_the_map_gate_and_a_clean_file(tmp_path):
    niche = make_niche(tmp_path)
    write_csv(niche.paths.decisions / "map.csv", mapbuild.draft_rows(niche), mapbuild.MAP_COLUMNS)
    with pytest.raises(GateNotApproved):
        mapbuild.build_map(niche)
    bad = [{**r, "role": "boss"} for r in mapbuild.draft_rows(niche)]
    write_csv(niche.paths.decisions / "map.csv", bad, mapbuild.MAP_COLUMNS)
    gates.approve(niche.paths, "map", by="K")
    with pytest.raises(UserFixableError, match="role"):
        mapbuild.build_map(niche)


def test_dropped_rows_stay_out_of_the_map(tmp_path):
    niche = make_niche(tmp_path)
    approve_map(niche, lambda rows: [
        {**r, "decision": "drop"} if r["main_keyword"] == "سورة الملك مكتوبة" else r for r in rows])
    assert "سورة الملك مكتوبة" not in pages_of(mapbuild.build_map(niche))


def test_hand_added_rows_get_a_classification_from_their_cells(tmp_path):
    niche = make_niche(tmp_path)

    def add(rows):
        extra = {**rows[0], "page_id": "extra-page", "main_keyword": "صفحة إضافية", "source": "manual",
                 "role": "supporting", "content_type": "text_page", "content_format": "", "confidence": "0.9",
                 "search_volume": "", "keyword_difficulty": "", "secondary_keywords": "a | b"}
        return [*rows, extra]

    approve_map(niche, add)
    page = pages_of(mapbuild.build_map(niche))["صفحة إضافية"]
    classification = page["classification"]
    assert classification["confidence"] == 0 and classification["serp_features"] == []
    assert classification["content_type"] == "text_page" and classification["intent"] == "informational"
    assert classification["content_format"] is None
    assert classification["classified_at"] and page["secondary_keywords"] == ["a", "b"]
    assert page["search_volume"] is None


def test_existing_pages_keep_status_url_history_and_links(tmp_path):
    niche = make_niche(tmp_path)
    approve_map(niche)
    first = mapbuild.build_map(niche)
    fadl_id = pages_of(first)["فضل سورة الملك"]["id"]
    history = [{"at": "2026-12-04", "from": "planned", "to": "briefed", "by": "x"}]
    manual_link = pages_of(first)["تفسير سورة الملك"]["id"]
    written = mapio.update_page(first, fadl_id, {"status": "briefed", "history": history,
                                                 "links_to": [manual_link]})
    mapio.save_map(niche.paths.topical_map, written, known_types=niche.known_types)
    again = pages_of(mapbuild.build_map(niche))["فضل سورة الملك"]
    assert again["status"] == "briefed" and again["history"][0]["to"] == "briefed"
    assert manual_link in again["links_to"]  # an existing link survives the rebuild


def test_the_map_remembers_what_the_serp_showed_for_each_page(tmp_path):
    niche = make_niche(tmp_path)
    approve_map(niche)
    pages = pages_of(mapbuild.build_map(niche))
    assert pages["فضل سورة الملك"]["classification"]["serp_observed"] == "blog_post/guide"
    text = pages["سورة الملك مكتوبة"]["classification"]  # a person chose text_page; the SERP showed blog guides
    assert text["content_type"] == "text_page" and text["serp_observed"] == "blog_post/guide"
    assert pages[PILLAR]["classification"]["serp_observed"] is None  # a placeholder hub: nothing was measured


def test_a_rebuild_keeps_the_newest_serp_reading_of_a_page(tmp_path):
    niche = make_niche(tmp_path)
    approve_map(niche)
    first = mapbuild.build_map(niche)
    fadl = pages_of(first)["فضل سورة الملك"]
    reread = {**fadl["classification"], "classified_at": "2027-01-15", "confidence": 0.91,
              "serp_observed": "blog_post/how_to"}  # e.g. `brief keep` after a later SERP reading
    mapio.save_map(niche.paths.topical_map, mapio.update_page(first, fadl["id"], {"classification": reread}),
                   known_types=niche.known_types)

    again = pages_of(mapbuild.build_map(niche))["فضل سورة الملك"]["classification"]

    assert (again["classified_at"], again["confidence"], again["serp_observed"]) == (
        "2027-01-15", 0.91, "blog_post/how_to")
    assert (again["content_type"], again["content_format"]) == ("blog_post", "guide")


def test_a_kind_changed_in_map_csv_wins_and_the_serp_reading_stays(tmp_path):
    niche = make_niche(tmp_path)
    approve_map(niche)
    mapio.save_map(niche.paths.topical_map, mapbuild.build_map(niche), known_types=niche.known_types)

    approve_map(niche, lambda rows: [
        {**r, "content_format": "how_to"} if r["main_keyword"] == "فضل سورة الملك" else r for r in rows])
    again = pages_of(mapbuild.build_map(niche))["فضل سورة الملك"]["classification"]

    assert again["content_format"] == "how_to" and again["serp_observed"] == "blog_post/guide"
    assert again["classified_at"] == "2026-12-01"


def test_a_hand_added_page_keeps_what_a_later_reading_recorded(tmp_path):
    niche = make_niche(tmp_path)
    approve_map(niche)
    first = mapbuild.build_map(niche)
    hub = pages_of(first)[PILLAR]
    measured = {**hub["classification"], "confidence": 0.66, "classified_at": "2027-02-01",
                "serp_observed": "text_page"}
    mapio.save_map(niche.paths.topical_map, mapio.update_page(first, hub["id"], {"classification": measured}),
                   known_types=niche.known_types)

    again = pages_of(mapbuild.build_map(niche))[PILLAR]["classification"]

    assert again["content_type"] == "hub" and again["serp_observed"] == "text_page" and again["confidence"] == 0.66


def test_removal_rules_protect_work_in_progress(tmp_path):
    niche = make_niche(tmp_path)
    approve_map(niche)
    first = mapbuild.build_map(niche)
    ids = {k: p["id"] for k, p in pages_of(first).items()}
    working = mapio.update_page(first, ids["تفسير سورة الملك"], {"status": "briefed"})
    mapio.save_map(niche.paths.topical_map, working, known_types=niche.known_types)

    def drop_both(rows):
        return [{**r, "decision": "drop"} if r["main_keyword"] in ("تفسير سورة الملك", "سورة الملك مكتوبة") else r
                for r in rows]

    approve_map(niche, drop_both)
    with pytest.raises(UserFixableError, match=ids["تفسير سورة الملك"]):
        mapbuild.build_map(niche)
    rebuilt = mapbuild.build_map(niche, allow_remove=True)
    assert set(pages_of(rebuilt)) == {PILLAR, "فضل سورة الملك"}


def test_planned_pages_are_removed_without_asking(tmp_path):
    niche = make_niche(tmp_path)
    approve_map(niche)
    mapio.save_map(niche.paths.topical_map, mapbuild.build_map(niche), known_types=niche.known_types)
    approve_map(niche, lambda rows: [
        {**r, "decision": "drop"} if r["main_keyword"] == "سورة الملك مكتوبة" else r for r in rows])
    assert "سورة الملك مكتوبة" not in pages_of(mapbuild.build_map(niche))


def test_a_live_imported_row_is_built_as_needs_rewrite_with_the_import_fields(tmp_path):
    niche = make_niche(tmp_path)
    live = "https://example.com/fadl/"
    approve_map(niche, lambda rows: [
        {**r, "source": "import", "existing_url": live, "page_role": "money",
         "client_doc": "https://docs.google.com/document/d/1",
         "references": "https://example.com/old/ | https://example.com/older/"}
        if r["main_keyword"] == "فضل سورة الملك" else r for r in rows])
    page = {p["main_keyword"]: p for _, _, p in mapio.iter_pages(mapbuild.build_map(niche))}["فضل سورة الملك"]
    assert (page["status"], page["url"], page["existing_url"]) == ("needs_rewrite", live, live)
    assert page["page_role"] == "money"
    assert page["references"] == ["https://example.com/old/", "https://example.com/older/"]
