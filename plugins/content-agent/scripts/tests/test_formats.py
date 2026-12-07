import pytest
import support

from contentlib import formats, gates, mdparse, sectioncheck
from contentlib.errors import UserFixableError
from contentlib.niche import load_niche

NICHE_MD = "---\nname: n\ndomain: example.com\nlanguage_code: ar\nlocation_code: 2818\n---\n# N\n"

TEMPLATE = """---
id: {id}
label: قالب تجريبي
snippet_target: list
sections:
  - id: quick
    label: إجابة سريعة
    required: true
    placement: intro
    checks:
      - {{type: max_words, value: 80}}
  - id: steps
    label: خطوات
    placement: body
    checks:
      - {{type: min_numbered_items, value: 3}}
  - id: extra
    label: إضافي
    required: false
document_checks:
  - {{type: min_h2, value: 3}}
---
Writer prose.
"""

ALL_FORMAT_IDS = ("guide", "how_to", "listicle", "what_is", "comparison", "review", "service_page", "hub")


def make_niche(tmp_path):
    (tmp_path / "niche.md").write_text(NICHE_MD, encoding="utf-8")
    return load_niche(tmp_path)


def put_format(niche, filename, text):
    niche.paths.formats.mkdir(parents=True, exist_ok=True)
    (niche.paths.formats / filename).write_text(text, encoding="utf-8")


def test_format_id_uses_format_for_blog_posts_and_type_otherwise():
    assert formats.format_id_for({"content_type": "blog_post", "content_format": "how_to"}) == "how_to"
    assert formats.format_id_for({"content_type": "service_page", "content_format": "guide"}) == "service_page"
    assert formats.format_id_for({"content_type": "text_page", "content_format": None}) == "text_page"
    assert formats.format_id_for({"content_type": "blog_post", "content_format": None}) == "guide"


def test_load_format_reads_the_niche_template_fully(tmp_path):
    niche = make_niche(tmp_path)
    put_format(niche, "how_to.md", TEMPLATE.format(id="how_to"))
    spec = formats.load_format(niche, "how_to")
    assert (spec.id, spec.label, spec.snippet_target) == ("how_to", "قالب تجريبي", "list")
    assert [s.id for s in spec.sections] == ["quick", "steps", "extra"]
    quick, steps, extra = spec.sections
    assert quick.required and quick.placement == "intro"
    assert quick.checks[0] == formats.CheckSpec("max_words", {"value": 80})
    assert steps.required and steps.placement == "body"  # defaults: required true
    assert not extra.required and extra.placement == "body" and extra.checks == ()
    assert spec.document_checks == (formats.CheckSpec("min_h2", {"value": 3}),)
    assert spec.body.strip() == "Writer prose."
    assert spec.path == niche.paths.formats / "how_to.md"


def test_niche_hyphen_name_is_found_and_beats_the_plugin(tmp_path):
    niche = make_niche(tmp_path)
    put_format(niche, "how-to.md", TEMPLATE.format(id="how_to").replace("قالب تجريبي", "من النيتش"))
    assert formats.load_format(niche, "how_to").label == "من النيتش"


def test_underscore_file_wins_over_hyphen_file(tmp_path):
    niche = make_niche(tmp_path)
    put_format(niche, "how_to.md", TEMPLATE.format(id="how_to").replace("قالب تجريبي", "underscore"))
    put_format(niche, "how-to.md", TEMPLATE.format(id="how_to").replace("قالب تجريبي", "hyphen"))
    assert formats.load_format(niche, "how_to").label == "underscore"


def test_custom_niche_format_loads(tmp_path):
    niche = make_niche(tmp_path)
    put_format(niche, "text_page.md", TEMPLATE.format(id="text_page"))
    assert formats.load_format(niche, "text_page").id == "text_page"


@pytest.mark.parametrize("format_id", ALL_FORMAT_IDS)
def test_every_plugin_format_loads_and_is_well_formed(tmp_path, format_id):
    spec = formats.load_format(make_niche(tmp_path), format_id)
    assert spec.id == format_id
    assert spec.sections and all(s.label for s in spec.sections)
    assert any(s.required for s in spec.sections)
    assert 15 <= len(spec.body.strip().splitlines()) <= 40
    assert spec.snippet_target in formats.SNIPPET_TARGETS


