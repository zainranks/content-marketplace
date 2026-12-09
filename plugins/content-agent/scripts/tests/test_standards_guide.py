"""The writing guide's rules (team guide, 2026-12-09): keywords in their H2 and the paragraph under it."""
from test_standards_checks import COMPLIANT, KEYWORD, brief, draft_of, swap

from contentlib import standards_guide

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
