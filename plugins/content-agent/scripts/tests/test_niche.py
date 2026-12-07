import textwrap

import pytest

from contentlib import niche as niche_mod
from contentlib.config import Thresholds
from contentlib.errors import UserFixableError
from contentlib.mastersheet import DEFAULT_EXISTING_MARKER, DEFAULT_SKIP_TABS

VALID = textwrap.dedent("""\
    ---
    name: quran
    domain: example.com
    language_code: ar
    location_code: 2818
    supported_types: [blog_post, hub, text_page]
    custom_types:
      - id: text_page
        label: صفحة نص
        title_patterns: ["مكتوبة"]
        domains: ["quran.com"]
    competitors: [mawdoo3.com, "https://www.islamweb.net/ar/"]
    thresholds:
      min_search_volume: 50
      semantic_coverage: 0.85
    ---
    # Niche: القرآن

    ## الجمهور
    مسلمون يبحثون عن فضائل السور.

    ## ممنوعات
    - نسب تفسير بدون مصدر
    """)


def write_niche(tmp_path, text=VALID):
    (tmp_path / "niche.md").write_text(text, encoding="utf-8")
    return tmp_path


def test_load_niche_reads_front_matter_fields(tmp_path):
    n = niche_mod.load_niche(write_niche(tmp_path))
    assert (n.name, n.domain, n.language_code, n.location_code) == ("quran", "example.com", "ar", 2818)
    assert n.device == "mobile"
    assert n.default_content_type == "blog_post"


def test_load_niche_applies_threshold_overrides_over_defaults(tmp_path):
    n = niche_mod.load_niche(write_niche(tmp_path))
    assert n.thresholds.min_search_volume == 50
    assert n.thresholds.semantic_coverage == 0.85
    assert n.thresholds.min_shared_urls == Thresholds().min_shared_urls


def test_load_niche_parses_custom_types_and_normalizes_competitor_domains(tmp_path):
    n = niche_mod.load_niche(write_niche(tmp_path))
    assert n.custom_types[0].id == "text_page"
    assert n.custom_types[0].title_patterns == ("مكتوبة",)
    assert n.competitors == ("mawdoo3.com", "islamweb.net")


def test_load_niche_exposes_body_sections_by_heading(tmp_path):
    n = niche_mod.load_niche(write_niche(tmp_path))
    assert "فضائل السور" in n.sections["الجمهور"]
    assert "نسب تفسير" in n.sections["ممنوعات"]


def test_load_niche_rejects_missing_required_field(tmp_path):
    with pytest.raises(UserFixableError, match="location_code"):
        niche_mod.load_niche(write_niche(tmp_path, VALID.replace("location_code: 2818\n", "")))


def test_load_niche_rejects_unknown_supported_type(tmp_path):
    with pytest.raises(UserFixableError, match="audio_page"):
        niche_mod.load_niche(write_niche(tmp_path, VALID.replace("text_page]", "text_page, audio_page]")))


def test_load_niche_rejects_unknown_threshold_key(tmp_path):
    with pytest.raises(UserFixableError, match="semantic_covrage"):
        niche_mod.load_niche(write_niche(tmp_path, VALID.replace("semantic_coverage", "semantic_covrage")))


def test_load_niche_rejects_file_without_front_matter(tmp_path):
    with pytest.raises(UserFixableError, match="front matter"):
        niche_mod.load_niche(write_niche(tmp_path, "# Niche: x\n"))


def test_find_niche_root_walks_up_from_subfolder(tmp_path):
    write_niche(tmp_path)
    sub = tmp_path / "drafts" / "x"
    sub.mkdir(parents=True)
    assert niche_mod.find_niche_root(sub) == tmp_path


def test_find_niche_root_fails_clearly_outside_a_niche(tmp_path):
    with pytest.raises(UserFixableError, match="niche.md"):
        niche_mod.find_niche_root(tmp_path)


def test_niche_paths_point_inside_the_niche_folder(tmp_path):
    n = niche_mod.load_niche(write_niche(tmp_path))
    assert n.paths.topical_map == tmp_path / "topical-map.json"
    assert n.paths.serp_cache == tmp_path / "serp-cache"
    assert n.paths.brief_json("fadl-surah-al-mulk") == tmp_path / "briefs" / "fadl-surah-al-mulk.brief.json"


def test_page_files_follow_the_documented_names(tmp_path):
    paths = niche_mod.load_niche(write_niche(tmp_path)).paths
    assert paths.brief_md("my-page") == tmp_path / "briefs" / "my-page.md"
    assert paths.brief_data("my-page") == tmp_path / "briefs" / "my-page.data.json"
    assert paths.draft("my-page") == tmp_path / "drafts" / "my-page.md"
    assert paths.review_json("my-page") == tmp_path / "reviews" / "my-page.review.json"
    assert paths.review_md("my-page") == tmp_path / "reviews" / "my-page.review.md"
    assert paths.judgments("my-page") == tmp_path / "reviews" / "my-page.judgments.json"
    assert paths.factcheck("my-page") == tmp_path / "reviews" / "my-page.factcheck.json"
    assert paths.export("my-page") == tmp_path / "exports" / "my-page.md"
    assert paths.evals == tmp_path / "evals"


