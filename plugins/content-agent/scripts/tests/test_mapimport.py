import json

import pytest
from support import make_niche

from contentlib import decisions, gates, mapimport
from contentlib.cli.main import main
from contentlib.errors import GateNotApproved, UserFixableError
from contentlib.store import read_csv, read_json, write_csv, write_json

DOMAIN = "example.com"
ONLINE, TAJWEED, HAFIZ = (f"https://{DOMAIN}/courses/online/", f"https://{DOMAIN}/courses/tajweed/",
                          f"https://{DOMAIN}/blog/hafiz/")


def sheet_page(ref, keyword, cluster, url="", kind=None, role="money", tab="Courses", secondary=(), refs=()):
    return {"page_ref": ref, "tab": tab, "row": int(ref.split("#")[1]), "main_keyword": keyword,
            "secondary": list(secondary), "cluster": cluster, "pillar": tab, "page_role": role, "url": url,
            "url_kind": kind, "client_doc": "", "references": list(refs), "notes": {}}


PAGES = [
    sheet_page("Courses#2", "online quran course", "Quran", ONLINE, "existing", secondary=["quran classes"]),
    sheet_page("Courses#3", "tajweed course", "Quran", TAJWEED, "planned"),
    sheet_page("Blog#2", "who is a hafiz", "People", HAFIZ, "existing", "informational", "Blog"),
    sheet_page("Blog#3", "no url topic", "People", "", None, None, "Blog"),
]


def vrow(keyword, decision, **cells):
    base = {
        "keyword": keyword, "input_type": "main", "search_volume": "1000", "keyword_difficulty": "10",
        "intent": "commercial", "content_type": "blog_post", "content_format": "guide", "content_angle": "",
        "confidence": "0.8", "status": "clear", "group": keyword, "shared_urls_with_head": "10", "flags": "",
        "suggested_decision": decision, "decision": decision, "final_type": "", "final_format": "",
        "final_angle": "", "reviewer_notes": "",
    }
    return {**base, **cells}


def record(keyword, ref, urls=(), candidate=None, input_type="main"):
    return {"keyword": keyword, "input_type": input_type, "page_ref": ref, "main_keyword_candidate": candidate,
            "results": [{"position": n, "url": url} for n, url in enumerate(urls, start=1)]}


def build(tmp_path, pages=PAGES, rows=None, records=None, approve=True):
    niche = make_niche(tmp_path / "niche", domain=DOMAIN)
    write_json(niche.paths.import_json, {"source": "m.xlsx", "imported_at": "2026-12-07", "pages": pages})
    rows = rows or [vrow(p["main_keyword"], "keep") for p in pages]
    write_csv(niche.paths.decisions / "validation.csv", rows, decisions.VALIDATION_COLUMNS)
    write_json(niche.paths.runs / "validation" / "records.json", {"records": records or []})
    if approve:
        gates.approve(niche.paths, "validation", by="Sara")
    return niche


def by_keyword(rows):
    return {r["main_keyword"]: r for r in rows}


def map_pages(niche):
    data = read_json(niche.paths.topical_map)
    return {p["main_keyword"]: p for pillar in data["pillars"] for c in pillar["clusters"] for p in c["pages"]}


def test_refuses_without_the_validation_approval(tmp_path):
    niche = build(tmp_path, approve=False)
    with pytest.raises(GateNotApproved):
        mapimport.run(niche)


def test_refuses_without_an_imported_mastersheet(tmp_path):
    niche = build(tmp_path)
    niche.paths.import_json.unlink()
    with pytest.raises(UserFixableError, match="import mastersheet"):
        mapimport.run(niche)


def test_rows_use_the_tab_as_pillar_and_the_sheet_cluster(tmp_path):
    rows = by_keyword(mapimport.rows_from_import(build(tmp_path)))
    first = rows["online quran course"]
    assert (first["pillar_title"], first["cluster_title"], first["page_role"]) == ("Courses", "Quran", "money")
    assert first["pillar_id"] == "courses" and first["cluster_id"] == "quran"
    assert rows["tajweed course"]["cluster_id"] == "quran"
    assert rows["who is a hafiz"]["pillar_id"] == "blog"


def test_each_pillar_gets_exactly_one_hub(tmp_path):
    rows = mapimport.rows_from_import(build(tmp_path))
    for pillar in ("courses", "blog"):
        assert [r["role"] for r in rows if r["pillar_id"] == pillar].count("hub") == 1


