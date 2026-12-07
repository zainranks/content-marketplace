import pytest

from contentlib import mdparse
from contentlib.errors import UserFixableError

DRAFT = """---
page_id: fadl-surah-al-mulk
title: "عنوان من الميتا"
meta_title: "فضل سورة الملك"
---
# فضل سورة الملك: دليل كامل

مقدمة تجيب على **السؤال** الأساسي، وفيها [تفسير سورة الملك](page:tafsir-surah-al-mulk).

<!-- section: subtopics -->
## فضل السورة
نص الفضل الأول.

### الفرع الأول
نص الفرع.

```
## not a heading
```

<!-- section: faq -->

## الأسئلة الشائعة
1. السؤال الأول
2. السؤال الثاني
3. السؤال الثالث

## خلاصة
نص أخير بلا ماركر.
"""


def test_parse_reads_meta_title_and_intro():
    draft = mdparse.parse_draft(DRAFT)
    assert draft.meta["page_id"] == "fadl-surah-al-mulk"
    assert draft.title == "فضل سورة الملك: دليل كامل"
    assert draft.intro.startswith("مقدمة تجيب")
    assert "فضل السورة" not in draft.intro
    assert "section:" not in draft.intro


def test_title_falls_back_to_meta_when_there_is_no_h1():
    draft = mdparse.parse_draft('---\ntitle: "عنوان الميتا"\n---\nنص بلا عنوان\n\n## قسم\nمحتوى\n')
    assert draft.title == "عنوان الميتا"
    assert draft.intro == "نص بلا عنوان"


def test_headings_are_ordered_and_ignore_fenced_code():
    draft = mdparse.parse_draft(DRAFT)
    assert [(h.level, h.text) for h in draft.headings] == [
        (1, "فضل سورة الملك: دليل كامل"), (2, "فضل السورة"), (3, "الفرع الأول"),
        (2, "الأسئلة الشائعة"), (2, "خلاصة"),
    ]


def test_sections_carry_marker_body_and_subheadings():
    draft = mdparse.parse_draft(DRAFT)
    assert [s.heading.text for s in draft.sections] == ["فضل السورة", "الأسئلة الشائعة", "خلاصة"]
    first, faq, last = draft.sections
    assert first.marker == "subtopics"
    assert "نص الفرع" in first.body and "## not a heading" in first.body
    assert [h.text for h in first.subheadings] == ["الفرع الأول"]
    assert faq.marker == "faq"  # the marker may be separated from its heading by a blank line
    assert last.marker is None
    assert "section:" not in first.body


def test_marker_before_the_first_h2_does_not_leak_into_the_intro():
    draft = mdparse.parse_draft("---\na: 1\n---\n# T\n\nمقدمة\n<!-- section: s1 -->\n## قسم\nنص\n")
    assert draft.intro == "مقدمة"
    assert draft.sections[0].marker == "s1"


def test_plain_text_strips_markdown_but_keeps_words():
    draft = mdparse.parse_draft(DRAFT)
    text = draft.plain_text
    assert "**" not in text and "](page:" not in text and "<!--" not in text
    assert "السؤال" in text and "تفسير سورة الملك" in text
    assert "not a heading" not in text  # code blocks are not prose
    assert "1." not in text


def test_body_text_is_the_plain_text_after_the_h1():
    draft = mdparse.parse_draft(DRAFT)
    assert draft.body_text.startswith("مقدمة تجيب على السؤال")
    assert "دليل كامل" not in draft.body_text
    assert "نص أخير بلا ماركر." in draft.body_text


def test_plain_text_handles_table_pipes_and_images():
    plain = mdparse.plain_text("| أ | ب |\n|---|---|\n| 1 | 2 |\n\n![صورة](x.png) و`كود`")
    assert "|" not in plain and "---" not in plain and "x.png" not in plain
    assert "صورة" in plain and "كود" in plain


