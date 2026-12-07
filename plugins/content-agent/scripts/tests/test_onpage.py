import re
import socket
import urllib.error

import pytest
from support import FakeDfs, make_niche, plan_setup, run_cli, use_fake_dfs, weak_example

from contentlib import onpage, validate
from contentlib.classify import ResultClass
from contentlib.errors import ApprovalRequired
from contentlib.fetcher import Fetcher
from contentlib.textutils import normalize_text


def page(head="", body=""):
    return f"<html><head><title>t</title>{head}</head><body>{body}</body></html>"


def json_ld(payload):
    return f'<script type="application/ld+json">{payload}</script>'


PRODUCT = page(json_ld('{"@context":"https://schema.org","@type":"Product","name":"x"}'),
               "<h1>منتج</h1><p>السعر 250 ريال</p><button>أضف إلى السلة</button>")
ARTICLE = page('<meta property="og:type" content="article">' + json_ld('{"@type":"BlogPosting"}'),
               "<article><h1>مقال</h1><h2>مقدمة</h2><p>نص</p></article>")
STEPS = page('<meta property="og:type" content="article">',
             "<h1>طريقة</h1><h2>الخطوة 1: افتح الإعدادات</h2><h2>الخطوة 2: اختر اللغة</h2><h2>الخطوة 3: احفظ</h2>")
ITEMS = page(json_ld('{"@type":"Article"}'),
             "<h2>1. تطبيق آيات</h2><h2>2. تطبيق مصحف المدينة</h2><h2>3. تطبيق تدبر</h2><h2>٤- تطبيق وقار</h2>")
SERVICE = page(json_ld('{"@graph":[{"@type":["LocalBusiness","Organization"]},{"@type":"BreadcrumbList"}]}'),
               '<h1>شركة تنظيف</h1><p>احجز الآن أو تواصل معنا</p>'
               '<form><input type="text" name="name"><input type="tel" name="phone"><textarea></textarea></form>')
PLAIN = page("", "<h1>صفحة</h1><p>نص قصير</p><form><input type='search' name='q'></form>")
WEAK = ResultClass("blog_post", "guide", "weak",
                   ("no type signal: assumed an article", "format: no marker in the title, default guide"))


def test_schema_types_come_from_json_ld_including_graphs_and_type_lists():
    assert onpage.parse_html(SERVICE)["schema_types"] == ["breadcrumblist", "localbusiness", "organization"]
    assert onpage.parse_html(PRODUCT)["schema_types"] == ["product"]


def test_broken_json_ld_is_skipped():
    signals = onpage.parse_html(page(json_ld("{not json") + json_ld('{"@type":"HowTo"}')))
    assert signals["schema_types"] == ["howto"]


def test_og_type_forms_prices_and_calls_to_action_are_collected():
    service = onpage.parse_html(SERVICE)
    assert service["has_form"] is True and service["cta_hits"] >= 2 and service["source"] == "html"
    product = onpage.parse_html(PRODUCT)
    assert product["has_price"] is True and product["has_cart"] is True and product["has_form"] is False
    plain = onpage.parse_html(PLAIN)
    assert (plain["has_form"], plain["has_price"], plain["og_type"], plain["schema_types"]) == (False, False, "", [])
    assert onpage.parse_html(ARTICLE)["og_type"] == "article"


def test_numbered_headings_tell_steps_from_list_items():
    steps, items = onpage.parse_html(STEPS), onpage.parse_html(ITEMS)
    assert (steps["step_headings"], items["numbered_headings"], items["step_headings"]) == (3, 4, 0)
    assert onpage.evidence(steps).content_format == "how_to"
    assert onpage.evidence(items).content_format == "listicle"


@pytest.mark.parametrize("html, expected", [
    (PRODUCT, "product_page"),
    (SERVICE, "service_page"),
    (ARTICLE, "blog_post"),
    (page(json_ld('{"@type":"HowTo"}')), "blog_post"),
    (page(json_ld('{"@type":"DiscussionForumPosting"}')), "forum"),
    (page(json_ld('{"@type":"SoftwareApplication"}')), "tool"),
    (page(json_ld('{"@type":"CollectionPage"}')), "category_page"),
    (PLAIN, None),
])
def test_page_signals_point_to_a_page_type(html, expected):
    assert onpage.evidence(onpage.parse_html(html)).content_type == expected