@pytest.mark.parametrize("page_id", ["../outside", "a/b", "", ".", "..", "Upper", "with space", "a" * 81, "ملك", "a_b"])
def test_page_files_refuse_anything_that_is_not_a_page_id(tmp_path, page_id):
    paths = niche_mod.load_niche(write_niche(tmp_path)).paths
    locators = (paths.brief_json, paths.brief_md, paths.brief_data, paths.draft, paths.review_json,
                paths.review_md, paths.judgments, paths.factcheck, paths.export)
    for locate in locators:
        with pytest.raises(UserFixableError, match="page id"):
            locate(page_id)


def test_thresholds_reject_out_of_range_share():
    with pytest.raises(UserFixableError, match="type_dominance_share"):
        Thresholds.from_mapping({"type_dominance_share": 1.5})


def test_the_request_limit_can_be_lowered_but_not_raised_past_the_plans_50():
    assert Thresholds.from_mapping({"approval_request_threshold": 20}).approval_request_threshold == 20
    with pytest.raises(UserFixableError, match="approval_request_threshold"):
        Thresholds.from_mapping({"approval_request_threshold": 100000})


def test_known_types_include_the_niche_custom_types(tmp_path):
    niche = niche_mod.load_niche(write_niche(tmp_path))
    assert "text_page" in niche.known_types
    assert "blog_post" in niche.known_types
    assert "podcast" not in niche.known_types


def test_aio_thresholds_parse_as_decimals():
    t = Thresholds.from_mapping({"lead_density_min": 0.5, "fact_density_min": 1.5})
    assert (t.lead_density_min, t.fact_density_min) == (0.5, 1.5)


@pytest.mark.parametrize("overrides", [{"fact_density_min": -1}, {"lead_density_min": 1.5}])
def test_aio_thresholds_reject_impossible_values(overrides):
    with pytest.raises(UserFixableError, match="Threshold"):
        Thresholds.from_mapping(overrides)


def test_import_settings_default_when_absent(tmp_path):
    n = niche_mod.load_niche(write_niche(tmp_path))
    assert n.page_roles == {} and n.tab_roles == {} and n.page_templates == {} and n.cta_codes == {}
    assert n.skip_urls == ("/",)
    assert n.skip_tabs == DEFAULT_SKIP_TABS
    assert n.existing_marker == DEFAULT_EXISTING_MARKER


def test_import_settings_are_read(tmp_path):
    extra = textwrap.dedent("""\
        page_roles: {money: ["/courses/"], informational: ["/blog/"]}
        tab_roles: {Courses: money}
        existing_marker: [live]
        skip_tabs: [Junk]
        skip_urls: ["/", "/about/"]
        page_templates: {"/courses/": course-page}
        cta_codes: {default: "[cta]"}
        """)
    n = niche_mod.load_niche(write_niche(tmp_path, VALID.replace("competitors:", extra + "competitors:", 1)))
    assert n.page_roles == {"money": ("/courses/",), "informational": ("/blog/",)}
    assert n.tab_roles == {"Courses": "money"}
    assert n.existing_marker == ("live",) and n.skip_tabs == ("Junk",)
    assert n.skip_urls == ("/", "/about/")
    assert n.page_templates == {"/courses/": "course-page"} and n.cta_codes == {"default": "[cta]"}


@pytest.mark.parametrize("line, message", [
    ("page_roles: [a]", "page_roles"),
    ("page_roles: {service: [/x/]}", "money"),
    ("page_roles: {money: /x/}", "page_roles"),
    ("tab_roles: {Courses: service}", "money"),
    ("tab_roles: [Courses]", "tab_roles"),
    ("existing_marker: live", "existing_marker"),
    ("skip_tabs: [1]", "skip_tabs"),
    ("skip_urls: /", "skip_urls"),
    ("page_templates: [a]", "page_templates"),
    ("cta_codes: {default: 5}", "cta_codes"),
])
def test_import_settings_fail_fast_on_wrong_types(tmp_path, line, message):
    text = VALID.replace("competitors:", line + "\ncompetitors:", 1)
    with pytest.raises(UserFixableError, match=message):
        niche_mod.load_niche(write_niche(tmp_path, text))


def test_import_paths(tmp_path):
    n = niche_mod.load_niche(write_niche(tmp_path))
    assert n.paths.imports == tmp_path / "imports"
    assert n.paths.import_json == tmp_path / "imports" / "mastersheet.json"
