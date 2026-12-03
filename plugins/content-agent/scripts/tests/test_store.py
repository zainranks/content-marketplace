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


def test_append_jsonl_appends_one_object_per_line(tmp_path):
    path = tmp_path / "log.jsonl"
    store.append_jsonl(path, {"n": 1})
    store.append_jsonl(path, {"n": 2})
    assert store.read_jsonl(path) == [{"n": 1}, {"n": 2}]


def test_days_since_counts_whole_days_between_iso_dates():
    assert store.days_since("2026-11-03", today="2026-12-03") == 30
    assert store.days_since("2026-12-03T10:00:00+00:00", today="2026-12-03") == 0
