import re

import pytest
from briefkit import HUB_ID, PAGE_ID, brief_with, setup, valid_brief, write_brief

from contentlib import brief, brief_render, formats
from contentlib.errors import UserFixableError
from contentlib.store import write_json


@pytest.fixture()
def niche(tmp_path):
    found = setup(tmp_path)[0]
    write_brief(found)
    return found


def headings(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if re.match(r"^##\s", line)]


def test_every_template_heading_appears_in_the_rendered_file(niche):
    brief.render_to_file(niche, PAGE_ID)
    template = brief_render.TEMPLATE_PATH.read_text(encoding="utf-8")
    rendered = niche.paths.brief_md(PAGE_ID).read_text(encoding="utf-8")
    assert len(headings(template)) >= 8
    for heading in headings(template):
        assert heading in headings(rendered), heading


def test_template_covers_the_plans_sections():
    template = brief_render.TEMPLATE_PATH.read_text(encoding="utf-8")
    for needle in ("Information Gain", "Must Cover", "Sub-topics", "Entities", "PAA", "CTA", "Featured Snippet"):
        assert needle in template, needle


def test_render_fills_the_brief_and_leaves_no_placeholder(niche):
    brief.render_to_file(niche, PAGE_ID)
    text = niche.paths.brief_md(PAGE_ID).read_text(encoding="utf-8")
    assert "{{" not in text
    doc = valid_brief()
    for needle in (doc["title"], doc["information_gain"], doc["audience"], doc["cta"], doc["main_keyword"],
                   "نزول السورة", "عذاب القبر", "ما فضل قراءة سورة الملك كل ليلة؟", HUB_ID,
                   "صحيح الترغيب", "لا تذكر حديثا ضعيفا", "guide"):
        assert needle in text, needle


def test_render_is_deterministic(niche):
    brief.render_to_file(niche, PAGE_ID)
    first = niche.paths.brief_md(PAGE_ID).read_bytes()
    brief.render_to_file(niche, PAGE_ID)
    assert niche.paths.brief_md(PAGE_ID).read_bytes() == first


def test_serp_evidence_from_data_json_is_included(niche):
    data = {"serp_references": [{"position": 1, "url": "https://site1.com/blog/post", "title": "عنوان",
                                 "content_type": "blog_post", "content_format": "guide"}],
            "common_headings": [{"text": "نزول السورة", "level": 2, "pages": 5, "variants": []}],
            "length": {"pages": 5, "median": 1500, "min": 1000, "max": 2000,
                       "suggested": {"min_words": 1300, "max_words": 1900}}}
    write_json(niche.paths.brief_data(PAGE_ID), data)
    brief.render_to_file(niche, PAGE_ID)
    text = niche.paths.brief_md(PAGE_ID).read_text(encoding="utf-8")
    assert "https://site1.com/blog/post" in text and "blog_post" in text
    assert "1500" in text and "نزول السورة" in text


def test_brief_text_cannot_inject_a_placeholder(niche):
    write_brief(niche, brief_with(audience="جمهور {{title}} عام وواسع"))
    brief.render_to_file(niche, PAGE_ID)
    text = niche.paths.brief_md(PAGE_ID).read_text(encoding="utf-8")
    assert "جمهور {{title}} عام وواسع" in text


def test_render_refuses_a_brief_with_problems(niche):
    write_brief(niche, brief_with(information_gain=""))
    with pytest.raises(UserFixableError, match="information_gain"):
        brief.render_to_file(niche, PAGE_ID)
    assert not niche.paths.brief_md(PAGE_ID).exists()


def test_check_reports_rendered_only_while_the_file_matches(niche):
    assert brief.check(niche, PAGE_ID)["rendered"] is False
    brief.render_to_file(niche, PAGE_ID)
    assert brief.check(niche, PAGE_ID)["rendered"] is True
    write_brief(niche, brief_with(cta="اتصل بنا اليوم"))
    assert brief.check(niche, PAGE_ID)["rendered"] is False


def test_unfilled_template_placeholders_are_an_error(niche, tmp_path, monkeypatch):
    broken = tmp_path / "broken.md"
    broken.write_text("# {{title}} {{mystery}}\n", encoding="utf-8")
    monkeypatch.setattr(brief_render, "TEMPLATE_PATH", broken)
    with pytest.raises(UserFixableError, match="mystery"):
        brief.render_to_file(niche, PAGE_ID)


# ---- the approval precheck

