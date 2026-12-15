"""Which parts of a draft changed between two review rounds."""
from review_fixtures import DRAFT

from contentlib import draftdiff


def test_the_same_draft_has_no_change():
    found = draftdiff.compare(DRAFT, DRAFT)
    assert (found.changed, found.added, found.removed) == ((), (), ())
    assert "subtopics" in found.unchanged and "intro" in found.unchanged


def test_a_section_is_named_by_its_marker():
    new = DRAFT.replace("وتسمى أيضا سورة تبارك.", "وتسمى أيضا سورة تبارك والمانعة.")
    found = draftdiff.compare(DRAFT, new)
    assert found.changed == ("subtopics",)
    assert "faq" in found.unchanged


def test_a_section_without_a_marker_is_named_by_its_heading():
    new = DRAFT.replace("## معلومات إضافية\n", "## معلومات إضافية\nسطر جديد.\n")
    assert draftdiff.compare(DRAFT, new).changed == ("معلومات إضافية",)


def test_a_new_and_a_removed_section_are_listed_apart():
    new = DRAFT.replace("## معلومات إضافية", "## مصادر المقال")
    found = draftdiff.compare(DRAFT, new)
    assert (found.added, found.removed) == (("مصادر المقال",), ("معلومات إضافية",))


def test_the_title_the_front_matter_and_the_intro_are_parts_too():
    new = DRAFT.replace("وأسراره", "وأسرارها").replace("بالتفصيل.", "بالتفصيل الكامل.")
    assert draftdiff.compare(DRAFT, new).changed == ("front matter", "intro")
    retitled = DRAFT.replace("# فضل سورة الملك: دليل كامل", "# فضل سورة الملك كاملًا")
    assert "title" in draftdiff.compare(DRAFT, retitled).changed


def test_two_sections_with_one_heading_keep_apart():
    doubled = DRAFT + "\n## معلومات إضافية\nنص آخر.\n"
    found = draftdiff.compare(doubled, doubled.replace("نص آخر.", "نص مختلف."))
    assert found.changed == ("معلومات إضافية #2",)


def test_quote_found_uses_the_scripts_own_lookup():
    assert draftdiff.quote_found(DRAFT, "وتسمى أيضا سورة تبارك")
    assert draftdiff.quote_found(DRAFT, ["وتسمى أيضا سورة تبارك", "نص عام يشرح الفكرة"])
    assert not draftdiff.quote_found(DRAFT, ["وتسمى أيضا سورة تبارك", "جملة غير موجودة هنا"])
    assert not draftdiff.quote_found(DRAFT, "")