def test_marked_page_becomes_needs_rewrite_with_its_existing_url(tmp_path):
    niche = build(tmp_path)
    mapimport.run(niche)
    page = map_pages(niche)["online quran course"]
    assert page["status"] == "needs_rewrite"
    assert page["existing_url"] == ONLINE and page["url"] == ONLINE
    assert page["secondary_keywords"] == ["quran classes"]


def test_unmarked_url_is_a_planned_url_not_a_live_one(tmp_path):
    niche = build(tmp_path)
    mapimport.run(niche)
    page = map_pages(niche)["tajweed course"]
    assert (page["status"], page["url"], page["existing_url"]) == ("planned", None, None)
    assert page["planned_url"] == TAJWEED and page["page_role"] == "money"
    assert "planned_url" not in map_pages(niche)["no url topic"]


def test_dropped_and_not_a_fit_rows_are_left_out(tmp_path):
    rows = [vrow("online quran course", "keep"), vrow("tajweed course", "drop (no volume)"),
            vrow("who is a hafiz", "not a fit"), vrow("no url topic", "keep")]
    niche = build(tmp_path, rows=rows)
    mapimport.run(niche)
    assert sorted(map_pages(niche)) == ["no url topic", "online quran course"]


def test_a_kept_serp_candidate_replaces_the_keyword_but_a_live_slug_stays(tmp_path):
    candidate = {"candidate": "quran classes online", "replace": True}
    rows = [vrow("quran classes online", "keep"), vrow("tajweed course", "keep")]
    niche = build(tmp_path, pages=PAGES[:2], rows=rows,
                  records=[record("online quran course", "Courses#2", candidate=candidate)])
    found = by_keyword(mapimport.rows_from_import(niche))
    assert found["quran classes online"]["page_id"] == "online-quran-course"
    assert found["tajweed course"]["page_id"] == "tajweed-course"


def merged(tmp_path, survivor_url=None):
    """tajweed course (planned) merges into online quran course (live); the SERP may show either URL."""
    rows = [vrow("online quran course", "keep"), vrow("tajweed course", "merge → online quran course")]
    urls = ["https://other.com/a", survivor_url] if survivor_url else ["https://other.com/a"]
    recs = [record("online quran course", "Courses#2", urls), record("tajweed course", "Courses#3", urls)]
    return build(tmp_path, pages=PAGES[:2], rows=rows, records=recs)


def test_merge_without_a_ranking_url_keeps_the_named_target(tmp_path):
    niche = merged(tmp_path)
    summary = mapimport.run(niche)
    assert sorted(map_pages(niche)) == ["online quran course"]
    page = map_pages(niche)["online quran course"]
    assert page["references"] == [TAJWEED] and "tajweed course" in page["secondary_keywords"]
    assert summary["redirects"] == []  # the merged-away page was not live


def test_merge_keeps_the_page_whose_own_url_ranks_best_and_suggests_a_redirect(tmp_path):
    niche = merged(tmp_path, survivor_url=TAJWEED)
    summary = mapimport.run(niche)
    assert sorted(map_pages(niche)) == ["tajweed course"]
    assert map_pages(niche)["tajweed course"]["references"] == [ONLINE]
    assert summary["redirects"] == [{"from": ONLINE, "to": TAJWEED}]
    assert "online quran course" in map_pages(niche)["tajweed course"]["secondary_keywords"]


def test_the_auto_map_approval_breaks_like_a_human_one_when_map_csv_changes(tmp_path):
    niche = build(tmp_path)
    mapimport.run(niche)
    stored = read_json(niche.paths.approvals)["map"]
    assert stored["auto"] is True and "Sara" in stored["by"]
    assert gates.approval(niche.paths, "map") is not None
    path = niche.paths.decisions / "map.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("online quran course", "online course", 1),
                    encoding="utf-8")
    assert gates.approval(niche.paths, "map") is None
    with pytest.raises(GateNotApproved):
        gates.require(niche.paths, "map")


def test_cli_prints_a_summary_and_json(tmp_path, capsys):
    niche = merged(tmp_path, survivor_url=TAJWEED)
    assert main(["--niche", str(niche.root), "map", "from-import", "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["pages"] == 1 and summary["redirects"] == [{"from": ONLINE, "to": TAJWEED}]
    assert read_csv(niche.paths.decisions / "map.csv")


def test_cli_without_json_names_the_next_step(tmp_path, capsys):
    niche = build(tmp_path)
    assert main(["--niche", str(niche.root), "map", "from-import"]) == 0
    assert "4 pages" in capsys.readouterr().out
