"""The eight seo-acuity profile templates: they parse, follow the blueprint's closing sections and
fit the standards' article-type modules."""
import pytest

from contentlib import formats
from contentlib import writing_standards as ws

PROFILE_DIR = formats.PLUGIN_FORMATS / "seo-acuity"
FORMAT_IDS = tuple(ws.FORMAT_ARTICLE_TYPE)
SNIPPET_BY_TYPE = {ws.COMPARISON: "table", ws.COMMERCIAL: "none"}
STEPS_FORMATS = ("how_to", "guide")


def load(format_id: str) -> formats.FormatSpec:
    return formats._parse(PROFILE_DIR / f"{format_id.replace('_', '-')}.md")


def ids(spec: formats.FormatSpec, required_only: bool = False) -> list[str]:
    return [s.id for s in spec.sections if s.required or not required_only]


def test_there_is_one_profile_template_per_format():
    assert {p.stem for p in PROFILE_DIR.glob("*.md")} == {f.replace("_", "-") for f in FORMAT_IDS}


@pytest.mark.parametrize("format_id", FORMAT_IDS)
def test_template_parses_with_its_own_id_and_prose(format_id):
    spec = load(format_id)
    assert spec.id == format_id
    assert spec.body.strip() and "<!-- section: id -->" in spec.body
    assert all(s.placement == "body" for s in spec.sections), "no whole-intro window under the Take Away"
    assert not any(c.type == "intro_words" for s in spec.sections for c in s.checks)


@pytest.mark.parametrize("format_id", FORMAT_IDS)
def test_closing_sections_come_last_in_blueprint_order(format_id):
    spec = load(format_id)
    closing = [i for i in ids(spec) if i in ws.CLOSING_SECTIONS]
    expected = [i for i in ws.CLOSING_SECTIONS if i != ws.SOURCES_SECTION or format_id != "service_page"]
    assert closing == [i for i in expected if i in ids(spec)]
    assert ids(spec)[-len(closing):] == closing
    assert ids(spec, required_only=True)[-3:] == [ws.HARD_CTA_SECTION, ws.CONCLUSION_SECTION, ws.FAQ_SECTION]


@pytest.mark.parametrize("format_id", FORMAT_IDS)
def test_sources_is_optional_and_absent_on_service_page(format_id):
    spec = load(format_id)
    sources = [s for s in spec.sections if s.id == ws.SOURCES_SECTION]
    if format_id == "service_page":
        assert not sources and "cta" not in ids(spec)
    else:
        assert len(sources) == 1 and not sources[0].required


@pytest.mark.parametrize("format_id", FORMAT_IDS)
def test_faq_needs_the_minimum_questions(format_id):
    faq = next(s for s in load(format_id).sections if s.id == ws.FAQ_SECTION)
    assert faq.required
    assert formats.CheckSpec("min_subheadings", {"value": ws.FAQ_MIN_QUESTIONS}) in faq.checks


@pytest.mark.parametrize("format_id", FORMAT_IDS)
def test_min_h2_matches_the_required_sections(format_id):
    spec = load(format_id)
    (min_h2,) = [c.params["value"] for c in spec.document_checks if c.type == "min_h2"]
    assert min_h2 == len(ids(spec, required_only=True))


@pytest.mark.parametrize("format_id", FORMAT_IDS)
def test_snippet_target_follows_the_standards(format_id):
    kind = ws.article_type_for(format_id)
    expected = {"what_is": "paragraph", ws.HOW_TO: "list", **SNIPPET_BY_TYPE}.get(format_id) \
        or {ws.HOW_TO: "list", **SNIPPET_BY_TYPE}.get(kind)
    if expected:
        assert load(format_id).snippet_target == expected


def test_what_is_main_section_opens_with_the_definition_window():
    main = load("what_is").sections[0]
    window = {"min": ws.DEFINITION_MIN_WORDS, "max": ws.DEFINITION_MAX_WORDS}
    assert main.id == "definition"
    assert formats.CheckSpec("first_paragraph_words", window) in main.checks


def test_comparison_has_a_table_section():
    table = next(s for s in load("comparison").sections if s.id == "comparison_table")
    assert formats.CheckSpec("has_table") in table.checks and table.required


def test_listicle_has_no_comparison_table_in_the_informational_module():
    assert not any(c.type == "has_table" for s in load("listicle").sections for c in s.checks)


@pytest.mark.parametrize("format_id", STEPS_FORMATS)
def test_steps_count_numbered_items(format_id):
    steps = next(s for s in load(format_id).sections if s.id == "steps")
    assert any(c.type == "min_numbered_items" and c.params["value"] >= 3 for c in steps.checks)


def test_service_page_process_is_numbered_and_conversion_sections_exist():
    spec = load("service_page")
    process = next(s for s in spec.sections if s.id == "process")
    assert any(c.type == "min_numbered_items" for c in process.checks)
    assert {"offer", "services", "trust_proof", "pricing"} <= set(ids(spec))
