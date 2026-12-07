from contentlib import serp_parse


def organic(rank, url, title, **extra):
    return {"type": "organic", "rank_group": rank, "rank_absolute": rank + 2, "url": url,
            "domain": url.split("/")[2], "title": title, "description": "وصف", **extra}


def raw_serp(*items):
    return {"keyword": "فضل سورة الملك", "check_url": "https://www.google.com/search?q=x",
            "item_types": ["organic"], "items": list(items), "datetime": "2026-12-03 10:00:00 +00:00"}


SNIPPET_PARAGRAPH = {
    "type": "featured_snippet", "rank_absolute": 1, "domain": "mawdoo3.com",
    "url": "https://mawdoo3.com/a", "title": "فضل سورة الملك",
    "description": "سورة الملك تشفع لصاحبها حتى يغفر له، وهي المانعة من عذاب القبر.", "table": None,
}


def test_parse_keeps_the_top_ten_organic_results_in_rank_order():
    items = [organic(n, f"https://site{n}.com/page", f"عنوان {n}") for n in range(1, 13)]
    snapshot = serp_parse.parse_serp(raw_serp(*items), "فضل سورة الملك")
    assert [r.position for r in snapshot.organic] == list(range(1, 11))
    assert snapshot.organic[0].url == "https://site1.com/page"
    assert snapshot.keyword == "فضل سورة الملك"


def test_parse_reads_result_details_used_as_signals():
    item = organic(1, "https://shop.com/p/1", "منتج", price={"current": 10, "is_price_range": False},
                   rating={"value": 4.5}, timestamp="2026-01-01 00:00:00 +00:00", breadcrumb="shop › p")
    result = serp_parse.parse_serp(raw_serp(item)).organic[0]
    assert result.has_price and not result.is_price_range
    assert result.has_rating and result.published.startswith("2026-01-01")
    assert result.breadcrumb == "shop › p"


def test_features_paa_and_related_are_collected():
    snapshot = serp_parse.parse_serp(raw_serp(
        SNIPPET_PARAGRAPH,
        organic(1, "https://a.com/x", "عنوان"),
        {"type": "people_also_ask", "rank_absolute": 3,
         "items": [{"title": "ما فضل سورة الملك؟"}, {"title": "متى تقرأ سورة الملك؟"}]},
        {"type": "video", "rank_absolute": 4, "items": []},
        {"type": "related_searches", "rank_absolute": 20, "items": ["فضل سورة الملك قبل النوم", "سورة الملك مكتوبة"]},
        {"type": "people_also_search", "rank_absolute": 21, "items": ["سورة الملك مكتوبة", "تفسير سورة الملك"]},
        {"type": "ai_overview", "rank_absolute": 0},
    ))
    assert snapshot.paa == ("ما فضل سورة الملك؟", "متى تقرأ سورة الملك؟")
    assert snapshot.related == ("فضل سورة الملك قبل النوم", "سورة الملك مكتوبة", "تفسير سورة الملك")
    assert snapshot.features == ("featured_snippet_paragraph", "people_also_ask", "video", "video_top", "ai_overview")
    assert snapshot.featured_snippet == "paragraph"
    assert snapshot.featured_snippet_url == "https://mawdoo3.com/a"


def test_snippet_shape_is_table_list_or_paragraph():
    table = {**SNIPPET_PARAGRAPH, "table": {"table_header": ["أ", "ب"], "table_content": [["1", "2"]]}}
    listed = {**SNIPPET_PARAGRAPH, "description": "1. توضأ\n2. استقبل القبلة\n3. اقرأ السورة\n4. ادع"}
    bullets = {**SNIPPET_PARAGRAPH, "description": "الوضوء · استقبال القبلة · القراءة · الدعاء"}
    assert serp_parse.snippet_shape(table) == "table"
    assert serp_parse.snippet_shape(listed) == "list"
    assert serp_parse.snippet_shape(bullets) == "list"
    assert serp_parse.snippet_shape(SNIPPET_PARAGRAPH) == "paragraph"


def test_a_video_block_low_on_the_page_is_not_a_strong_video_signal():
    snapshot = serp_parse.parse_serp(raw_serp(
        organic(1, "https://a.com/x", "عنوان"), {"type": "video", "rank_absolute": 9, "items": []}))
    assert "video" in snapshot.features and "video_top" not in snapshot.features


