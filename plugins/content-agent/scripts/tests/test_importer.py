import json

import pytest
from sheetkit import DOC, DOMAIN, write_workbook
from support import make_niche

from contentlib import importer
from contentlib.cli.main import main
from contentlib.errors import UserFixableError
from contentlib.mastersheet import SheetRow
from contentlib.store import read_csv, read_json
from contentlib.validate import read_inputs

ROLES = {"money": ["/courses/"], "informational": ["/blog/"]}
NOW = "2026-12-07T10:00:00+00:00"
COURSES = [
    ["Main", "Topic", "KW", "URLs", "Doc", "Status"],
    ["Quran", "online quran course", "quran classes | learn quran", f"https://{DOMAIN}/courses/online/", DOC,
     "existing"],
    [None, "tajweed course", "tajweed lessons", f"https://{DOMAIN}/courses/tajweed/", None, None],
    [None, "home page kw", "home kw", f"https://{DOMAIN}/", None, None],
]
BLOG = [["Topic", "KW", "Link"], ["who is a hafiz", "hafiz", f"https://{DOMAIN}/blog/hafiz/"],
        ["no url topic", "x", None]]


def niche_for(tmp_path, **extra):
    return make_niche(tmp_path / "niche", domain=DOMAIN, page_roles=ROLES, tab_roles={"Courses": "money"}, **extra)


def sheet(tmp_path, tabs=None):
    return write_workbook(tmp_path / "m.xlsx", tabs or {"Courses": COURSES, "Blog": BLOG})


def row(url="", tab="Other"):
    return SheetRow(tab, 2, "kw", (), "", url, "", (), False, {})


def test_role_by_url_prefix_beats_tab(tmp_path):
    niche = niche_for(tmp_path)
    assert importer.page_role(row(f"https://{DOMAIN}/blog/x/", "Courses"), niche) == "informational"
    assert importer.page_role(row(f"https://{DOMAIN}/courses/x/", "Blog"), niche) == "money"


def test_role_falls_back_to_tab_then_none(tmp_path):
    niche = niche_for(tmp_path)
    assert importer.page_role(row("", "courses"), niche) == "money"
    assert importer.page_role(row(f"https://{DOMAIN}/other/", "Misc"), niche) is None


def test_run_writes_csv_json_and_report(tmp_path):
    niche = niche_for(tmp_path)
    summary = importer.run(niche, sheet(tmp_path), now=NOW)
    csv_rows = read_csv(niche.paths.keywords_input)
    assert csv_rows[0] == {"keyword": "online quran course", "type": "main", "notes": "", "page_ref": "Courses#2"}
    assert [r["type"] for r in csv_rows[:3]] == ["main", "secondary", "secondary"]
    assert csv_rows[1]["page_ref"] == "Courses#2"
    data = read_json(niche.paths.import_json)
    pages = {p["page_ref"]: p for p in data["pages"]}
    assert data["imported_at"] == NOW and data["source"].endswith("m.xlsx")
    first = pages["Courses#2"]
    assert (first["pillar"], first["cluster"], first["page_role"]) == ("Courses", "Quran", "money")
    assert (first["url_kind"], first["client_doc"]) == ("existing", DOC)
    assert pages["Courses#3"]["url_kind"] == "planned"
    assert pages["Blog#3"]["url_kind"] is None
    assert pages["Blog#3"]["page_role"] is None
    assert summary["pages"] == 4
    report = (niche.paths.reports / "import.md").read_text(encoding="utf-8")
    assert "Blog#3" in report and "Courses#4" in report


def test_homepage_url_is_skipped_and_reported(tmp_path):
    niche = niche_for(tmp_path)
    summary = importer.run(niche, sheet(tmp_path), now=NOW)
    refs = {p["page_ref"] for p in read_json(niche.paths.import_json)["pages"]}
    assert "Courses#4" not in refs
    assert "home kw" not in [r["keyword"] for r in read_csv(niche.paths.keywords_input)]
    assert summary["skipped_urls"] == ["Courses#4"]