def test_precheck_lists_the_problems(niche):
    write_brief(niche, brief_with(audience="", title=""))
    with pytest.raises(UserFixableError) as caught:
        brief.precheck(niche, f"brief:{PAGE_ID}")
    assert "audience" in str(caught.value) and "title" in str(caught.value)


def test_precheck_asks_for_a_render_when_the_md_is_missing_or_stale(niche):
    with pytest.raises(UserFixableError, match="brief render"):
        brief.precheck(niche, f"brief:{PAGE_ID}")
    brief.render_to_file(niche, PAGE_ID)
    brief.precheck(niche, f"brief:{PAGE_ID}")
    write_brief(niche, brief_with(cta="اتصل بنا اليوم"))
    with pytest.raises(UserFixableError, match="brief render"):
        brief.precheck(niche, f"brief:{PAGE_ID}")


def test_precheck_rejects_a_gate_name_without_a_page(niche):
    with pytest.raises(UserFixableError, match="brief:<page-id>"):
        brief.precheck(niche, "brief:")


def test_the_rendered_brief_stays_current_when_only_line_endings_change(niche):
    brief.render_to_file(niche, PAGE_ID)
    source = niche.paths.brief_json(PAGE_ID)
    source.write_bytes(source.read_bytes().replace(b"\n", b"\r\n"))
    assert brief_render.is_current(niche, PAGE_ID)


def test_template_path_finds_the_hyphenated_file_of_an_underscored_format(niche):
    found = formats.template_path(niche, "how_to")
    assert found.name == "how-to.md" and found.exists()


def test_the_rendered_brief_names_the_template_file_that_exists(niche):
    brief.render_to_file(niche, PAGE_ID)
    text = niche.paths.brief_md(PAGE_ID).read_text(encoding="utf-8")
    line = next(row for row in text.splitlines() if "قالب الفورمات المستخدم" in row)
    label = formats.template_label(niche, "guide")
    assert label in line and not label.startswith("/")
    shown = label.removeprefix("plugin: ")
    base = niche.root if shown == label else formats.PLUGIN_ROOT
    assert (base / shown).resolve() == formats.template_path(niche, "guide").resolve()


def test_a_niche_template_is_shown_relative_to_the_niche(niche):
    niche.paths.formats.mkdir(parents=True, exist_ok=True)
    (niche.paths.formats / "how-to.md").write_text("x", encoding="utf-8")
    assert formats.template_label(niche, "how_to") == "formats/how-to.md"
    assert formats.template_label(niche, "listicle").startswith("plugin: skills/write-content/references/formats/")


def test_snippet_facts_are_rendered_and_skipped_when_empty(niche):
    snippet = {"owner": "mawdoo3.com", "shape": "list", "text": "x", "ai_overview": True}
    text = brief_render._evidence({"serp": {"snippet": snippet}})
    assert "الـ Featured Snippet عند mawdoo3.com (list) · يظهر AI Overview في النتائج" in text
    unowned = {**snippet, "owner": None, "ai_overview": False}
    assert "الـ Featured Snippet (list)" in brief_render._evidence({"serp": {"snippet": unowned}})
    empty = {"owner": None, "shape": None, "text": None, "ai_overview": False}
    length = {"pages": 1, "median": 1, "min": 1, "max": 1}
    skipped = brief_render._evidence({"serp": {"snippet": empty}, "length": length})
    assert "Featured Snippet" not in skipped and "AI Overview" not in skipped


def test_render_marks_each_outline_action_and_describes_the_live_page(tmp_path):
    found = setup(tmp_path, status="needs_rewrite")[0]
    doc = brief_with(outline=[{**item, "action": "rewrite" if n else "keep"}
                              for n, item in enumerate(valid_brief()["outline"])])
    write_brief(found, doc)
    current = {"url": "https://example.com/old/", "words": 300, "median_gap": 900, "answer_first": False,
               "headings": [], "text_path": f"briefs/{PAGE_ID}.current.md"}
    write_json(found.paths.brief_data(PAGE_ID), {"current_page": current})
    brief.render_to_file(found, PAGE_ID)
    text = found.paths.brief_md(PAGE_ID).read_text(encoding="utf-8")
    assert "نزول السورة `[subtopics]` **[keep]**" in text and "**[rewrite]**" in text
    assert "https://example.com/old/: 300 كلمة (الفرق عن median المنافسين: +900)" in text
    assert f"`briefs/{PAGE_ID}.current.md`" in text and "لا تجاوب مباشرة" in text