def test_plugin_formats_follow_the_plan_order(tmp_path):
    niche = make_niche(tmp_path)
    ids = {fid: [s.id for s in formats.load_format(niche, fid).sections if s.required] for fid in ALL_FORMAT_IDS}
    assert len(ids["guide"]) == 4 and ids["guide"][0] == "intro_answer"
    assert len(ids["how_to"]) == 5 and ids["how_to"][0] == "quick_answer"
    assert len(ids["listicle"]) == 4
    assert len(ids["what_is"]) == 5
    assert len(ids["comparison"]) == 4
    assert len(ids["review"]) == 4
    assert len(ids["service_page"]) == 7
    assert len(ids["hub"]) >= 3


def test_what_is_intro_has_40_to_60_words_check(tmp_path):
    spec = formats.load_format(make_niche(tmp_path), "what_is")
    intro = spec.sections[0]
    assert intro.placement == "intro"
    assert formats.CheckSpec("intro_words", {"min": 40, "max": 60}) in intro.checks


def test_missing_template_error_names_both_paths_and_the_fix(tmp_path):
    niche = make_niche(tmp_path)
    with pytest.raises(UserFixableError) as info:
        formats.load_format(niche, "text_page")
    message = str(info.value)
    assert str(niche.paths.formats / "text_page.md") in message
    assert "references" in message and "text-page.md" in message
    assert "guide.md" in message


@pytest.mark.parametrize(
    ("fragment", "expected"),
    [
        ("{type: shiny, value: 1}", "unknown check type 'shiny'"),
        ("{type: max_words}", "needs a numeric 'value'"),
        ("{type: max_words, value: many}", "needs a numeric 'value'"),
        ("{type: intro_words}", "needs 'min' and/or 'max'"),
    ],
)
def test_bad_check_is_rejected_with_file_name(tmp_path, fragment, expected):
    niche = make_niche(tmp_path)
    text = TEMPLATE.format(id="x").replace("{type: max_words, value: 80}", fragment)
    put_format(niche, "x.md", text)
    with pytest.raises(UserFixableError) as info:
        formats.load_format(niche, "x")
    assert "x.md" in str(info.value) and expected in str(info.value)


def test_unknown_placement_duplicate_ids_and_missing_keys_are_rejected(tmp_path):
    niche = make_niche(tmp_path)
    base = TEMPLATE.format(id="x")
    cases = {
        "placement: middle": base.replace("placement: intro", "placement: middle"),
        "duplicate section id": base.replace("id: extra", "id: steps"),
        "needs an 'id'": base.replace("id: x\n", ""),
        "needs a non-empty 'sections'": "---\nid: x\nsections: []\n---\nbody\n",
        "snippet_target": base.replace("snippet_target: list", "snippet_target: video"),
        "section 'id'": base.replace("  - id: extra\n", "  - label: no id\n"),
    }
    for expected, text in cases.items():
        put_format(niche, "x.md", text)
        with pytest.raises(UserFixableError, match=expected):
            formats.load_format(niche, "x")


def test_template_without_front_matter_is_rejected(tmp_path):
    niche = make_niche(tmp_path)
    put_format(niche, "x.md", "just text")
    with pytest.raises(UserFixableError, match="front matter"):
        formats.load_format(niche, "x")


# ------------------------------------------------------------------ seo-acuity lookup and first_paragraph_words

PROFILE_DIR = formats.PLUGIN_FORMATS / "seo-acuity"


def make_profile_niche(tmp_path, profile="seo-acuity"):
    return support.make_niche(tmp_path, writing_standards=profile)


def test_seo_acuity_niche_reads_the_profile_template_before_the_plugin_default(tmp_path):
    niche = make_profile_niche(tmp_path)
    assert formats.template_path(niche, "how_to") == PROFILE_DIR / "how-to.md"
    assert formats.template_label(niche, "how_to") == (
        "plugin: skills/write-content/references/formats/seo-acuity/how-to.md")


def test_niche_own_template_beats_the_profile_template(tmp_path):
    niche = make_profile_niche(tmp_path)
    put_format(niche, "how_to.md", TEMPLATE.format(id="how_to"))
    assert formats.template_path(niche, "how_to") == niche.paths.formats / "how_to.md"
    assert formats.template_label(niche, "how_to") == "formats/how_to.md"


def test_default_profile_never_reads_the_profile_folder(tmp_path):
    niche = make_profile_niche(tmp_path, "default")
    assert formats.template_path(niche, "how_to") == formats.PLUGIN_FORMATS / "how-to.md"


