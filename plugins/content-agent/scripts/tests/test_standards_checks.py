import pytest
from review_fixtures import filler
from support import make_niche

from contentlib import mdparse, standards_checks
from contentlib import writing_standards as ws

KEYWORD = "تحسين محركات البحث"
BUTTON = "احجز استشارتك المجانية"
SEEDED_TERMS = ["نص عام", "الفكرة بوضوح", "دون تعقيد"]
AUDIENCE_TERMS = ["القارئ", "إطالة"]

COMPLIANT = f"""---
page_id: seo-guide
title: "{KEYWORD}: دليل"
meta_title: "{KEYWORD}"
meta_description: "وصف"
---
# {KEYWORD}: دليل عملي

{KEYWORD} هو ما يجعل موقعك يظهر في نتائج البحث. {filler(10)}

{filler(20, 2)}

**ما ستتعلمه في هذا المقال**
- {filler(6)}
- {filler(6, 1)}
- {filler(6, 2)}

<!-- section: steps -->
## خطوات {KEYWORD}
{KEYWORD} تبدأ بخطوات واضحة. {filler(20)}

### الخطوة الأولى
{filler(30, 1)}

### الخطوة الثانية
1- {filler(8)}
2- {filler(8, 1)}
3- {filler(8, 2)}

<!-- section: hard_cta -->
## احجز استشارتك وابدأ اليوم
{filler(25, 3)}

{BUTTON}

[image: marketing visual]

<!-- section: conclusion -->
## خلاصة
{filler(20, 4)} وهذا هو {KEYWORD}.

<!-- section: faq -->
## الأسئلة الشائعة
### ما هي البداية؟
{filler(25)}

### كم تستغرق النتائج؟
{filler(25, 4)}

### هل أحتاج مطورًا؟
{filler(25, 5)}
"""


def brief(**changes: object) -> dict:
    base = {
        "main_keyword": KEYWORD, "format_id": "how_to", "article_type": ws.HOW_TO, "sources_section": False,
        "conversion": {"offer": "خدمة", "cta_button": BUTTON}, "topic_terms": SEEDED_TERMS,
        "audience_terms": AUDIENCE_TERMS,
    }
    return {**base, **changes}


@pytest.fixture()
def niche(tmp_path):
    return make_niche(tmp_path, writing_standards="seo-acuity", internal_links=False)


def draft_of(text: str) -> mdparse.Draft:
    return mdparse.parse_draft(text)


def structure(text: str = COMPLIANT, **brief_changes: object) -> dict:
    return standards_checks.standards_structure(draft_of(text), brief(**brief_changes))


def style(niche, text: str = COMPLIANT, **brief_changes: object) -> dict:
    return standards_checks.standards_style(niche, draft_of(text), brief(**brief_changes))


def problems(check: dict) -> str:
    return " | ".join(check["missing"])


def swap(old: str, new: str, text: str = COMPLIANT) -> str:
    assert old in text
    return text.replace(old, new, 1)


# ------------------------------------------------------------------ entry point and compliant draft

def test_a_compliant_draft_passes_both_checks(niche):
    assert structure()["status"] == "pass", problems(structure())
    assert style(niche)["status"] == "pass", problems(style(niche))


def test_run_returns_the_three_checks_in_order(niche):
    results = standards_checks.run(niche, draft_of(COMPLIANT), brief())
    assert [r["id"] for r in results] == ["standards_structure", "standards_style", "standards_judgment"]
    assert [r["status"] for r in results] == ["pass", "pass", "needs_judgment"]


def test_judgment_placeholder_waits_for_the_reviewer():
    check = standards_checks.standards_judgment_placeholder()
    assert (check["id"], check["status"]) == ("standards_judgment", "needs_judgment")


def test_judgment_placeholder_message_names_no_code():
    details = " ".join(standards_checks.standards_judgment_placeholder()["details"])
    assert "ws." not in details and "CRITERIA" not in details
    assert str(len(ws.CRITERIA)) in details


# ------------------------------------------------------------------ standards_structure

def test_a_second_h1_fails():
    assert "H1" in problems(structure(swap("### الخطوة الأولى", "# عنوان ثان")))