def test_internal_links_use_draftfmt():
    draft = mdparse.parse_draft(DRAFT)
    assert draft.internal_links == (("تفسير سورة الملك", "tafsir-surah-al-mulk"),)


def test_paragraphs_are_prose_blocks_only():
    draft = mdparse.parse_draft(DRAFT)
    assert draft.paragraphs[0].startswith("مقدمة تجيب على السؤال")
    assert "السؤال الأول" not in " ".join(draft.paragraphs)  # list items are not paragraphs
    assert "نص الفضل الأول." in draft.paragraphs


def test_count_ordered_items_counts_numbers_in_arabic_indic_digits_too():
    assert mdparse.count_ordered_items("1. أ\n2) ب\n\nنص\n\n٣. ج") == 3
    assert mdparse.count_ordered_items("- أ\n- ب") == 0


def test_manual_numbered_lines_count_as_ordered_items():
    assert mdparse.count_ordered_items("1- أ\n2- ب\n3 – ج") == 3
    assert mdparse.count_ordered_items("خطوات:\n١- أ\n٢- ب") == 2
    assert mdparse.count_ordered_items("- أ\n- ب\nنص 5 كلمات") == 0
    assert mdparse.count_ordered_items("1.أ\n1-أ") == 0


def test_a_line_starting_with_a_year_range_is_not_a_step():
    assert mdparse.count_ordered_items("2019 - 2024 كانت سنوات صعبة على السوق") == 0
    assert mdparse.count_ordered_items("نص\n\n5 - 10 دقائق تكفي") == 0


def test_manual_steps_must_count_up_from_one():
    assert mdparse.count_ordered_items("3- أ\n7- ب") == 0
    assert mdparse.count_ordered_items("1- أ\n\n2- ب\n\n3- ج") == 3  # a blank line between steps is fine


def test_manual_steps_lists_each_step_with_its_line():
    assert [n for n, _ in mdparse.manual_steps("مقدمة\n\n1- أ\n2- ب\n\n2019 - 2024 نص")] == [2, 3]


def test_longest_manual_run_counts_consecutive_lines_only():
    assert mdparse.longest_manual_run("1- أ\n2- ب\nنص\n3- ج") == 2
    assert mdparse.longest_manual_run("نص") == 0


def test_numbered_subheadings_are_counted_by_count_numbered_items():
    body = "### 1. الخطوة الأولى\nنص\n### الخطوة 2\nنص\n### ملاحظة\nنص"
    assert mdparse.count_numbered_headings(body) == 2


def test_unordered_list_and_table_detection():
    assert mdparse.has_unordered_list("- a\n- b")
    assert mdparse.has_unordered_list("* a")
    assert not mdparse.has_unordered_list("1. a\n2. b")
    assert mdparse.has_table("| a | b |\n|---|---|\n| 1 | 2 |")
    assert not mdparse.has_table("a | b\nplain text")
    assert not mdparse.has_table("```\n| a | b |\n|---|---|\n```")


def test_count_words_uses_plain_text_and_arabic():
    assert mdparse.count_words("**كلمة** و[رابط هنا](page:abc-d) `x`") == 4
    assert mdparse.count_words("") == 0


def test_blocks_report_kinds():
    kinds = [b.kind for b in mdparse.parse_blocks("نص\n\n- a\n- b\n\n1. x\n\n| a |\n|---|\n| 1 |\n\n## h")]
    assert kinds == ["paragraph", "list", "ordered_list", "table", "heading"]


def test_missing_front_matter_is_a_fixable_error():
    with pytest.raises(UserFixableError, match="front matter"):
        mdparse.parse_draft("# no front matter")


def test_parse_draft_without_h2_has_the_whole_body_as_intro():
    draft = mdparse.parse_draft("---\na: 1\n---\n# T\n\nفقرة واحدة فقط.\n")
    assert draft.sections == ()
    assert draft.intro == "فقرة واحدة فقط."
