"""Pure analysis of the pages read for a brief: length, shared headings, terms, questions."""
from briefkit import PAGE_ID, parsed, setup

from contentlib import briefdata, mapio
from contentlib.briefdata import ReadPage
from contentlib.textutils import normalize_text

KEYWORD = "فضل سورة الملك"


def page(position, headings=(), text="", url=None, title="t"):
    return ReadPage(position, url or f"https://s{position}.com/p", title, "content_parsing",
                    tuple(headings), text)


# ---- length

def test_length_reports_median_range_and_a_suggested_window():
    stats = briefdata.length_stats([1000, 1500, 2000])
    assert stats["pages"] == 3 and stats["median"] == 1500 and stats["min"] == 1000 and stats["max"] == 2000
    low, high = stats["suggested"]["min_words"], stats["suggested"]["max_words"]
    assert low == 1500 < high
    assert stats["outliers_removed"] == 0 and stats["p75"] == 1750


def test_length_min_is_median_after_dropping_outliers():
    stats = briefdata.length_stats([1000, 1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800, 15000])
    assert stats["outliers_removed"] == 1
    assert stats["median"] == 1400
    assert stats["suggested"]["min_words"] == 1400
    assert stats["suggested"]["max_words"] == 1800  # max(p75=1600, 1400*1.3=1820) -> 1820 rounded to 50


def test_length_with_few_pages_keeps_all():
    stats = briefdata.length_stats([800, 1200])
    assert stats["outliers_removed"] == 0 and stats["suggested"]["min_words"] == 1000


def test_length_ignores_empty_pages_and_survives_no_pages():
    assert briefdata.length_stats([0, 800, 0])["pages"] == 1
    empty = briefdata.length_stats([])
    assert empty["pages"] == 0 and empty["median"] is None and empty["suggested"] is None


def test_length_suggestion_is_always_a_valid_window_even_for_tiny_pages():
    suggested = briefdata.length_stats([12])["suggested"]
    assert 0 < suggested["min_words"] < suggested["max_words"]


# ---- headings

def test_common_headings_cluster_similar_texts_and_sort_by_pages():
    pages = [
        page(1, [(2, "فضل سورة الملك"), (2, "نزول السورة"), (3, "تفاصيل فريدة")]),
        page(2, [(2, "فضل قراءة سورة الملك"), (2, "نزول السورة")]),
        page(3, [(2, "نزول السورة"), (2, "الفضل في الحديث الشريف")]),
    ]
    found = briefdata.common_headings(pages)
    assert found[0]["text"] == "نزول السورة" and found[0]["pages"] == 3 and found[0]["level"] == 2
    cluster = next(c for c in found if "فضل" in c["text"])
    assert cluster["pages"] == 2 and len(cluster["variants"]) >= 1
    assert all(c["pages"] >= 2 for c in found)


def test_common_headings_drop_boilerplate_and_other_levels():
    pages = [page(n, [(2, "اترك تعليقا"), (2, "مقالات ذات صلة"), (1, "عنوان رئيسي"), (2, "Related Posts"),
                      (2, "شرح الآيات")]) for n in (1, 2)]
    texts = [c["text"] for c in briefdata.common_headings(pages)]
    assert texts == ["شرح الآيات"]


def test_boilerplate_list_is_written_in_normalized_arabic():
    for entry in briefdata.BOILERPLATE_HEADINGS:
        assert entry == normalize_text(entry), f"not normalized: {entry}"


def test_boilerplate_matches_spelling_variants_after_normalization():
    assert briefdata.is_boilerplate("مقالات ذات صلة")
    assert briefdata.is_boilerplate("اترك تعليقاً")
    assert briefdata.is_boilerplate("Table of Contents")
    assert not briefdata.is_boilerplate("شرح الآيات")


# ---- terms

