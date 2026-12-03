import gzip
import socket

import pytest

from contentlib import inventory
from contentlib.errors import UserFixableError
from contentlib.niche import load_niche

URLSET = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/%D9%81%D8%B6%D9%84-%D8%B3%D9%88%D8%B1%D8%A9-%D8%A7%D9%84%D9%85%D9%84%D9%83/</loc>
       <lastmod>2026-01-02</lastmod></url>
  <url><loc>https://example.com/blog/tafsir-surah-al-mulk</loc></url>
</urlset>"""

INDEX = """<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.com/post-sitemap.xml</loc></sitemap>
  <sitemap><loc>https://example.com/page-sitemap.xml</loc></sitemap>
  <sitemap><loc>https://evil.test/other.xml</loc></sitemap>
</sitemapindex>"""


def fake_fetch(documents):
    calls = []

    def fetch(url):
        calls.append(url)
        return documents[url].encode() if isinstance(documents[url], str) else documents[url]

    fetch.calls = calls
    return fetch


def test_fetch_sitemap_reads_a_urlset_with_decoded_slugs():
    fetch = fake_fetch({"https://example.com/sitemap.xml": URLSET})
    rows = inventory.fetch_sitemap("https://example.com/sitemap.xml", fetch)
    assert rows[0]["slug"] == "فضل-سورة-الملك"
    assert rows[0]["lastmod"] == "2026-01-02"
    assert rows[1] == {"url": "https://example.com/blog/tafsir-surah-al-mulk", "slug": "tafsir-surah-al-mulk",
                       "title": "", "lastmod": ""}


def test_fetch_sitemap_follows_an_index_but_only_on_the_same_site():
    fetch = fake_fetch({
        "https://example.com/sitemap.xml": INDEX,
        "https://example.com/post-sitemap.xml": URLSET,
        "https://example.com/page-sitemap.xml": URLSET,
    })
    rows = inventory.fetch_sitemap("https://example.com/sitemap.xml", fetch)
    assert "https://evil.test/other.xml" not in fetch.calls
    assert len(rows) == 2  # duplicates across children are listed once


def test_fetch_sitemap_limits_children_and_urls(monkeypatch):
    monkeypatch.setattr(inventory, "MAX_SITEMAPS", 1)
    monkeypatch.setattr(inventory, "MAX_URLS", 1)
    fetch = fake_fetch({
        "https://example.com/sitemap.xml": INDEX,
        "https://example.com/post-sitemap.xml": URLSET,
        "https://example.com/page-sitemap.xml": URLSET,
    })
    rows = inventory.fetch_sitemap("https://example.com/sitemap.xml", fetch)
    assert len(rows) == 1
    assert fetch.calls.count("https://example.com/page-sitemap.xml") == 0


@pytest.mark.parametrize("marker", ["<!DOCTYPE foo>", "<!ENTITY x 'y'>", "<!doctype foo>"])
def test_fetch_sitemap_refuses_entity_documents(marker):
    bomb = f'<?xml version="1.0"?>{marker}<urlset><url><loc>https://example.com/a</loc></url></urlset>'
    with pytest.raises(UserFixableError, match="DOCTYPE|ENTITY"):
        inventory.fetch_sitemap("https://example.com/s.xml", fake_fetch({"https://example.com/s.xml": bomb}))


def test_fetch_sitemap_rejects_bad_xml_and_bad_schemes():
    with pytest.raises(UserFixableError, match="not valid XML"):
        inventory.fetch_sitemap("https://example.com/s.xml", fake_fetch({"https://example.com/s.xml": "<urlset>"}))
    with pytest.raises(UserFixableError, match="http"):
        inventory.fetch_sitemap("file:///etc/passwd", fake_fetch({}))


def test_fetch_sitemap_reads_gzip_documents():
    packed = gzip.compress(URLSET.encode())
    rows = inventory.fetch_sitemap("https://example.com/s.xml.gz", fake_fetch({"https://example.com/s.xml.gz": packed}))
    assert len(rows) == 2


def test_fetch_sitemap_ignores_unknown_roots():
    with pytest.raises(UserFixableError, match="sitemap"):
        inventory.fetch_sitemap("https://example.com/s.xml", fake_fetch({"https://example.com/s.xml": "<html/>"}))


def test_default_fetch_refuses_non_http_schemes():
    with pytest.raises(UserFixableError, match="http"):
        inventory.default_fetch("ftp://example.com/sitemap.xml")


def test_default_fetch_never_connects_to_a_host_inside_the_network(monkeypatch):
    attempts = []
    internal = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 80))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: internal)
    monkeypatch.setattr(socket, "create_connection", lambda address, *args, **kwargs: attempts.append(address))
    with pytest.raises(UserFixableError, match="Could not download"):
        inventory.default_fetch("http://metadata.example/sitemap.xml")
    assert attempts == []


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self, limit=-1):
        return self.body[:limit] if limit >= 0 else self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_default_fetch_sends_generic_user_agent_and_caps_size(monkeypatch):
    seen = {}

    def fake_open(request, timeout):
        seen["agent"] = request.get_header("User-agent")
        seen["timeout"] = timeout
        return FakeResponse(b"x" * (inventory.MAX_BYTES + 10))

    monkeypatch.setattr(inventory, "_open", fake_open)
    with pytest.raises(UserFixableError, match="larger"):
        inventory.default_fetch("https://example.com/sitemap.xml")
    assert seen["agent"] == "content-agent/1.0" and seen["timeout"] == inventory.FETCH_TIMEOUT_SECONDS

    monkeypatch.setattr(inventory, "_open", lambda request, timeout: FakeResponse(b"<urlset/>"))
    assert inventory.default_fetch("https://example.com/sitemap.xml") == b"<urlset/>"


def test_import_csv_accepts_screaming_frog_and_wordpress_headers(tmp_path):
    frog = tmp_path / "frog.csv"
    frog.write_text("Address,Title 1,Status\nhttps://example.com/a-b,عنوان,200\n,no url,200\nmailto:x,bad,200\n",
                    encoding="utf-8-sig")
    rows = inventory.import_csv(frog)
    assert rows == [{"url": "https://example.com/a-b", "slug": "a-b", "title": "عنوان", "lastmod": ""}]
    wp = tmp_path / "wp.csv"
    wp.write_text("URL,Title\nhttps://example.com/x/,X page\n", encoding="utf-8")
    assert inventory.import_csv(wp)[0]["title"] == "X page"


def test_import_csv_needs_a_url_column_and_some_rows(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("name,title\na,b\n", encoding="utf-8")
    with pytest.raises(UserFixableError, match="url"):
        inventory.import_csv(bad)
    empty = tmp_path / "empty.csv"
    empty.write_text("url,title\n", encoding="utf-8")
    with pytest.raises(UserFixableError, match="no usable"):
        inventory.import_csv(empty)
    with pytest.raises(UserFixableError, match="does not exist"):
        inventory.import_csv(tmp_path / "missing.csv")


def test_save_and_load_inventory_round_trip(tmp_path):
    (tmp_path / "niche.md").write_text(
        "---\nname: q\ndomain: example.com\nlanguage_code: ar\nlocation_code: 2818\n---\n# n\n", encoding="utf-8")
    niche = load_niche(tmp_path)
    assert inventory.load_inventory(niche) == []
    rows = [{"url": "https://example.com/a", "slug": "a", "title": "ت", "lastmod": ""}]
    inventory.save_inventory(niche, rows)
    assert inventory.load_inventory(niche) == rows


def test_match_pages_uses_the_better_of_title_and_slug_and_a_threshold():
    pages = [
        {"id": "fadl", "main_keyword": "فضل سورة الملك"},
        {"id": "tafsir", "main_keyword": "تفسير سورة الملك"},
        {"id": "other", "main_keyword": "حكم الصيام"},
    ]
    inv = [
        {"url": "https://example.com/1", "slug": "فضل-سورة-الملك", "title": "", "lastmod": ""},
        {"url": "https://example.com/2", "slug": "p2", "title": "تفسير سورة الملك كاملا", "lastmod": ""},
        {"url": "https://example.com/3", "slug": "contact", "title": "اتصل بنا", "lastmod": ""},
    ]
    matches = inventory.match_pages(pages, inv)
    assert [(m["page_id"], m["url"]) for m in matches] == [
        ("fadl", "https://example.com/1"), ("tafsir", "https://example.com/2")]
    assert matches[0]["score"] == 1.0 and matches[1]["score"] >= inventory.INVENTORY_MATCH_MIN
    assert matches[0]["main_keyword"] == "فضل سورة الملك"


def test_match_report_is_arabic_and_lists_matches():
    text = inventory.match_report(
        [{"page_id": "fadl", "main_keyword": "فضل سورة الملك", "url": "https://example.com/1", "score": 0.8}], 3)
    assert "مطابقة" in text and "fadl" in text and "https://example.com/1" in text and "1 من 3" in text
