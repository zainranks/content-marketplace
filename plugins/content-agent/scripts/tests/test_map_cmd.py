import json

import pytest

from contentlib import applied, decisions, export, gates, inventory, mapbuild, mapio
from contentlib.cli import inventory_cmd
from contentlib.cli.main import main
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
FADL, TAFSIR, TEXT = "فضل سورة الملك", "تفسير سورة الملك", "سورة الملك مكتوبة"
FADL_ID, TAFSIR_ID = slugify_ascii(FADL), slugify_ascii(TAFSIR)
PILLAR_ID = slugify_ascii("سورة الملك")


def vrow(keyword, decision, **cells):
    base = {
        "keyword": keyword, "input_type": "main", "search_volume": "1000", "keyword_difficulty": "10",
        "intent": "informational", "content_type": "blog_post", "content_format": "guide",
        "content_angle": "", "confidence": "0.8", "status": "clear", "group": keyword,
        "shared_urls_with_head": "10", "flags": "", "suggested_decision": decision, "decision": decision,
        "final_type": "", "final_format": "", "final_angle": "", "reviewer_notes": "",
    }
    return {**base, **cells}


@pytest.fixture
def niche(tmp_path):
    (tmp_path / "niche.md").write_text(NICHE_MD, encoding="utf-8")
    loaded = load_niche(tmp_path)
    rows = [
        vrow(FADL, "keep", search_volume="5400"),
        vrow("فضل قراءة سورة الملك قبل النوم", f"merge → {FADL}", input_type="secondary"),
        vrow(TEXT, "different page type", final_type="text_page", search_volume="2000"),
        vrow(TAFSIR, "separate page", search_volume="1800"),
    ]
    write_csv(loaded.paths.decisions / "validation.csv", rows, decisions.VALIDATION_COLUMNS)
    write_json(loaded.paths.runs / "validation" / "records.json", {"records": []})
    gates.approve(loaded.paths, "validation", by="K")
    return loaded