def test_terms_need_two_pages_and_skip_the_keyword_and_stopwords():
    pages = [
        page(1, text="عذاب القبر وحماية المؤمن من عذاب القبر في سورة الملك ثم الشفاعة"),
        page(2, text="تقرأ السورة لأنها تمنع عذاب القبر وهي شفاعة للمؤمن"),
        page(3, text="كلمة وحيدة تظهر هنا فقط يوسف"),
    ]
    found = briefdata.term_candidates(pages, KEYWORD)
    terms = {item["term"]: item for item in found}
    assert any("عذاب القبر" in term for term in terms)
    assert all(item["pages"] >= 2 for item in found)
    assert not any("يوسف" in term for term in terms)
    assert not any(token in term.split() for term in terms for token in ("سورة", "الملك", "في", "من"))
    top = max(found, key=lambda item: item["count"])
    assert top["count"] >= 2


def test_terms_work_for_english_pages():
    pages = [page(1, text="Espresso machine guide: grind size and water pressure matter. Grind size again."),
             page(2, text="Choose grind size carefully, and mind the water pressure.")]
    terms = [item["term"] for item in briefdata.term_candidates(pages, "espresso machine")]
    assert any("grind size" in term for term in terms) and any("water pressure" in term for term in terms)
    assert not any("espresso" in term for term in terms)


def test_terms_are_sorted_by_pages_then_count_and_limited():
    text = " ".join(f"كلمه{n}" for n in range(200))
    pages = [page(1, text=text), page(2, text=text)]
    assert len(briefdata.term_candidates(pages, "x")) <= briefdata.TERMS_LIMIT


# ---- questions

def test_is_question_covers_arabic_and_english_interrogatives():
    for text in ("هل يجوز قراءة السورة", "ما فضل سورة الملك؟", "كيف أحفظ السورة", "لماذا نقرأها", "كم عدد آياتها",
                 "What is the best time", "How to read it", "من هو الراوي؟", "Is it allowed"):
        assert briefdata.is_question(text), text
    for text in ("فضل سورة الملك", "من فضائل السورة", "تفسير الآيات", "Benefits of reading"):
        assert not briefdata.is_question(text), text


def test_questions_merge_paa_related_and_headings_without_duplicates():
    pages = [page(1, [(2, "ما فضل سورة الملك؟"), (2, "هل تقرأ في الصلاة؟"), (2, "شرح")]),
             page(2, [(3, "هل تقرأ في الصلاة؟")])]
    found = briefdata.question_candidates(
        paa=["ما فضل سورة الملك؟", "ما هو فضل سورة الملك"], related=["سورة الملك للأطفال", "كيف احفظ سورة الملك"],
        pages=pages)
    by_text = {item["text"]: item for item in found}
    assert list(by_text)[0] == "ما فضل سورة الملك؟" and by_text["ما فضل سورة الملك؟"]["source"] == "paa"
    assert by_text["كيف احفظ سورة الملك"]["source"] == "related"
    assert "سورة الملك للأطفال" not in by_text
    heading = by_text["هل تقرأ في الصلاة؟"]
    assert heading["source"] == "heading" and heading["pages"] == 2
    assert len({normalize_text(text) for text in by_text}) == len(by_text)
    assert not any(item["text"] == "ما هو فضل سورة الملك" for item in found)


def test_question_words_are_normalized_arabic():
    for word in briefdata.INTERROGATIVES_AR:
        assert word == normalize_text(word), word


# ---- snippet and page selection

def test_snippet_target_prefers_the_serp_shape_over_the_format():
    assert briefdata.snippet_target("list", "paragraph") == {"target": "list", "source": "serp"}
    assert briefdata.snippet_target(None, "table") == {"target": "table", "source": "format"}
    assert briefdata.snippet_target("none", "paragraph") == {"target": "paragraph", "source": "format"}


def rows(types):
    return [{"position": i, "url": f"https://s{i}.com/x", "content_type": t} for i, t in enumerate(types, start=1)]