def test_a_skipped_heading_level_fails():
    assert "H4" in problems(structure(swap("### الخطوة الأولى", "#### الخطوة الأولى")))


def test_an_h2_with_h3s_needs_a_bridge_paragraph():
    text = swap(f"{KEYWORD} تبدأ بخطوات واضحة. {filler(20)}\n\n### الخطوة الأولى", "### الخطوة الأولى")
    assert "الفقرة الرابطة" in problems(structure(text))


def test_a_heading_that_answers_itself_fails():
    text = swap("### ما هي البداية؟", "### ما هي البداية؟ هي أن تبدأ الآن")
    assert "نفس السطر" in problems(structure(text))


def test_the_take_away_label_is_required():
    text = swap("**ما ستتعلمه في هذا المقال**\n", "ما ستتعلمه في هذا المقال\n")
    assert "Take Away" in problems(structure(text))


@pytest.mark.parametrize("bullets", [2, 6])
def test_the_take_away_needs_three_to_five_bullets(bullets):
    items = "\n".join(f"- {filler(6, i)}" for i in range(bullets))
    old = "\n".join(f"- {filler(6, i)}" for i in range(3))
    assert "Take Away" in problems(structure(swap(old, items)))


def test_the_intro_allows_four_paragraphs_besides_the_take_away():
    extra = "\n\n".join(filler(10, i) for i in range(3))
    four = swap("**ما ستتعلمه", f"{extra}\n\n**ما ستتعلمه")  # 2 + 3 = 5 paragraphs
    assert "المقدمة" in problems(structure(four))
    three = swap("**ما ستتعلمه", f"{filler(10)}\n\n**ما ستتعلمه")  # 2 + 1 = 3
    assert structure(three)["status"] == "pass"


def test_the_main_keyword_must_be_in_the_first_h2():
    assert "أول H2" in problems(structure(swap(f"## خطوات {KEYWORD}", "## خطوات عامة")))


def test_closing_sections_must_follow_the_blueprint_order():
    text = swap("<!-- section: conclusion -->", "<!-- section: faq -->").replace(
        "<!-- section: faq -->\n## الأسئلة", "<!-- section: conclusion -->\n## الأسئلة")
    assert "الترتيب" in problems(structure(text))


def test_an_unmarked_closing_section_is_asked_for_its_marker_not_deleted():
    text = swap("<!-- section: faq -->\n", "")
    found = problems(structure(text, outline=[{"level": 2, "text": "الأسئلة الشائعة", "section": "faq"}]))
    assert "<!-- section: faq -->" in found and "قسم زائد" not in found


def test_an_unmarked_section_the_outline_does_not_name_asks_for_a_marker_or_a_move():
    found = problems(structure(swap("<!-- section: faq -->\n", "")))
    assert "<!-- section: " in found and "قسم زائد" not in found


def test_the_closing_order_message_shows_the_order_found():
    text = swap("<!-- section: conclusion -->", "<!-- section: faq -->").replace(
        "<!-- section: faq -->\n## الأسئلة", "<!-- section: conclusion -->\n## الأسئلة")
    assert "الترتيب الحالي: hard_cta، faq، conclusion" in problems(structure(text))


def test_no_other_h2_may_follow_the_hard_cta():
    text = COMPLIANT + f"\n## قسم زائد\n{filler(10)}\n"
    assert "قسم زائد" in problems(structure(text))


def test_sources_must_not_exist_unless_the_brief_asks_for_them():
    text = COMPLIANT + f"\n<!-- section: sources -->\n## المصادر\n{filler(10)}\n"
    assert "المصادر" in problems(structure(text))
    assert structure(text, sources_section=True)["status"] == "pass"
    assert "المصادر" in problems(structure(text, sources_section=True, article_type=ws.COMMERCIAL))


def test_sources_must_come_last():
    text = swap("<!-- section: hard_cta -->", f"<!-- section: sources -->\n## المصادر\n{filler(10)}\n\n"
                "<!-- section: hard_cta -->")
    assert structure(text, sources_section=True)["status"] == "fail"


def test_a_missing_closing_section_is_not_reported_here():
    text = COMPLIANT.split("<!-- section: conclusion -->")[0]
    assert structure(text)["status"] == "pass"