def test_empty_or_missing_result_gives_an_empty_snapshot():
    snapshot = serp_parse.parse_serp(None, "كلمة")
    assert snapshot.organic == () and snapshot.features == () and snapshot.featured_snippet is None


def test_slim_keeps_everything_the_parser_needs():
    raw = raw_serp(
        SNIPPET_PARAGRAPH,
        organic(1, "https://a.com/blog/x", "عنوان", price={"current": 5, "is_price_range": True},
                rating={"value": 4}, timestamp="2026-01-01", extra_field="x" * 500,
                links=[{"type": "link_element", "title": "t"}]),
        {"type": "people_also_ask", "rank_absolute": 3, "items": [
            {"title": "سؤال؟", "expanded_element": [{"description": "y" * 2000, "url": "https://b.com"}]}]},
        {"type": "related_searches", "rank_absolute": 9, "items": ["كلمة قريبة"]},
        {"type": "video", "rank_absolute": 2, "items": [{"title": "v", "source": "YouTube"}]},
    )
    slim = serp_parse.slim(raw)
    assert serp_parse.parse_serp(slim, "ك") == serp_parse.parse_serp(raw, "ك")
    assert "extra_field" not in slim["items"][1] and "links" not in slim["items"][1]
    assert len(str(slim)) < len(str(raw)) / 2
    assert slim["check_url"] == raw["check_url"]


GOTO = "https://google.com/goto?url=CAESlQIBxCJF14ra"


def test_a_google_redirect_left_unresolved_has_no_address_and_its_site_comes_from_the_breadcrumb():
    raw = raw_serp(
        organic(1, GOTO, "كيف أحفظ القرآن", breadcrumb="https://www.annajah.net"),
        organic(2, GOTO, "فيديو", breadcrumb="أكثر من ٢٫٢ ألف تفاعل"),
        organic(3, "https://mawdoo3.com/حفظ", "حفظ القرآن"),
    )
    first, second, third = serp_parse.parse_serp(raw, "ك").organic
    assert (first.url, first.domain) == ("", "annajah.net")
    assert (second.url, second.domain) == ("", "")
    assert (third.url, third.domain) == ("https://mawdoo3.com/حفظ", "mawdoo3.com")
    assert serp_parse.unresolved_count(raw) == 2
    assert serp_parse.unresolved_count(serp_parse.slim(raw)) == 2


def test_only_google_redirects_count_as_unresolved():
    assert serp_parse.is_google_redirect("https://www.google.com/goto?url=x")
    assert serp_parse.is_google_redirect("http://google.com.eg/goto?url=x")
    assert not serp_parse.is_google_redirect("https://site.com/goto?url=x")
    assert not serp_parse.is_google_redirect("https://www.google.com/search?q=x")
    assert not serp_parse.is_google_redirect("")


def test_snapshot_exposes_the_snippet_owner_without_www_and_its_text():
    item = {**SNIPPET_PARAGRAPH, "url": "https://www.mawdoo3.com/a"}
    snapshot = serp_parse.parse_serp(raw_serp(item))
    assert snapshot.featured_snippet_domain == "mawdoo3.com"
    assert snapshot.featured_snippet_text == SNIPPET_PARAGRAPH["description"]


def test_snapshot_without_a_snippet_has_empty_owner_and_text():
    snapshot = serp_parse.parse_serp(raw_serp(organic(1, "https://a.com/x", "عنوان")))
    assert snapshot.featured_snippet is None
    assert snapshot.featured_snippet_domain == "" and snapshot.featured_snippet_text == ""


def test_a_slim_cache_entry_written_before_the_change_still_parses():
    old = {"keyword": "k", "items": [{"type": "featured_snippet", "rank_absolute": 1,
                                       "url": "https://x.com/a", "title": "t"}]}
    snapshot = serp_parse.parse_serp(old)
    assert snapshot.featured_snippet_domain == "x.com" and snapshot.featured_snippet_text == ""
    kept = serp_parse.slim(raw_serp(SNIPPET_PARAGRAPH))["items"][0]
    assert kept["description"] == SNIPPET_PARAGRAPH["description"]