def test_custom_skip_urls_replace_the_default(tmp_path):
    niche = niche_for(tmp_path, skip_urls=["/blog/hafiz"])
    importer.run(niche, sheet(tmp_path), now=NOW)
    refs = {p["page_ref"] for p in read_json(niche.paths.import_json)["pages"]}
    assert "Blog#2" not in refs and "Courses#4" in refs


def test_reimport_is_byte_identical_and_old_rows_are_replaced(tmp_path):
    niche = niche_for(tmp_path)
    source = sheet(tmp_path)
    importer.run(niche, source, now=NOW)
    first = (niche.paths.keywords_input.read_bytes(), niche.paths.import_json.read_bytes(),
             (niche.paths.reports / "import.md").read_bytes())
    importer.run(niche, source, now=NOW)
    assert first == (niche.paths.keywords_input.read_bytes(), niche.paths.import_json.read_bytes(),
                     (niche.paths.reports / "import.md").read_bytes())


def test_imported_csv_reads_with_validate_inputs(tmp_path):
    niche = niche_for(tmp_path)
    importer.run(niche, sheet(tmp_path), now=NOW)
    items = {i.keyword: i.input_type for i in read_inputs(niche)}
    assert items["online quran course"] == "main" and items["quran classes"] == "secondary"


def test_old_csv_without_page_ref_still_reads(tmp_path):
    niche = niche_for(tmp_path)
    niche.paths.keywords_input.write_text("keyword,type,notes\nfadl,main,\n", encoding="utf-8")
    assert [i.keyword for i in read_inputs(niche)] == ["fadl"]


def test_hand_made_rows_are_refused_without_replace(tmp_path):
    niche = niche_for(tmp_path)
    niche.paths.keywords_input.write_text("keyword,type,notes\nfadl,main,\n", encoding="utf-8")
    with pytest.raises(UserFixableError, match="--replace"):
        importer.run(niche, sheet(tmp_path), now=NOW)
    assert "fadl" in niche.paths.keywords_input.read_text(encoding="utf-8")
    importer.run(niche, sheet(tmp_path), now=NOW, replace=True)
    assert "fadl" not in niche.paths.keywords_input.read_text(encoding="utf-8")


def test_a_hand_added_row_among_imported_ones_is_refused(tmp_path):
    niche = niche_for(tmp_path)
    source = sheet(tmp_path)
    importer.run(niche, source, now=NOW)
    with niche.paths.keywords_input.open("a", encoding="utf-8") as handle:
        handle.write("my own,secondary,,\n")
    with pytest.raises(UserFixableError, match="--replace"):
        importer.run(niche, source, now=NOW)


def test_tabs_option_limits_the_import(tmp_path):
    niche = niche_for(tmp_path)
    summary = importer.run(niche, sheet(tmp_path), ("Blog",), now=NOW)
    assert {p["tab"] for p in read_json(niche.paths.import_json)["pages"]} == {"Blog"}
    assert summary["per_tab"] == {"Blog": 2}


def test_cli_prints_json_summary_and_registers(tmp_path, capsys):
    niche = niche_for(tmp_path)
    code = main(["--niche", str(niche.root), "import", "mastersheet", sheet(tmp_path), "--tabs", "Courses", "--json"])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["per_tab"] == {"Courses": 2}


def test_cli_summary_counts_the_rows_the_report_lists_as_skipped(tmp_path, capsys):
    niche = niche_for(tmp_path)
    csv = tmp_path / "m.csv"
    csv.write_text("Main,Topic,KW,URL\nShoes,boots,b,\nShoes,,x,\n", encoding="utf-8")
    code = main(["--niche", str(niche.root), "import", "mastersheet", str(csv)])
    out = capsys.readouterr().out
    report = (niche.paths.reports / "import.md").read_text(encoding="utf-8")
    assert code == 0 and "تم تخطيه" in report
    assert "1 skipped or merged" in out and "0 skipped" not in out