def test_select_pages_prefers_the_planned_type_in_serp_order():
    results = rows(["video", "blog_post", "forum", "blog_post", "blog_post", "blog_post", "blog_post"])
    chosen = briefdata.select_pages(results, "blog_post", 3)
    assert [r["position"] for r in chosen] == [2, 4, 5]


def test_select_pages_fills_with_the_next_results_when_fewer_than_two_match():
    results = rows(["video", "blog_post", "forum", "video", "tool", "tool"])
    chosen = briefdata.select_pages(results, "blog_post", 4)
    assert [r["position"] for r in chosen] == [1, 2, 3, 4]
    assert briefdata.select_pages(rows(["tool", "tool"]), "blog_post", 5) == rows(["tool", "tool"])
    assert briefdata.select_pages([{"position": 1, "url": "", "content_type": "blog_post"}], "blog_post", 5) == []


def serp_record(features, snippet=None, shape=None):
    found = {"serp_features": features, "featured_snippet": shape}
    record = {"keyword": "k", "classification": found, "paa": [], "related": [], "results": []}
    return {**record, "snippet": snippet} if snippet is not None else record


def test_serp_section_reports_snippet_owner_shape_text_and_ai_overview():
    record = serp_record(["featured_snippet_list", "ai_overview"],
                         {"owner": "mawdoo3.com", "text": "1. أ\n2. ب\n3. ج"}, "list")
    assert briefdata._serp_section(record)["snippet"] == {
        "owner": "mawdoo3.com", "shape": "list", "text": "1. أ\n2. ب\n3. ج", "ai_overview": True}


def test_serp_section_snippet_is_empty_for_a_record_stored_before_the_change():
    snippet = briefdata._serp_section(serp_record(["people_also_ask"]))["snippet"]
    assert snippet == {"owner": None, "shape": None, "text": None, "ai_overview": False}
    assert briefdata._serp_section(serp_record([]))["featured_snippet"] is None


# ---- current_page: a live page that is to be rewritten

LIVE_URL = "https://example.com/old-fadl/"
LIVE_INTRO = ("فضل سورة الملك عظيم في السنة النبوية فهي تشفع لقارئها وتنجيه من عذاب القبر كما ورد في الأحاديث "
              "الصحيحة ولذلك يحرص المسلمون على قراءتها كل ليلة قبل النوم طلبا للأجر والحفظ")
LIVE_ITEM = parsed([(1, "فضل سورة الملك"), (2, "نزول السورة"), (3, "سبب التسمية")], LIVE_INTRO)


def _live_setup(tmp_path, monkeypatch, *, item=LIVE_ITEM, status="needs_rewrite"):
    niche, fake, fetcher = setup(tmp_path, monkeypatch, status=status)
    data = mapio.load_map(niche.paths.topical_map)
    mapio.save_map(niche.paths.topical_map, mapio.update_page(data, PAGE_ID, {"existing_url": LIVE_URL}),
                   known_types=niche.known_types)
    fake.pages[LIVE_URL] = item
    return niche, fake, fetcher


def test_current_page_measures_the_live_page_against_the_competitors(tmp_path, monkeypatch):
    niche, fake, fetcher = _live_setup(tmp_path, monkeypatch)
    data = briefdata.run(niche, fetcher, PAGE_ID, approve_cost=True)
    current = data["current_page"]
    words = len(LIVE_INTRO.split())
    assert current["url"] == LIVE_URL and current["words"] == words
    assert current["median_gap"] == data["length"]["median"] - words > 0
    assert current["answer_first"] is True
    assert current["headings"] == [{"level": 1, "text": "فضل سورة الملك"}, {"level": 2, "text": "نزول السورة"},
                                   {"level": 3, "text": "سبب التسمية"}]
    assert current["text_path"] == f"briefs/{PAGE_ID}.current.md" and "missing_must_cover" not in current
    markdown = niche.paths.brief_current(PAGE_ID).read_text(encoding="utf-8")
    assert markdown.startswith("# فضل سورة الملك\n\n" + LIVE_INTRO) and "## نزول السورة" in markdown
    assert fake.count("page") == 11  # ten competitors and the live page


