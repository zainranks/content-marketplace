import pytest
from sheetkit import DOC, DOMAIN, write_workbook, xlsx_bytes

from contentlib.errors import UserFixableError
from contentlib.mastersheet import DEFAULT_SKIP_TABS, read_mastersheet

COURSES = [
    ["Main", "Topic", "KW", "URLs", "Doc", "Reference"],
    ["Quran courses", "online quran course", "quran classes | learn quran", f"https://{DOMAIN}/courses/online-quran/",
     DOC, f"https://{DOMAIN}/old-quran"],
    [None, "tajweed course", "tajweed lessons, tajweed rules", f"https://www.{DOMAIN}/courses/tajweed/", None, None],
    ["Kids", "kids quran", "quran for kids", f"https://{DOMAIN}/courses/kids/", None, None],
]


def read(tmp_path, sheets, **kwargs):
    return read_mastersheet(write_workbook(tmp_path / "m.xlsx", sheets), DOMAIN, **kwargs)


def test_headers_vary_but_columns_are_found(tmp_path):
    tabs = {
        "Courses": COURSES,
        "Surah": [["Main Topic", "Page", "KWs", "Live Url"], ["Surah", "surah yasin", "yasin", f"https://{DOMAIN}/surah/yasin/"]],
    }
    rows, _ = read(tmp_path, tabs)
    by_tab = {(r.tab, r.main_keyword): r for r in rows}
    assert by_tab[("Courses", "online quran course")].secondary == ("quran classes", "learn quran")
    yasin = by_tab[("Surah", "surah yasin")]
    assert (yasin.cluster, yasin.secondary, yasin.url) == ("Surah", ("yasin",), f"https://{DOMAIN}/surah/yasin/")
    assert yasin.row == 2


def test_cluster_is_filled_down_until_next_value(tmp_path):
    rows, _ = read(tmp_path, {"Courses": COURSES})
    assert [r.cluster for r in rows] == ["Quran courses", "Quran courses", "Kids"]


def test_secondaries_split_on_pipe_comma_newline_deduped_without_main(tmp_path):
    tabs = {"T": [["Topic", "KW"], ["Main KW", "a | b, c\nd\n  A  | main kw"]]}
    rows, _ = read(tmp_path, tabs)
    assert rows[0].secondary == ("a", "b", "c", "d")


def test_url_found_in_a_column_other_than_its_header(tmp_path):
    tabs = {"Memorize": [["Main Topic", "Page", "KWs", "Urls", None, "Assigned?"],
                         ["Hafiz", "who is a hafiz", "m1 | m2", None, f"https://{DOMAIN}/blog/hafiz/", "True"]]}
    rows, _ = read(tmp_path, tabs)
    assert rows[0].url == f"https://{DOMAIN}/blog/hafiz/"
    assert rows[0].secondary == ("m1", "m2")
    assert rows[0].notes == {"Assigned?": "True"}
    assert "https" not in " ".join(rows[0].notes.values())


def test_google_doc_link_is_client_doc_not_url(tmp_path):
    rows, _ = read(tmp_path, {"Courses": COURSES})
    assert rows[0].client_doc == DOC
    assert rows[0].url == f"https://{DOMAIN}/courses/online-quran/"
    assert rows[1].client_doc == ""


def test_reference_column_urls_are_references(tmp_path):
    rows, _ = read(tmp_path, {"Courses": COURSES})
    assert rows[0].references == (f"https://{DOMAIN}/old-quran",)
    assert rows[0].url != rows[0].references[0]


def test_existing_marker_cell_sets_marked_existing(tmp_path):
    tabs = {"T": [["Topic", "KW", "Status", "Owner"], ["a", "b", " Existing ", "sara"],
                  ["c", "d", "existing pages", "x"], ["e", "f", "صفحة موجودة", None]]}
    rows, _ = read(tmp_path, tabs)
    assert [r.marked_existing for r in rows] == [True, False, True]
    assert rows[0].notes == {"Owner": "sara"}
    assert rows[1].notes == {"Status": "existing pages", "Owner": "x"}