def test_upgrade_makes_a_weak_guess_strong_and_says_why():
    upgraded = onpage.upgrade(WEAK, onpage.parse_html(PRODUCT))
    assert (upgraded.content_type, upgraded.content_format, upgraded.evidence) == ("product_page", None, "strong")
    assert any(signal.startswith("onpage:") for signal in upgraded.signals)
    steps =onpage.upgrade(WEAK, onpage.parse_html(STEPS))
    assert (steps.content_type, steps.content_format, steps.evidence) == ("blog_post", "how_to", "strong")


def test_upgrade_leaves_strong_labels_and_unreadable_pages_alone():
    strong = ResultClass("blog_post", "how_to", "strong", ("blog/article URL",))
    assert onpage.upgrade(strong, onpage.parse_html(PRODUCT)) is strong
    assert onpage.upgrade(WEAK, None) is WEAK
    assert onpage.upgrade(WEAK, onpage.parse_html(PLAIN)) is WEAK


def test_a_format_named_in_the_title_wins_over_the_page_structure():
    titled = ResultClass("blog_post", "what_is", "weak", ("no type signal: assumed an article",))
    assert onpage.upgrade(titled, onpage.parse_html(ITEMS)).content_format == "what_is"


def test_arabic_in_page_patterns_is_written_the_way_text_is_normalized():
    arabic_run = re.compile(r"[ء-ي]+")
    patterns = (onpage.STEP_HEADING, onpage.CTA_PHRASES, onpage.CART_PHRASES)
    wrong = sorted({run for p in patterns for run in arabic_run.findall(p.pattern) if normalize_text(run) != run})
    assert wrong == []


class FakeResponse:
    def __init__(self, body: bytes, content_type="text/html; charset=utf-8"):
        self._body, self.headers = body, {"Content-Type": content_type}

    def read(self, size=-1):
        return self._body[:size] if size and size > 0 else self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_load_page_reads_html_and_refuses_everything_else():
    seen = []

    def opener(request, timeout):
        seen.append((request.full_url, request.get_header("User-agent"), timeout))
        return FakeResponse("<h1>مرحبا</h1>".encode())

    assert "مرحبا" in onpage.load_page("https://a.com/x", opener=opener)
    assert seen[0][0] == "https://a.com/x" and "content-agent" in seen[0][1] and seen[0][2] > 0
    assert onpage.load_page("ftp://a.com/x", opener=opener) is None
    assert onpage.load_page("file:///etc/hosts", opener=opener) is None
    assert len(seen) == 1
    pdf = FakeResponse(b"%PDF", "application/pdf")
    assert onpage.load_page("https://a.com/x", opener=lambda r, timeout: pdf) is None


def test_load_page_returns_none_when_the_site_does_not_answer():
    def failing(request, timeout):
        raise urllib.error.URLError("blocked")

    assert onpage.load_page("https://a.com/x", opener=failing) is None


def test_load_page_never_connects_to_a_host_inside_the_network(monkeypatch):
    attempts = []
    internal = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 80))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: internal)
    monkeypatch.setattr(socket, "create_connection", lambda address, *args, **kwargs: attempts.append(address))
    assert onpage.load_page("http://intranet.example/admin") is None
    assert attempts == []


def test_load_page_stops_at_the_size_limit():
    big = b"<p>" + b"a" * (onpage.MAX_PAGE_BYTES + 5000)
    html = onpage.load_page("https://a.com/x", opener=lambda r, timeout: FakeResponse(big))
    assert len(html) <= onpage.MAX_PAGE_BYTES


