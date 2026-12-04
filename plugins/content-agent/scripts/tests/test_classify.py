import pytest

from contentlib import classify
from contentlib.niche import CustomType
from contentlib.serp_parse import OrganicResult

TEXT_PAGE = CustomType(id="text_page", label="صفحة نص", intent="informational",
                       title_patterns=("مكتوبة",), url_patterns=("/surah/",), domains=("quran.com",))


def result(url, title="عنوان عادي", position=1, **extra):
    return OrganicResult(position=position, url=url, domain=url.split("/")[2], title=title, **extra)


def label(url, title="عنوان عادي", custom=(), **extra):
    found = classify.classify_result(result(url, title, **extra), custom)
    return found.content_type, found.content_format


@pytest.mark.parametrize("url, expected", [
    ("https://www.youtube.com/watch?v=abc", ("video", None)),
    ("https://www.reddit.com/r/islam/comments/1", ("forum", None)),
    ("https://www.facebook.com/page/posts/1", ("social", None)),
    ("https://www.yelp.com/biz/some-agency", ("directory", None)),
])
def test_known_platforms_are_recognised_by_domain(url, expected):
    assert label(url) == expected


@pytest.mark.parametrize("title, expected_format", [
    ("أفضل 10 تطبيقات لحفظ القرآن", "listicle"),
    ("Top 7 Quran apps", "listicle"),
    ("كيف تحفظ سورة الملك في أسبوع", "how_to"),
    ("طريقة حفظ القرآن بسهولة", "how_to"),
    ("How to memorize Quran", "how_to"),
    ("ما هو التجويد؟", "what_is"),
    ("معنى كلمة تبارك", "what_is"),
    ("What is Tajweed", "what_is"),
    ("دليلك الشامل لحفظ القرآن", "guide"),
    ("الفرق بين المكي والمدني", "comparison"),
    ("Hafs vs Warsh", "comparison"),
    ("مراجعة تطبيق آية", "review"),
    ("تجربتي مع حفظ القرآن", "review"),
    ("فضل سورة الملك", "guide"),
])
def test_article_format_comes_from_the_title(title, expected_format):
    assert label("https://example.com/blog/post-1", title) == ("blog_post", expected_format)


def test_or_word_counts_as_comparison_only_next_to_a_choice_word():
    assert label("https://example.com/blog/a", "أيهما أفضل القراءة أم الاستماع")[1] == "comparison"
    assert label("https://example.com/blog/b", "فضل سورة أم الكتاب")[1] == "guide"


@pytest.mark.parametrize("url, title, expected", [
    ("https://agency.com/services/web-design", "تصميم مواقع", ("service_page", None)),
    ("https://agency.com/خدمات/تصميم-مواقع", "تصميم مواقع", ("service_page", None)),
    ("https://agency.com/", "شركة تصميم مواقع في الرياض", ("service_page", None)),
    ("https://store.com/product/quran-speaker", "سماعة قرآن", ("product_page", None)),
    ("https://store.com/category/speakers", "سماعات", ("category_page", None)),
    ("https://www.amazon.sa/s?k=quran+speaker", "سماعة قرآن", ("category_page", None)),
    ("https://tools.com/calculators/zakat", "حاسبة الزكاة", ("tool", None)),
    ("https://blog.com/tag/quran", "وسم القرآن", ("hub", None)),
    ("https://brand.com/", "Brand", ("homepage", None)),
    ("https://islamweb.net/ar/fatwa/12345/", "حكم قراءة سورة الملك", ("blog_post", "guide")),
])
def test_page_type_comes_from_url_and_title_signals(url, title, expected):
    assert label(url, title) == expected


def test_price_and_rating_in_the_snippet_point_to_commerce():
    product = label("https://store.com/quran-speaker-x1", "سماعة قرآن", has_price=True, has_rating=True)
    assert product[0] == "product_page"
    assert label("https://store.com/speakers", "سماعات", has_price=True, is_price_range=True)[0] == "category_page"