def test_rows_without_main_keyword_are_skipped_and_reported(tmp_path):
    tabs = {"T": [["Topic", "KW", "Note"], ["a", "b", None], [None, "orphan", "n"], [None, None, "n"],
                  [None, None, None], ["c", None, None]]}
    rows, report = read(tmp_path, tabs)
    assert [r.main_keyword for r in rows] == ["a", "c"]
    assert len(report) == 1 and "T#3" in report[0]


def test_duplicate_main_keywords_merge_and_are_reported(tmp_path):
    tabs = {
        "One": [["Topic", "KW", "Reference"], ["Quran  Course", "x, y", "https://old.example/1"]],
        "Two": [["Page", "KWs", "Reference"], ["quran course", "y | z", "https://old.example/2"]],
    }
    rows, report = read(tmp_path, tabs)
    assert len(rows) == 1 and rows[0].tab == "One"
    assert rows[0].secondary == ("x", "y", "z")
    assert rows[0].references == ("https://old.example/1", "https://old.example/2")
    assert any("One#2" in line and "Two#2" in line for line in report)


def test_csv_input_works(tmp_path):
    path = tmp_path / "Dua.csv"
    path.write_text(f"Main,Page,KW,URLs\nDua,morning dua,\"a, b\",https://{DOMAIN}/dua/morning/\n,evening dua,c,\n",
                    encoding="utf-8")
    rows, _ = read_mastersheet(str(path), DOMAIN)
    assert [(r.tab, r.main_keyword, r.cluster) for r in rows] == [
        ("Dua", "morning dua", "Dua"), ("Dua", "evening dua", "Dua")]
    assert rows[0].secondary == ("a", "b")


def test_default_skip_tabs_and_tab_selection(tmp_path):
    tabs = {"Courses": COURSES, "redirection": [["Topic", "KW"], ["r", "r"]], "Template": [["Topic", "KW"], ["t", "t"]],
            "Kids": [["Topic", "KW"], ["k", "k"]]}
    assert {r.tab for r in read(tmp_path, tabs)[0]} == {"Courses", "Kids"}
    assert {r.tab for r in read(tmp_path, tabs, tabs=("kids",))[0]} == {"Kids"}
    assert "redirection" in DEFAULT_SKIP_TABS
    with pytest.raises(UserFixableError, match="Nope"):
        read(tmp_path, tabs, tabs=("Nope",))


def test_tab_without_main_keyword_header_is_reported(tmp_path):
    rows, report = read(tmp_path, {"Odd": [["Foo", "Bar"], ["a", "b"]]})
    assert rows == [] and "Odd" in report[0]


def test_google_sheet_url_is_fetched_as_xlsx_export(tmp_path):
    seen = []

    def fetch(url):
        seen.append(url)
        return xlsx_bytes(tmp_path)

    rows, _ = read_mastersheet("https://docs.google.com/spreadsheets/d/SHEET_ID/edit#gid=0", DOMAIN, fetch=fetch)
    assert seen == ["https://docs.google.com/spreadsheets/d/SHEET_ID/export?format=xlsx"]
    assert rows[0].main_keyword == "a"


def test_unshared_google_sheet_url_gives_download_instruction():
    def fetch(url):
        return b"<!DOCTYPE html><html>Sign in</html>"

    with pytest.raises(UserFixableError, match=r"مش متشارك.*\.xlsx"):
        read_mastersheet("https://docs.google.com/spreadsheets/d/SHEET_ID/edit", DOMAIN, fetch=fetch)


def test_download_errors_keep_their_own_message():
    def too_big(url):
        raise UserFixableError("https://x is larger than 5 MB; import a CSV export instead")

    def offline(url):
        raise OSError("timed out")

    sheet = "https://docs.google.com/spreadsheets/d/SHEET_ID/edit"
    with pytest.raises(UserFixableError, match="larger than 5 MB"):
        read_mastersheet(sheet, DOMAIN, fetch=too_big)
    with pytest.raises(UserFixableError, match="timed out") as caught:
        read_mastersheet(sheet, DOMAIN, fetch=offline)
    assert "مش متشارك" not in str(caught.value)