def _set_page(niche, changes):
    data = mapio.load_map(niche.paths.topical_map)
    mapio.save_map(niche.paths.topical_map, mapio.update_page(data, PAGE_ID, changes), known_types=niche.known_types)


def test_a_gap_promoted_planned_page_with_an_existing_url_is_not_a_rewrite(tmp_path, monkeypatch):
    niche, fake, fetcher = _live_setup(tmp_path, monkeypatch, status="planned")
    row = mapio.find_page(mapio.load_map(niche.paths.topical_map), PAGE_ID)
    base_niche, _, base_fetcher = setup(tmp_path / "base", monkeypatch)
    base_row = mapio.find_page(mapio.load_map(base_niche.paths.topical_map), PAGE_ID)
    assert (briefdata._plan(niche, fetcher, row, False)[0].requests
            == briefdata._plan(base_niche, base_fetcher, base_row, False)[0].requests)
    data = briefdata.run(niche, fetcher, PAGE_ID, approve_cost=True)
    assert "current_page" not in data and fake.count("page") == 10


def test_a_page_that_went_through_needs_rewrite_is_still_a_rewrite_once_briefed(tmp_path, monkeypatch):
    niche, fake, fetcher = _live_setup(tmp_path, monkeypatch, status="briefed")
    _set_page(niche, {"history": [{"at": "2026-12-01", "from": "planned", "to": "needs_rewrite", "by": "x"},
                                  {"at": "2026-12-02", "from": "needs_rewrite", "to": "briefed", "by": "x"}]})
    assert "current_page" in briefdata.run(niche, fetcher, PAGE_ID, approve_cost=True)


def test_current_page_answer_first_is_false_when_the_intro_does_not_answer(tmp_path, monkeypatch):
    item = parsed([(1, "عنوان"), (2, "قسم")], "كلمات قليلة")
    niche, _, fetcher = _live_setup(tmp_path, monkeypatch, item=item)
    assert briefdata.run(niche, fetcher, PAGE_ID, approve_cost=True)["current_page"]["answer_first"] is False


def test_a_planned_page_has_no_current_page_and_no_current_file(tmp_path, monkeypatch):
    niche, fake, fetcher = setup(tmp_path, monkeypatch)
    data = briefdata.run(niche, fetcher, PAGE_ID, approve_cost=True)
    assert "current_page" not in data and not niche.paths.brief_current(PAGE_ID).exists()
    assert fake.count("page") == 10


def test_an_unreadable_live_page_is_a_warning_not_a_failure(tmp_path, monkeypatch):
    niche, fake, fetcher = _live_setup(tmp_path, monkeypatch)
    del fake.pages[LIVE_URL]
    data = briefdata.run(niche, fetcher, PAGE_ID, approve_cost=True)
    assert "current_page" not in data and not niche.paths.brief_current(PAGE_ID).exists()
    assert any(LIVE_URL in warning for warning in data["warnings"])


def test_the_cost_estimate_counts_the_live_page_until_it_is_cached(tmp_path, monkeypatch):
    niche, _, fetcher = _live_setup(tmp_path, monkeypatch)
    page_row = mapio.find_page(mapio.load_map(niche.paths.topical_map), PAGE_ID)
    plan, _ = briefdata._plan(niche, fetcher, page_row, False)
    planned_niche, _, planned_fetcher = setup(tmp_path / "other", monkeypatch)
    base, _ = briefdata._plan(planned_niche, planned_fetcher, mapio.find_page(
        mapio.load_map(planned_niche.paths.topical_map), PAGE_ID), False)
    assert plan.requests == base.requests + 1 and plan.usd > base.usd
    fetcher.fetch_page(LIVE_URL)
    cached, _ = briefdata._plan(niche, fetcher, page_row, False)
    assert cached.requests == base.requests
