from contentlib import draftfmt

DRAFT = """# فضل سورة الملك

مقدمة فيها [تفسير سورة الملك](page:tafsir-surah-al-mulk) ولينك خارجي [مصدر](https://example.com/a).

<!-- section: subtopics -->
## فضائل السورة
نص مع [الصفحة الرئيسية](page:surah-al-mulk-hub).

<!--section:faq-->
## أسئلة شائعة
"""


def test_page_links_lists_internal_links_in_order():
    assert draftfmt.page_links(DRAFT) == [
        ("تفسير سورة الملك", "tafsir-surah-al-mulk"),
        ("الصفحة الرئيسية", "surah-al-mulk-hub"),
    ]


def test_section_markers_are_found_and_can_be_removed():
    assert draftfmt.section_ids(DRAFT) == ["subtopics", "faq"]
    cleaned = draftfmt.strip_section_markers(DRAFT)
    assert "<!--" not in cleaned
    assert "## فضائل السورة" in cleaned and "## أسئلة شائعة" in cleaned
    assert "\n\n\n" not in cleaned


def test_resolve_page_links_swaps_known_targets_and_reports_the_rest():
    text, unresolved = draftfmt.resolve_page_links(DRAFT, {"tafsir-surah-al-mulk": "https://example.com/tafsir/"})
    assert "[تفسير سورة الملك](https://example.com/tafsir/)" in text
    assert "(page:surah-al-mulk-hub)" not in text
    assert "الصفحة الرئيسية" in text
    assert unresolved == ["surah-al-mulk-hub"]
    assert "[مصدر](https://example.com/a)" in text


def test_section_marker_text_is_built_in_one_place():
    assert draftfmt.section_marker("steps") == "<!-- section: steps -->"
    assert draftfmt.section_ids(draftfmt.section_marker("steps")) == ["steps"]