def test_the_hard_cta_needs_the_button_text_and_the_marketing_image():
    assert BUTTON in problems(structure(swap(BUTTON, "اضغط هنا")))
    assert "marketing visual" in problems(structure(swap("[image: marketing visual]", "")))


def test_the_hard_cta_falls_back_to_the_placeholder_without_a_brief_button():
    text = swap(BUTTON, ws.CTA_PLACEHOLDER)
    assert structure(text, conversion={"offer": "x"})["status"] == "pass"
    assert ws.CTA_PLACEHOLDER in problems(structure(COMPLIANT, conversion={"offer": "x"}))


def test_the_faq_needs_three_to_six_questions_with_short_answers():
    two = COMPLIANT.rsplit("### هل أحتاج مطورًا؟", 1)[0]
    assert "FAQ" in problems(structure(two))
    long = swap(f"### كم تستغرق النتائج؟\n{filler(25, 4)}",
                f"### كم تستغرق النتائج؟\n{filler(ws.FAQ_ANSWER_MAX_WORDS + 5)}")
    assert "FAQ" in problems(structure(long))


def test_the_conclusion_repeats_the_main_keyword():
    assert "الخلاصة" in problems(structure(swap(f"وهذا هو {KEYWORD}.", "وهذا كل شيء.")))


@pytest.mark.parametrize("conversion", ["Book a call", ["Book a call"]])
def test_a_conversion_that_is_not_an_object_asks_for_the_placeholder_button(conversion):
    assert ws.CTA_PLACEHOLDER in problems(structure(swap(BUTTON, "زر"), conversion=conversion))


def test_terms_given_as_one_string_are_one_term_not_letters(niche):
    check = style(niche, topic_terms="xyzzy plugh")
    assert "xyzzy plugh" in problems(check) and "، x" not in problems(check)


def test_a_comparison_needs_a_table():
    assert "جدول" in problems(structure(article_type=ws.COMPARISON))
    table = swap("<!-- section: hard_cta -->", "| أ | ب |\n|---|---|\n| 1 | 2 |\n\n<!-- section: hard_cta -->")
    assert structure(table, article_type=ws.COMPARISON)["status"] == "pass"


# ------------------------------------------------------------------ standards_style

@pytest.mark.parametrize("phrase", [
    "we leverage it", "مما لا شك فيه أنها مهمة", "ومما لا شك فيه أنها مهمة", "وفي عالمنا المتسارع نجدها",
    "فمما لا شك فيه أنها مهمة",
])
def test_a_banned_phrase_fails(niche, phrase):
    check = style(niche, swap(filler(30, 1), f"{phrase} {filler(10)}"))
    assert check["status"] == "fail" and phrase.split()[1] in problems(check)


def test_a_banned_word_inside_another_word_is_not_a_match(niche):
    assert style(niche, swap(filler(30, 1), f"unlocked leveraged {filler(10)}"))["status"] == "pass"


def test_a_paragraph_over_sixty_words_fails(niche):
    check = style(niche, swap(filler(30, 1), filler(ws.PARAGRAPH_MAX_WORDS + 5)))
    assert check["status"] == "fail" and str(ws.PARAGRAPH_MAX_WORDS) in problems(check)


def test_manual_numbered_lines_are_not_one_long_paragraph(niche):
    steps = "\n".join(f"{i}- {filler(25, i)}" for i in range(1, 5))
    assert style(niche, swap("1- ", "9- ").replace(f"9- {filler(8)}", steps))["status"] == "pass"


def test_a_long_paragraph_starting_with_a_year_range_still_fails(niche):
    check = style(niche, swap(filler(30, 1), f"2019 - 2024 {filler(ws.PARAGRAPH_MAX_WORDS + 5)}"))
    assert check["status"] == "fail" and str(ws.PARAGRAPH_MAX_WORDS) in problems(check)


def test_a_manual_step_longer_than_a_paragraph_warns(niche):
    steps = f"1- {filler(ws.PARAGRAPH_MAX_WORDS + 5, 1)}\n2- {filler(10, 2)}"
    check = style(niche, swap("1- ", "9- ").replace(f"9- {filler(8)}", steps))
    assert check["status"] == "warn" and "خطوة" in problems(check)