def run(capsys, niche, *argv):
    code = main(["--niche", str(niche.root), *argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def ready_map(capsys, niche):
    assert run(capsys, niche, "map", "draft")[0] == 0
    rows = read_csv(niche.paths.decisions / "map.csv")
    edited = [{**r, "related_pages": TAFSIR_ID} if r["page_id"] == FADL_ID else r for r in rows]
    write_csv(niche.paths.decisions / "map.csv", edited, mapbuild.MAP_COLUMNS)
    assert run(capsys, niche, "approve", "map", "--by", "K")[0] == 0
    code, out, err = run(capsys, niche, "map", "build")
    assert code == 0, err
    return out


def test_map_draft_reports_counts_and_the_next_step(capsys, niche):
    code, out, _ = run(capsys, niche, "map", "draft")
    assert code == 0
    assert "4 rows" in out and "1 pillar" in out and "1 placeholder" in out
    assert "approve map" in out and "map.csv" in out
    assert len(read_csv(niche.paths.decisions / "map.csv")) == 4


def test_map_draft_without_the_validation_gate_exits_5(capsys, niche):
    (niche.paths.decisions / "approvals.json").unlink()
    code, _, err = run(capsys, niche, "map", "draft")
    assert code == 5 and "validation" in err


def test_approving_the_map_runs_the_precheck(capsys, niche):
    run(capsys, niche, "map", "draft")
    rows = read_csv(niche.paths.decisions / "map.csv")
    write_csv(niche.paths.decisions / "map.csv", [{**r, "role": "boss"} for r in rows], mapbuild.MAP_COLUMNS)
    code, _, err = run(capsys, niche, "approve", "map", "--by", "K")
    assert code == 2 and "role" in err


def test_map_validate_checks_the_csv_and_the_map(capsys, niche):
    assert run(capsys, niche, "map", "validate")[0] == 2
    run(capsys, niche, "map", "draft")
    code, out, _ = run(capsys, niche, "map", "validate")
    assert code == 0 and "map.csv" in out
    rows = read_csv(niche.paths.decisions / "map.csv")
    write_csv(niche.paths.decisions / "map.csv", [{**r, "role": "boss"} for r in rows], mapbuild.MAP_COLUMNS)
    code, _, err = run(capsys, niche, "map", "validate")
    assert code == 2 and "role" in err


def test_map_build_writes_a_valid_map_and_prints_a_summary(capsys, niche):
    out = ready_map(capsys, niche)
    assert "4 pages" in out and "1 pillar" in out
    data = mapio.load_map(niche.paths.topical_map)
    assert mapio.validate_map(data, niche.known_types) == []
    code, out, _ = run(capsys, niche, "map", "validate")
    assert code == 0 and "topical-map.json" in out


def test_map_build_refuses_to_delete_work_in_progress_unless_allowed(capsys, niche):
    ready_map(capsys, niche)
    run(capsys, niche, "map", "set-status", TAFSIR_ID, "briefed", "--by", "K")
    rows = read_csv(niche.paths.decisions / "map.csv")
    write_csv(niche.paths.decisions / "map.csv",
              [{**r, "decision": "drop"} if r["page_id"] == TAFSIR_ID else {**r, "related_pages": ""}
               for r in rows], mapbuild.MAP_COLUMNS)
    assert run(capsys, niche, "approve", "map", "--by", "K")[0] == 0
    code, _, err = run(capsys, niche, "map", "build")
    assert code == 2 and TAFSIR_ID in err
    code, out, _ = run(capsys, niche, "map", "build", "--allow-remove")
    assert code == 0 and f"removed: {TAFSIR_ID}" in out


def test_map_show_lists_pages_by_priority_with_filters_and_json(capsys, niche):
    ready_map(capsys, niche)
    code, out, _ = run(capsys, niche, "map", "show")
    lines = out.strip().splitlines()
    assert code == 0 and len(lines) == 4
    assert lines[0].split()[0] == "1" and FADL in lines[0] and "blog_post/guide" in lines[0]
    assert [int(line.split()[0]) for line in lines] == [1, 2, 3, 4]
    _, out, _ = run(capsys, niche, "map", "show", "--json")
    pages = json.loads(out)
    assert {p["pillar_id"] for p in pages} == {PILLAR_ID} and all("cluster_id" in p for p in pages)
    _, out, _ = run(capsys, niche, "map", "show", "--status", "published")
    assert out.strip() == "No pages match."
    _, out, _ = run(capsys, niche, "map", "show", "--pillar", PILLAR_ID, "--status", "planned")
    assert len(out.strip().splitlines()) == 4


def test_map_next_and_set_status(capsys, niche):
    ready_map(capsys, niche)
    code, out, _ = run(capsys, niche, "map", "next")
    assert code == 0 and FADL in out
    code, out, _ = run(capsys, niche, "map", "next", "--json")
    best = json.loads(out)
    assert best["main_keyword"] == FADL and best["pillar_id"] == PILLAR_ID
    code, out, _ = run(capsys, niche, "map", "set-status", FADL_ID, "briefed", "--by", "K", "--note", "ok")
    assert code == 0 and "planned -> briefed" in out
    page = mapio.find_page(mapio.load_map(niche.paths.topical_map), FADL_ID)
    assert page["status"] == "briefed" and page["history"][-1]["note"] == "ok"
    code, _, err = run(capsys, niche, "map", "set-status", FADL_ID, "published", "--by", "K")
    assert code == 2 and "cannot go" in err


def test_map_next_with_nothing_to_do_still_exits_0(capsys, niche):
    ready_map(capsys, niche)
    data = mapio.load_map(niche.paths.topical_map)
    for _, _, page in mapio.iter_pages(data):
        data = mapio.set_status(data, page["id"], "briefed", by="K")
    mapio.save_map(niche.paths.topical_map, data)
    code, out, _ = run(capsys, niche, "map", "next")
    assert code == 0 and "no page" in out.lower()
    code, out, _ = run(capsys, niche, "map", "next", "--json")
    assert code == 0 and json.loads(out) is None


def test_inventory_import_then_match_writes_an_arabic_report(capsys, niche, tmp_path):
    export_file = tmp_path / "pages.csv"
    export_file.write_text(f"Address,Title 1\nhttps://example.com/x/,{FADL}\nhttps://example.com/contact/,اتصل بنا\n",
                           encoding="utf-8")
    code, out, _ = run(capsys, niche, "inventory", "import", str(export_file))
    assert code == 0 and "2 pages" in out
    assert len(inventory.load_inventory(niche)) == 2
    run(capsys, niche, "map", "draft")
    code, out, _ = run(capsys, niche, "inventory", "match")
    assert code == 0 and "https://example.com/x/" in out
    report = (niche.paths.reports / "inventory-match.md").read_text(encoding="utf-8")
    assert "مطابقة" in report and "https://example.com/x/" in report


def test_inventory_match_without_an_inventory_explains_what_to_do(capsys, niche):
    run(capsys, niche, "map", "draft")
    code, _, err = run(capsys, niche, "inventory", "match")
    assert code == 2 and "inventory" in err


def test_inventory_fetch_uses_the_niche_domain_by_default(capsys, niche, monkeypatch):
    seen = []
    sitemap = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
               "<url><loc>https://example.com/a-page/</loc></url></urlset>")

    def fake(url):
        seen.append(url)
        return sitemap.encode()

    monkeypatch.setattr(inventory_cmd, "FETCH", fake)
    code, out, _ = run(capsys, niche, "inventory", "fetch")
    assert code == 0 and seen == ["https://example.com/sitemap.xml"] and "1 pages" in out
    run(capsys, niche, "inventory", "fetch", "--sitemap", "https://example.com/other.xml")
    assert seen[-1] == "https://example.com/other.xml"
    assert inventory.load_inventory(niche)[0]["slug"] == "a-page"


def write_written_page(niche, capsys):
    ready_map(capsys, niche)
    data = mapio.load_map(niche.paths.topical_map)
    for status in ("briefed", "written"):
        data = mapio.set_status(data, FADL_ID, status, by="K")
    mapio.save_map(niche.paths.topical_map, data)
    niche.paths.drafts.mkdir(exist_ok=True)
    niche.paths.draft(FADL_ID).write_text(
        f"---\npage_id: {FADL_ID}\n---\n# t\n[تفسير](page:{TAFSIR_ID}) <!-- section: a -->\n", encoding="utf-8")


def test_export_and_publish_commands(capsys, niche):
    write_written_page(niche, capsys)
    code, out, _ = run(capsys, niche, "export", FADL_ID)
    assert code == 0 and f"{FADL_ID}.md" in out and TAFSIR_ID in out and "not published" in out.lower()
    code, _, err = run(capsys, niche, "publish", FADL_ID, "--url", "https://other.org/x/", "--by", "K")
    assert code == 2 and "--other-domain" in err and "Nothing was saved" in err
    code, out, err = run(capsys, niche, "publish", FADL_ID, "--url", "https://other.org/x/", "--by", "K",
                         "--other-domain")
    assert code == 0 and "published" in out and "WARNING" in err and "other.org" in err
    assert 'url: "https://other.org/x/"' in (niche.paths.exports / f"{FADL_ID}.md").read_text(encoding="utf-8")
    code, out, _ = run(capsys, niche, "publish", FADL_ID, "--url", "https://example.com/x/", "--by", "K")
    assert code == 0 and "corrected from https://other.org/x/" in out
    code, _, err = run(capsys, niche, "publish", TAFSIR_ID, "--url", "not a url", "--by", "K")
    assert code == 2 and "URL" in err


def test_publish_names_the_pages_to_paste_again(capsys, niche, monkeypatch):
    found = {"page_id": FADL_ID, "url": "https://example.com/x/", "reexported": [FADL_ID, TAFSIR_ID],
             "stale": [], "warning": None, "corrected_from": None}
    monkeypatch.setattr(export, "publish", lambda *args, **kwargs: found)
    code, out, _ = run(capsys, niche, "publish", FADL_ID, "--url", "https://example.com/x/", "--by", "K")
    assert code == 0 and f"paste their new export over the live pages: {TAFSIR_ID}" in out


def test_publish_names_the_pages_it_did_not_reexport(capsys, niche, monkeypatch):
    found = {"page_id": FADL_ID, "url": "https://example.com/x/", "reexported": [FADL_ID],
             "stale": [TAFSIR_ID], "warning": None, "corrected_from": None}
    monkeypatch.setattr(export, "publish", lambda *args, **kwargs: found)
    code, _, err = run(capsys, niche, "publish", FADL_ID, "--url", "https://example.com/x/", "--by", "K")
    assert code == 0 and "Not re-exported" in err and TAFSIR_ID in err


def test_export_before_the_review_passed_exits_2(capsys, niche):
    ready_map(capsys, niche)
    code, _, err = run(capsys, niche, "export", FADL_ID)
    assert code == 2 and "review" in err


def test_draft_and_build_record_the_approved_file_they_ran_on(capsys, niche):
    assert applied.is_due(niche, "map_draft") is True  # validation is approved and no map is drafted yet
    ready_map(capsys, niche)
    assert applied.is_due(niche, "map_draft") is False and applied.is_due(niche, "map_build") is False
    rows = read_csv(niche.paths.decisions / "map.csv")
    write_csv(niche.paths.decisions / "map.csv", [{**r, "notes": "edited"} for r in rows], mapbuild.MAP_COLUMNS)
    run(capsys, niche, "approve", "map", "--by", "K")
    assert applied.is_due(niche, "map_build") is True  # approved again with other content: not built yet