def test_cli_replace_flag(tmp_path, capsys):
    niche = niche_for(tmp_path)
    niche.paths.keywords_input.write_text("keyword,type,notes\nfadl,main,\n", encoding="utf-8")
    args = ["--niche", str(niche.root), "import", "mastersheet", sheet(tmp_path)]
    assert main(args) == 2
    assert main([*args, "--replace"]) == 0


def test_an_unchanged_re_import_keeps_the_validation_approval_and_a_changed_one_voids_it(tmp_path):
    from contentlib import gates
    from contentlib.store import write_text

    niche = niche_for(tmp_path)
    importer.run(niche, sheet(tmp_path), now=NOW)
    write_text(niche.paths.decisions / "validation.csv", "keyword,decision\nx,keep\n")
    gates.approve(niche.paths, "validation", by="Sara")
    importer.run(niche, sheet(tmp_path), now="2026-12-09T10:00:00+00:00")
    assert gates.inputs_changed(niche.paths, "validation") == []  # what `map from-import` refuses on
    assert read_json(niche.paths.import_json)["imported_at"] == NOW
    importer.run(niche, sheet(tmp_path, {"Courses": COURSES[:2], "Blog": BLOG}), now="2026-12-10T10:00:00+00:00")
    assert gates.inputs_changed(niche.paths, "validation") == ["imports/mastersheet.json"]


def test_a_keyword_that_is_another_pages_main_keyword_stays_only_that_pages_main_keyword(tmp_path):
    """Row 2 lists "tajweed course" as a secondary and row 3 has it as its main keyword. It must stay row 3's
    main keyword (validated and reviewed as such), not become a secondary of row 2 that hides row 3."""
    listed_twice = [*COURSES[1][:2], "quran classes | tajweed course", *COURSES[1][3:]]
    niche = niche_for(tmp_path)
    importer.run(niche, sheet(tmp_path, {"Courses": [COURSES[0], listed_twice, COURSES[2]]}), now=NOW)
    csv_rows = [(r["keyword"], r["type"], r["page_ref"]) for r in read_csv(niche.paths.keywords_input)]
    assert ("tajweed course", "main", "Courses#3") in csv_rows
    assert ("tajweed course", "secondary", "Courses#2") not in csv_rows
    pages = {p["page_ref"]: p for p in read_json(niche.paths.import_json)["pages"]}
    assert pages["Courses#2"]["secondary"] == ["quran classes"]
    assert pages["Courses#3"]["also_secondary_of"] == ["Courses#2"]
    assert "also_secondary_of" not in pages["Courses#2"]
    report = (niche.paths.reports / "import.md").read_text(encoding="utf-8")
    assert "«tajweed course»" in report and "Courses#2" in report


# ---- an import that finds no page never replaces the previous one (code review M1)

def _files(niche):
    return (niche.paths.keywords_input.read_bytes(), niche.paths.import_json.read_bytes(),
            (niche.paths.reports / "import.md").read_bytes())


def test_an_import_with_no_page_keeps_the_previous_import_and_names_the_cause(tmp_path):
    niche = niche_for(tmp_path)
    importer.run(niche, sheet(tmp_path), now=NOW)
    before = _files(niche)
    wrong = write_workbook(tmp_path / "wrong.xlsx", {"Sheet1": [["Keyword idea", "Volume"], ["a", "10"]]})
    with pytest.raises(UserFixableError, match="Sheet1") as caught:
        importer.run(niche, wrong, now="2026-12-09T10:00:00+00:00")
    assert "header" in str(caught.value) and "--tabs" in str(caught.value)
    assert _files(niche) == before


def test_cli_exits_non_zero_when_the_sheet_gives_no_page(tmp_path):
    niche = niche_for(tmp_path)
    wrong = write_workbook(tmp_path / "wrong.xlsx", {"Sheet1": [["Keyword idea", "Volume"], ["a", "10"]]})
    assert main(["--niche", str(niche.root), "import", "mastersheet", wrong]) != 0
    assert not niche.paths.import_json.exists()