def test_a_markdown_step_longer_than_a_paragraph_warns(tmp_path):
    english = make_niche(tmp_path, writing_standards="seo-acuity", internal_links=False, language_code="en")
    text = swap("1- ", "1. ").replace("2- ", "2. ").replace("3- ", "3. ")
    text = text.replace("1. ", f"1. {filler(ws.PARAGRAPH_MAX_WORDS + 5)} ", 1)
    check = standards_checks.standards_style(english, draft_of(text), brief())
    assert check["status"] == "warn" and "خطوة" in problems(check)


def test_an_arabic_niche_must_use_manual_numbering(niche):
    text = swap("1- ", "1. ").replace("2- ", "2. ").replace("3- ", "3. ")
    check = style(niche, text)
    assert check["status"] == "fail" and "1- " in problems(check)


def test_an_english_niche_may_use_markdown_lists(tmp_path):
    english = make_niche(tmp_path, writing_standards="seo-acuity", internal_links=False, language_code="en")
    text = swap("1- ", "1. ").replace("2- ", "2. ").replace("3- ", "3. ")
    assert standards_checks.standards_style(english, draft_of(text), brief())["status"] == "pass"


def test_a_long_bullet_warns(niche):
    check = style(niche, swap(f"- {filler(6, 1)}", f"- {filler(ws.BULLET_MAX_WORDS + 5)}"))
    assert check["status"] == "warn"


def test_an_unknown_bracket_marker_warns_and_the_allowed_ones_do_not(niche):
    check = style(niche, swap("[image: marketing visual]", "[image: marketing visual]\n\n[ضع صورة هنا]"))
    assert check["status"] == "warn" and "ضع صورة هنا" in problems(check)
    allowed = swap("[image: marketing visual]", "[image: marketing visual]\n\n[infographic: x]\n\n"
                   "[customer review screenshot]\n\n[product/service]\n\n[CTA button placeholder]")
    assert style(niche, allowed)["status"] == "pass"


def test_links_and_images_are_not_markers(niche):
    text = swap(filler(30, 1), f"{filler(10)} [anchor](page:x) ![alt](a.png) [ref](https://e.com)")
    assert style(niche, text)["status"] == "pass"


def cta_brief(button: str | None) -> dict:
    conversion = {"offer": "خدمة", **({"cta_button": button} if button else {})}
    return {**brief(), "conversion": conversion}


def style_with_marker(niche, marker: str, button: str | None, extra: str = "") -> dict:
    text = swap(BUTTON, f"{marker} {BUTTON}") if marker else COMPLIANT
    text = text.replace("[image: marketing visual]", f"[image: marketing visual]{extra}", 1)
    return standards_checks.standards_style(niche, draft_of(text), cta_brief(button))


def test_the_briefs_bracketed_cta_code_is_not_an_unknown_marker(niche):
    check = style_with_marker(niche, "[cta-courses]", "[cta-courses]")
    assert "cta-courses" not in problems(check)


def test_another_marker_is_still_refused_next_to_the_briefs_cta_code(niche):
    check = style_with_marker(niche, "[cta-courses]", "[cta-courses]", extra="\n\n[cta-other]")
    unknown = [m for m in check["missing"] if "علامة غير مسموحة" in m]
    assert len(unknown) == 1 and "cta-other" in unknown[0] and "[cta-courses]" in unknown[0]


def test_a_cta_code_is_refused_when_the_brief_has_no_button(niche):
    check = style_with_marker(niche, "[cta-courses]", None)
    assert "علامة غير مسموحة [cta-courses]" in problems(check)


def test_a_markdown_link_cta_button_is_not_an_unknown_marker(niche):
    button = "[Enrol now](https://example.org/x)"
    check = style_with_marker(niche, button, button)
    assert "علامة غير مسموحة" not in problems(check)


def test_unused_terms_warn_below_the_share(niche):
    check = style(niche, topic_terms=["مصطلح غائب", "آخر غائب", *SEEDED_TERMS[:1]])
    assert check["status"] == "warn" and "مصطلح غائب" in problems(check)


def test_a_failure_outranks_a_warning(niche):
    text = swap(filler(30, 1), f"robust {filler(10)}")
    assert style(niche, text, topic_terms=["غائب واحد"])["status"] == "fail"
