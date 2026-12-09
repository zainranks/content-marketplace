"""The writing guide's rules (team guide, 2026-12-09): keywords in their H2 and the paragraph under it."""
import pytest
from support import make_niche
from test_standards_checks import COMPLIANT, KEYWORD, brief, draft_of, swap

from contentlib import standards_checks, standards_guide
from contentlib.store import write_json

SECONDARY = "أدوات السيو المجانية"
WITH_SECONDARY = swap("<!-- section: hard_cta -->", f"""<!-- section: tools -->
## أفضل {SECONDARY}
{SECONDARY} تساعدك على قياس ترتيب صفحاتك بدون تكلفة.

<!-- section: hard_cta -->""")


def first_paragraph(text: str = COMPLIANT, **changes: object) -> list[str]:
    return standards_guide.main_keyword_in_first_paragraph(draft_of(text), brief(**changes))


def secondaries(text: str = WITH_SECONDARY, **changes: object) -> list[str]:
    return standards_guide.secondary_keywords_in_h2(draft_of(text), brief(**changes))


# ------------------------------------------------------------------ main keyword under the first H2

def test_the_compliant_draft_has_the_main_keyword_under_its_first_h2():
    assert first_paragraph() == []


def test_the_main_keyword_missing_from_the_paragraph_under_the_first_h2_fails():
    text = swap(f"## خطوات {KEYWORD}\n{KEYWORD} تبدأ", f"## خطوات {KEYWORD}\nالعمل يبدأ")
    [problem] = first_paragraph(text)
    assert f"خطوات {KEYWORD}" in problem and KEYWORD in problem


def test_a_first_h2_with_no_paragraph_before_its_h3_fails():
    start = COMPLIANT.index(f"## خطوات {KEYWORD}\n")
    end = COMPLIANT.index("### الخطوة الأولى")
    text = COMPLIANT[:start] + f"## خطوات {KEYWORD}\n" + COMPLIANT[end:]
    assert first_paragraph(text)


# ------------------------------------------------------------------ secondary keywords

def test_a_secondary_keyword_in_its_h2_and_the_paragraph_under_it_passes():
    assert secondaries(secondary_keywords=[SECONDARY]) == []


def test_a_secondary_keyword_with_no_h2_fails_and_names_it():
    [problem] = secondaries(COMPLIANT, secondary_keywords=[SECONDARY])
    assert SECONDARY in problem and "H2" in problem


def test_a_secondary_keyword_in_its_h2_but_not_under_it_fails():
    text = swap(f"{SECONDARY} تساعدك", "هذه الأدوات تساعدك", WITH_SECONDARY)
    [problem] = secondaries(text, secondary_keywords=[SECONDARY])
    assert SECONDARY in problem and f"أفضل {SECONDARY}" in problem


def test_a_secondary_equal_to_the_main_keyword_is_checked_only_as_the_main_keyword():
    assert secondaries(COMPLIANT, secondary_keywords=[f" {KEYWORD} "]) == []


def test_no_secondary_keywords_passes():
    assert secondaries(COMPLIANT) == []
    assert secondaries(COMPLIANT, secondary_keywords=None) == []


# ------------------------------------------------------------------ sources: never a competitor

@pytest.fixture()
def niche(tmp_path):
    return make_niche(tmp_path, writing_standards="seo-acuity")


def with_sources(*lines: str) -> str:
    return COMPLIANT + "\n<!-- section: sources -->\n## المصادر\n" + "\n".join(f"- {line}" for line in lines) + "\n"


def sources(niche, text: str, **changes: object) -> list[str]:
    return standards_guide.competitor_sources(niche, draft_of(text), brief(sources_section=True, **changes))


def test_a_markdown_link_to_a_competitor_in_the_sources_fails_and_names_it(niche):
    [problem] = sources(niche, with_sources("[دليل](https://www.rival-one.com/guide)"))
    assert "rival-one.com" in problem


def test_a_bare_url_on_a_competitor_subdomain_fails(niche):
    assert sources(niche, with_sources("https://blog.rival-two.com/post"))


def test_a_site_that_ranks_in_the_briefs_serp_counts_as_a_competitor(niche):
    serp = [{"position": 1, "url": "https://serp-rival.net/a", "title": "t"}]
    assert sources(niche, with_sources("[x](https://serp-rival.net/b)"), serp_references=serp)


def test_a_government_source_passes(niche):
    assert sources(niche, with_sources("[وزارة الصحة](https://www.moh.gov.sa/ar)")) == []


def test_the_niches_own_domain_is_never_a_competitor(niche):
    serp = [{"position": 1, "url": "https://example.com/a", "title": "t"}]
    assert sources(niche, with_sources("[x](https://example.com/b)"), serp_references=serp) == []


def test_a_look_alike_domain_is_not_a_competitor(niche):
    assert sources(niche, with_sources("[x](https://notrival-one.com/b)")) == []


def test_a_draft_without_sources_passes(niche):
    assert sources(niche, COMPLIANT) == []


def test_a_competitor_source_fails_the_style_check(niche):
    text = with_sources("[دليل](https://rival-one.com/guide)")
    found = standards_checks.standards_style(niche, draft_of(text), brief(sources_section=True))
    assert found["status"] == "fail" and any("rival-one.com" in m for m in found["missing"])


# ------------------------------------------------------------------ fixes from the branch review

def serp_of(*urls: str) -> list[dict]:
    return [{"position": n, "url": url, "title": "t"} for n, url in enumerate(urls, start=1)]


def test_credible_sites_that_rank_in_the_serp_are_not_competitors(niche):
    urls = ("https://ar.wikipedia.org/wiki/x", "https://www.moh.gov.sa/a", "https://www.who.int/a",
            "https://www.cu.edu.eg/a", "https://www.ox.ac.uk/a")
    text = with_sources(*(f"[s]({url})" for url in urls))
    assert sources(niche, text, serp_references=serp_of(*urls)) == []


def test_a_listed_competitor_stays_a_competitor_even_on_a_credible_looking_host(tmp_path):
    found = make_niche(tmp_path, writing_standards="seo-acuity", competitors=["rival.edu.eg"])
    assert sources(found, with_sources("[s](https://rival.edu.eg/a)"))


def test_the_serp_comes_from_data_json_when_the_brief_leaves_it_out(niche):
    write_json(niche.paths.brief_data("seo-guide"), {"serp_references": serp_of("https://serp-rival.net/a")})
    assert sources(niche, with_sources("[x](https://serp-rival.net/b)"), page_id="seo-guide")


def test_an_image_marker_or_list_before_the_first_paragraph_is_skipped():
    text = swap(f"## خطوات {KEYWORD}\n", f"## خطوات {KEYWORD}\n[image: خطوات]\n\n- نقطة أولى\n- نقطة ثانية\n\n")
    assert first_paragraph(text) == []


def test_a_strict_template_page_skips_the_keyword_under_h2_rules():
    text = swap(f"## خطوات {KEYWORD}\n{KEYWORD} تبدأ", f"## خطوات {KEYWORD}\nالعمل يبدأ")
    strict = standards_checks.standards_structure(draft_of(text), brief(secondary_keywords=[SECONDARY]), strict=True)
    assert not any("أول فقرة" in m or "الثانوية" in m for m in strict["missing"])