def test_duplicate_merge_fills_blanks_and_keeps_both_urls(tmp_path):
    u1, u2 = f"https://{DOMAIN}/a/", f"https://{DOMAIN}/b/"
    tabs = {
        "One": [["Topic", "KW", "Urls"], ["fill me", "x", None], ["clash", "x", u1]],
        "Two": [["Topic", "KW", "Urls", "Status", "Doc"],
                ["fill me", "y", u1, "existing", DOC], ["clash", "y", u2, None, None]],
    }
    rows, report = read(tmp_path, tabs)
    fill, clash = rows
    assert (fill.url, fill.client_doc, fill.marked_existing) == (u1, DOC, True)
    assert (clash.url, clash.references) == (u1, (u2,))
    assert any("Two#3" in line and u2 in line for line in report)
    assert not any("Two#2" in line and "https" in line for line in report)


def test_same_header_twice_does_not_overwrite_notes(tmp_path):
    rows, _ = read(tmp_path, {"T": [["Topic", "Note", "Note"], ["a", "first", "second"]]})
    assert rows[0].notes == {"Note": "first", "Note (col3)": "second"}


def test_missing_file_is_user_fixable(tmp_path):
    with pytest.raises(UserFixableError, match="not found"):
        read_mastersheet(str(tmp_path / "nope.xlsx"), DOMAIN)


# ---- an unshared Google Sheet answered with HTTP 401/403 (ledger #15)

SHEET = "https://docs.google.com/spreadsheets/d/SHEET_ID/edit"


def _http_error(code):
    import urllib.error

    def fetch(url):
        raise urllib.error.HTTPError(url, code, "Unauthorized", {}, None)
    return fetch


@pytest.mark.parametrize("code", [401, 403])
def test_a_401_or_403_from_a_sheet_link_says_share_it_or_download_it(code):
    with pytest.raises(UserFixableError, match=r"مش متشارك.*\.xlsx") as caught:
        read_mastersheet(SHEET, DOMAIN, fetch=_http_error(code))
    assert "inventory import" not in str(caught.value)


@pytest.mark.parametrize("code", [401, 403])
def test_the_default_download_turns_a_401_or_403_into_the_share_hint(monkeypatch, code):
    import urllib.error

    from contentlib import inventory

    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, code, "Forbidden", {}, None)

    monkeypatch.setattr(inventory, "_open", refuse)
    with pytest.raises(UserFixableError, match=r"مش متشارك.*\.xlsx") as caught:
        read_mastersheet(SHEET, DOMAIN)
    assert "inventory import" not in str(caught.value)


def test_a_broken_http_answer_is_a_fixable_error_not_a_traceback():
    import http.client

    def broken(url):
        raise http.client.IncompleteRead(b"")

    with pytest.raises(UserFixableError, match="xlsx"):
        read_mastersheet(SHEET, DOMAIN, fetch=broken)


def test_a_404_from_a_plain_link_is_not_called_unshared():
    with pytest.raises(UserFixableError) as caught:
        read_mastersheet("https://example.com/sheet.xlsx", DOMAIN, fetch=_http_error(404))
    assert "مش متشارك" not in str(caught.value)


# ---- a hyperlinked keyword cell is its displayed text (code review H1)

def _linked_sheet(tmp_path, links: dict[str, str], rows: list[list[object]]) -> str:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Courses"
    for row in rows:
        sheet.append(row)
    for ref, target in links.items():
        sheet[ref].hyperlink = target
    path = tmp_path / "linked.xlsx"
    workbook.save(path)
    return str(path)