def test_seo_acuity_missing_template_error_still_names_the_fix(tmp_path):
    niche = make_profile_niche(tmp_path)
    with pytest.raises(UserFixableError) as info:
        formats.template_path(niche, "text_page")
    message = str(info.value)
    assert str(niche.paths.formats / "text_page.md") in message
    assert "text-page.md" in message and "guide.md" in message


def test_first_paragraph_words_is_a_range_check(tmp_path):
    niche = make_niche(tmp_path)
    text = TEMPLATE.format(id="x").replace(
        "{type: max_words, value: 80}", "{type: first_paragraph_words, min: 40, max: 55}")
    put_format(niche, "x.md", text)
    check = formats.load_format(niche, "x").sections[0].checks[0]
    assert check == formats.CheckSpec("first_paragraph_words", {"min": 40, "max": 55})
    put_format(niche, "x.md", text.replace("min: 40, max: 55", "x: 1"))
    with pytest.raises(UserFixableError, match="needs 'min' and/or 'max'"):
        formats.load_format(niche, "x")


def _first_paragraph_problem(body: str, low: int | None = 40, high: int | None = 55) -> str | None:
    params = {k: v for k, v in (("min", low), ("max", high)) if v is not None}
    check = formats.CheckSpec("first_paragraph_words", params)
    return sectioncheck.evaluate(check, body, mdparse.parse_draft("---\ntitle: t\n---\n# t\n\n" + body))


def test_first_paragraph_words_measures_only_the_first_paragraph():
    definition = " ".join(["كلمة"] * 45)
    later = " ".join(["أخرى"] * 200)
    assert _first_paragraph_problem(f"{definition}\n\n{later}") is None


def test_first_paragraph_words_skips_headings_and_reports_both_bounds():
    short, long_ = " ".join(["كلمة"] * 10), " ".join(["كلمة"] * 90)
    assert "first_paragraph_words" in _first_paragraph_problem(f"### فرعي\n\n{short}")
    assert "الحد الأدنى 40" in _first_paragraph_problem(short)
    assert "الحد الأقصى 55" in _first_paragraph_problem(long_)
    assert _first_paragraph_problem(long_, low=None, high=100) is None


def test_first_paragraph_words_fails_when_the_section_has_no_paragraph():
    assert "لا توجد فقرة" in _first_paragraph_problem("- نقطة\n- نقطة")


def test_strict_defaults_to_false_and_reads_the_front_matter(tmp_path):
    niche = make_niche(tmp_path)
    put_format(niche, "x.md", TEMPLATE.format(id="x"))
    assert formats.load_format(niche, "x").strict is False
    strict = TEMPLATE.format(id="x").replace("snippet_target: list", "snippet_target: list\nstrict: true")
    put_format(niche, "x.md", strict)
    gates.approve(niche.paths, "template:x", by="K")
    assert formats.load_format(niche, "x").strict is True


def test_strict_must_be_a_bool(tmp_path):
    niche = make_niche(tmp_path)
    text = TEMPLATE.format(id="x").replace("snippet_target: list", "snippet_target: list\nstrict: yes-please")
    put_format(niche, "x.md", text)
    with pytest.raises(UserFixableError, match="strict"):
        formats.load_format(niche, "x")


def test_min_items_and_max_items_are_value_checks(tmp_path):
    niche = make_niche(tmp_path)
    text = TEMPLATE.format(id="x").replace("{type: max_words, value: 80}", "{type: min_items, value: 3}")
    put_format(niche, "x.md", text)
    assert formats.load_format(niche, "x").sections[0].checks[0].type == "min_items"
    put_format(niche, "x.md", text.replace("{type: min_items, value: 3}", "{type: max_items}"))
    with pytest.raises(UserFixableError, match="max_items"):
        formats.load_format(niche, "x")


def test_an_unapproved_strict_template_in_the_niche_is_refused_with_the_approve_command(tmp_path):
    from contentlib import gates
    from contentlib.errors import GateNotApproved

    niche = make_niche(tmp_path)
    strict = TEMPLATE.format(id="x").replace("snippet_target: list", "snippet_target: list\nstrict: true")
    put_format(niche, "x.md", strict)
    with pytest.raises(GateNotApproved, match=r"approve template:x --by"):
        formats.load_format(niche, "x")
    gates.approve(niche.paths, "template:x", by="K")
    assert formats.load_format(niche, "x").strict is True