def test_strong_and_weak_evidence_are_told_apart():
    strong = classify.classify_result(result("https://mawdoo3.com/فضل_سورة_الملك", "فضل سورة الملك"))
    weak = classify.classify_result(result("https://unknown-site.net/fadl-surat-almulk", "فضل سورة الملك"))
    assert (strong.content_type, strong.evidence) == ("blog_post", "strong")
    assert (weak.content_type, weak.content_format, weak.evidence) == ("blog_post", "guide", "weak")
    assert any("no type signal" in s for s in weak.signals)
    assert any("default" in s for s in weak.signals)


def test_reference_sites_are_definition_articles():
    assert label("https://ar.wikipedia.org/wiki/سورة_الملك", "سورة الملك - ويكيبيديا") == ("blog_post", "what_is")


def test_a_url_without_a_path_or_signal_is_not_guessed():
    found = classify.classify_result(result("https://x.com.eg/file.pdf", "ملف"))
    assert found.content_type == "unknown" and found.evidence == "none"


@pytest.mark.parametrize("url, is_home", [
    ("https://brand.com/", True), ("https://brand.com/ar", True), ("https://brand.com/ar/", True),
    ("https://brand.com/en-us/", True), ("https://brand.com/ar/eg/", True), ("https://brand.com/index.html", True),
    ("https://brand.com/page", False), ("https://brand.com/blog", False), ("https://brand.com/shop/", False),
    ("https://brand.com/abcd/", False),
])
def test_only_the_root_and_language_roots_count_as_a_homepage(url, is_home):
    found = classify.classify_result(result(url, "Brand"))
    assert ("root URL" in found.signals) is is_home


def test_niche_custom_types_win_over_generic_rules():
    assert label("https://example.com/blog/x", "سورة الملك مكتوبة كاملة بالتشكيل", (TEXT_PAGE,)) == ("text_page", None)
    assert label("https://example.com/surah/67", "سورة الملك", (TEXT_PAGE,)) == ("text_page", None)
    assert label("https://quran.com/67", "Surah Al-Mulk", (TEXT_PAGE,)) == ("text_page", None)
    assert label("https://example.com/blog/x", "فضل سورة الملك", (TEXT_PAGE,)) == ("blog_post", "guide")


def test_every_label_carries_its_reasons():
    found = classify.classify_result(result("https://example.com/blog/x", "كيف تحفظ القرآن", published="2026-01-01"))
    assert "blog/article URL" in " | ".join(found.signals)
    assert any("how_to" in s for s in found.signals)


def test_detect_angle_needs_three_titles_and_speaks_the_keyword_language():
    arabic = ["حفظ القرآن للمبتدئين", "دليل المبتدئين لحفظ القرآن", "حفظ القرآن خطوة بخطوة للمبتدئين", "حفظ القرآن"]
    assert classify.detect_angle(arabic, "حفظ القرآن") == "للمبتدئين"
    assert classify.detect_angle(arabic[:2] + ["حفظ القرآن"], "حفظ القرآن") is None
    english = ["Best cheap laptops", "Cheap laptops 2026", "Affordable laptops under $500", "Budget laptops"]
    assert classify.detect_angle(english, "laptops") == "budget"
    years = ["أفضل لابتوب 2026", "لابتوب 2026 للطلاب", "اسعار اللابتوب 2026"]
    assert classify.detect_angle(years, "لابتوب", current_year=2026) == "2026"


def test_arabic_in_signal_patterns_is_written_the_way_text_is_normalized():
    import re

    from contentlib import signals
    from contentlib.textutils import normalize_text

    arabic_run = re.compile(r"[ء-ي]+")
    patterns = [value for value in vars(signals).values() if isinstance(value, re.Pattern)]
    patterns += [pattern for _, pattern in signals.FORMAT_PATTERNS]
    patterns += [angle[3] for angle in signals.ANGLES]
    wrong = sorted({run for p in patterns for run in arabic_run.findall(p.pattern) if normalize_text(run) != run})
    assert wrong == []


def test_a_result_without_an_address_is_not_read_as_a_homepage():
    found = classify.classify_result(OrganicResult(position=1, url="", domain="annajah.net", title="عنوان عادي"))
    assert found.content_type != "homepage"
    assert "root URL" not in found.signals