def test_collect_reads_each_page_once_and_falls_back_to_content_parsing(tmp_path):
    topics = [{"h_title": f"{n}. عنصر", "level": "h2"} for n in (1, 2, 3)]
    parsed = {"page_content": {"main_topic": topics}}
    fake = FakeDfs(pages={"https://b.com/y": parsed})
    fetcher = Fetcher(make_niche(tmp_path), client_factory=lambda: fake)
    loads = []

    def loader(url):
        loads.append(url)
        return PRODUCT if "a.com" in url else None

    urls = ["https://a.com/x", "https://b.com/y", "https://c.com/z"]
    found = onpage.collect(fetcher, urls, loader)
    assert found["https://a.com/x"]["source"] == "html" and found["https://a.com/x"]["schema_types"] == ["product"]
    assert found["https://b.com/y"]["source"] == "dataforseo" and found["https://b.com/y"]["numbered_headings"] == 3
    assert found["https://c.com/z"]["source"] == "none"
    assert onpage.missing(fetcher, urls) == []

    onpage.collect(fetcher, urls, loader)
    assert len(loads) == 3 and fake.count("page") == 2
    assert onpage.cached(fetcher, "https://a.com/x")["schema_types"] == ["product"]
    assert onpage.cached(fetcher, "https://new.com/") is None


def by_keyword(state):
    return {record["keyword"]: record for record in state["records"]}


def test_page_evidence_settles_an_uncertain_keyword_from_its_top_five(tmp_path):
    niche, fake, fetcher = plan_setup(tmp_path, *weak_example())
    validate.run(niche, fetcher)
    loads = []

    def loader(url):
        loads.append(url)
        return STEPS

    record = by_keyword(validate.run_onpage(niche, fetcher, loader=loader))["كلمة"]
    found = record["classification"]
    assert (found["status"], found["source"], found["content_type"], found["content_format"]) == (
        "clear", "onpage", "blog_post", "how_to")
    assert sorted(loads) == [f"https://plain{n}.net/some-page" for n in range(5)]
    assert [row["evidence"] for row in record["results"]] == ["strong"] * 5 + ["weak"] * 5
    assert record["suggested_decision"] == "keep"
    assert validate.review_queue(validate.load_state(niche)) == []

    again = by_keyword(validate.run(niche, fetcher))["كلمة"]["classification"]
    assert (again["status"], again["source"], again["content_format"]) == ("clear", "onpage", "how_to")
    assert len(loads) == 5


def test_reading_pages_waits_for_cost_approval_and_skips_clear_keywords(tmp_path):
    niche, fake, fetcher = plan_setup(tmp_path, *weak_example(), thresholds={"approval_request_threshold": 4})
    validate.run(niche, fetcher)
    loads = []
    with pytest.raises(ApprovalRequired, match="5 requests"):
        validate.run_onpage(niche, fetcher, loader=loads.append)
    assert loads == []

    clear_niche, _, clear_fetcher = plan_setup(tmp_path / "clear")
    validate.run(clear_niche, clear_fetcher)
    validate.run_onpage(clear_niche, clear_fetcher, loader=loads.append)
    assert loads == []


def test_the_onpage_command_reports_what_changed(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path, *weak_example())
    use_fake_dfs(monkeypatch, fake)
    monkeypatch.setattr(onpage, "load_page", lambda url: STEPS)
    run_cli(capsys, niche, "validate", "run")
    code, out, _ = run_cli(capsys, niche, "validate", "onpage")
    assert code == 0 and "5 page(s)" in out and "1 keyword(s) settled" in out
    code, out, _ = run_cli(capsys, niche, "validate", "onpage")
    assert code == 0 and "nothing to read" in out.lower()


def test_the_niche_threshold_sets_how_many_top_pages_validation_reads(tmp_path):
    niche, fake, fetcher = plan_setup(tmp_path, *weak_example(), thresholds={"onpage_top_pages": 3})
    validate.run(niche, fetcher)
    loads = []
    validate.run_onpage(niche, fetcher, loader=lambda url: loads.append(url) or STEPS)
    assert sorted(loads) == [f"https://plain{n}.net/some-page" for n in range(3)]
