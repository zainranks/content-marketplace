import csv

from contentlib import store


def test_read_json_returns_default_when_file_is_missing(tmp_path):
    assert store.read_json(tmp_path / "nope.json", default={"a": 1}) == {"a": 1}


def test_write_json_round_trips_arabic_and_creates_parent_dirs(tmp_path):
    path = tmp_path / "deep" / "file.json"
    store.write_json(path, {"كلمة": "سورة الملك"})
    assert store.read_json(path) == {"كلمة": "سورة الملك"}
    assert "سورة" in path.read_text(encoding="utf-8")


def test_write_json_leaves_no_temp_file_behind(tmp_path):
    store.write_json(tmp_path / "a.json", [1])
    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]


def test_csv_round_trip_keeps_arabic_and_writes_excel_bom(tmp_path):
    path = tmp_path / "rows.csv"
    store.write_csv(path, [{"keyword": "فضل سورة الملك", "volume": 10, "extra": "x"}], ["keyword", "volume"])
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    assert store.read_csv(path) == [{"keyword": "فضل سورة الملك", "volume": "10"}]


def test_read_csv_returns_empty_list_when_missing(tmp_path):
    assert store.read_csv(tmp_path / "none.csv") == []


def raw_cells(path):
    """The cells exactly as a spreadsheet program would get them, header left out."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [cell for row in list(csv.reader(handle))[1:] for cell in row]


def test_cells_that_a_spreadsheet_would_run_as_formulas_are_neutralized_on_disk(tmp_path):
    path = tmp_path / "decisions.csv"
    rows = [{"keyword": '=HYPERLINK("http://evil.example","click")', "notes": "+1 for this"},
            {"keyword": "-2+3+cmd|' /C calc'!A0", "notes": "@SUM(A1:A9)"},
            {"keyword": "\tعادي", "notes": "\r=1+1"}]

    store.write_csv(path, rows, ["keyword", "notes"])

    assert all(cell.startswith("'") for cell in raw_cells(path))
    assert store.read_csv(path) == rows  # the program still reads what it wrote


def test_ordinary_cells_and_numbers_are_written_as_they_are(tmp_path):
    path = tmp_path / "plain.csv"
    rows = [{"keyword": "فضل سورة الملك", "volume": "-5", "notes": "merge → x"},
            {"keyword": "a=b", "volume": "+12.5", "notes": ""}]

    store.write_csv(path, rows, ["keyword", "volume", "notes"])

    assert raw_cells(path) == ["فضل سورة الملك", "-5", "merge → x", "a=b", "+12.5", ""]
    assert store.read_csv(path) == rows


def test_a_cell_that_starts_with_an_apostrophe_survives_the_round_trip(tmp_path):
    path = tmp_path / "quotes.csv"
    rows = [{"keyword": "'=not a formula", "notes": "'tis"}, {"keyword": "''", "notes": "it's fine"}]

    store.write_csv(path, rows, ["keyword", "notes"])

    assert store.read_csv(path) == rows


def test_a_file_a_person_edited_is_read_as_they_wrote_it(tmp_path):
    path = tmp_path / "human.csv"
    path.write_text("keyword,notes,decision\n'quoted word,plain,keep\nshort row\n", encoding="utf-8")

    assert store.read_csv(path) == [{"keyword": "'quoted word", "notes": "plain", "decision": "keep"},
                                    {"keyword": "short row", "notes": None, "decision": None}]


def test_append_jsonl_appends_one_object_per_line(tmp_path):
    path = tmp_path / "log.jsonl"
    store.append_jsonl(path, {"n": 1})
    store.append_jsonl(path, {"n": 2})
    assert store.read_jsonl(path) == [{"n": 1}, {"n": 2}]


def test_days_since_counts_whole_days_between_iso_dates():
    assert store.days_since("2026-11-03", today="2026-12-03") == 30
    assert store.days_since("2026-12-03T10:00:00+00:00", today="2026-12-03") == 0