def test_a_hyperlinked_keyword_cell_keeps_its_text_and_its_link_is_classified(tmp_path):
    rows = [["Topic", "KWs", "Status"], ["كورس تجويد اونلاين", "تعلم التجويد", "Done"],
            ["حفظ القرآن للأطفال", "حفظ القرآن", None], ["quran app", "app", None]]
    links = {"A2": DOC, "A3": f"https://{DOMAIN}/kids-quran/", "B3": f"https://{DOMAIN}/hifz/"}
    found, _ = read_mastersheet(_linked_sheet(tmp_path, links, rows), DOMAIN)
    by_keyword = {r.main_keyword: r for r in found}
    assert list(by_keyword) == ["كورس تجويد اونلاين", "حفظ القرآن للأطفال", "quran app"]
    assert by_keyword["كورس تجويد اونلاين"].client_doc == DOC
    kids = by_keyword["حفظ القرآن للأطفال"]
    assert (kids.url, kids.secondary) == (f"https://{DOMAIN}/kids-quran/", ("حفظ القرآن",))


def test_a_linked_label_in_another_column_still_gives_its_target(tmp_path):
    rows = [["Topic", "KWs", "Doc"], ["tajweed course", "tajweed", "Brief"]]
    found, _ = read_mastersheet(_linked_sheet(tmp_path, {"C2": DOC}, rows), DOMAIN)
    assert found[0].client_doc == DOC


def test_a_keyword_cell_that_shows_only_a_url_is_skipped_with_a_reason(tmp_path):
    tabs = {"T": [["Topic", "KW"], [f"https://{DOMAIN}/x/", "a"], [f"www.{DOMAIN}/y/", "b"], ["real kw", "c"]]}
    rows, report = read(tmp_path, tabs)
    assert [r.main_keyword for r in rows] == ["real kw"]
    assert any("T#2" in line and "رابط" in line for line in report)
    assert any("T#3" in line for line in report)


# ---- Arabic and annotated main-keyword headers (code review L1)

@pytest.mark.parametrize("header", ["الكلمة المفتاحية الرئيسية", "الكلمه المفتاحيه الرئيسيه", "الكلمة الرئيسية",
                                    "Main Keyword (EMQ)", "Main KW", "Primary Keyword"])
def test_common_main_keyword_headers_are_recognised(tmp_path, header):
    rows, report = read(tmp_path, {"T": [[header, "KWs"], ["كورس قرآن", "حفظ"]]})
    assert [r.main_keyword for r in rows] == ["كورس قرآن"], report


def test_arabic_secondary_header_is_recognised(tmp_path):
    rows, _ = read(tmp_path, {"T": [["الكلمة المفتاحية الرئيسية", "الكلمات الثانوية"], ["كورس قرآن", "حفظ | تجويد"]]})
    assert rows[0].secondary == ("حفظ", "تجويد")


# ---- own-site URLs typed without a scheme or on a subdomain (code review M2, L2)

@pytest.mark.parametrize(("cell", "url"), [
    (f"{DOMAIN}/courses/", f"https://{DOMAIN}/courses/"),
    (f"www.{DOMAIN}/x", f"https://www.{DOMAIN}/x"),
    (f"https://ar.{DOMAIN}/courses/", f"https://ar.{DOMAIN}/courses/"),
    (f"ar.{DOMAIN}/blog/a", f"https://ar.{DOMAIN}/blog/a"),
])
def test_own_urls_without_a_scheme_or_on_a_subdomain_are_the_page_url(tmp_path, cell, url):
    rows, _ = read(tmp_path, {"T": [["Topic", "KW", "URL"], ["kw", "a", cell]]})
    assert rows[0].url == url
    assert rows[0].notes == {}


@pytest.mark.parametrize("cell", [f"not{DOMAIN}/x", f"https://{DOMAIN}.evil.com/x", DOMAIN, "node.js"])
def test_foreign_or_bare_hosts_are_not_the_page_url(tmp_path, cell):
    rows, _ = read(tmp_path, {"T": [["Topic", "KW", "URL"], ["kw", "a", cell]]})
    assert rows[0].url == ""
