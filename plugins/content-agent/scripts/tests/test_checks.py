import pytest
from review_fixtures import BRIEF, DRAFT, KEYWORD, brief, filler, make_niche

from contentlib import checkresult, checks, factcheck, formats, mdparse, sectioncheck
from contentlib.config import Thresholds
from contentlib.formats import CheckSpec

THRESHOLDS = Thresholds()


def parsed(text: str = DRAFT) -> mdparse.Draft:
    return mdparse.parse_draft(text)


@pytest.fixture()
def guide(tmp_path):
    return formats.load_format(make_niche(tmp_path), "guide")


# ------------------------------------------------------------------ section check evaluators

def run(kind: str, text: str, draft: mdparse.Draft | None = None, cta=(), **params) -> str | None:
    return sectioncheck.evaluate(CheckSpec(kind, params), text, draft or parsed(), cta)


def test_word_limits():
    assert run("max_words", filler(10), value=10) is None
    assert "max_words" in run("max_words", filler(11), value=10)
    assert run("min_words", filler(10), value=10) is None
    assert "min_words" in run("min_words", filler(9), value=10)


def test_min_numbered_items_counts_ordered_items_or_numbered_headings():
    assert run("min_numbered_items", "1. a\n2. b\n3. c", value=3) is None
    assert run("min_numbered_items", "### 1. أ\nنص\n### 2. ب\nنص\n### 3. ج\nنص", value=3) is None
    assert "min_numbered_items" in run("min_numbered_items", "1. a\n2. b", value=3)


def test_subheadings_and_h2_count():
    assert run("min_subheadings", "### أ\nنص\n### ب\nنص", value=2) is None
    assert "min_subheadings" in run("min_subheadings", "### أ\nنص", value=2)
    assert run("min_h2", "", value=4) is None
    assert "min_h2" in run("min_h2", "", value=9)


def test_table_and_list_checks():
    table = "| a | b |\n|---|---|\n| 1 | 2 |"
    assert run("has_table", table) is None and "has_table" in run("has_table", "نص")
    assert run("has_list", "- a\n- b") is None and run("has_list", "1. a\n2. b") is None
    assert "has_list" in run("has_list", "نص")
    assert run("has_ordered_list", "1. a") is None and "has_ordered_list" in run("has_ordered_list", "- a")


def test_cta_is_a_link_or_a_niche_phrase():
    assert run("has_cta", "[اطلب الآن](https://example.com/x)") is None
    assert run("has_cta", "للحجز تواصل معنا الآن عبر الهاتف", cta=("تواصل معنا الآن",)) is None
    assert "has_cta" in run("has_cta", "لا شيء هنا", cta=("تواصل معنا الآن",))


def test_intro_words_range():
    assert run("intro_words", filler(45), min=40, max=60) is None
    assert "intro_words" in run("intro_words", filler(30), min=40, max=60)
    assert "intro_words" in run("intro_words", filler(70), min=40, max=60)
    assert run("intro_words", filler(70), min=40) is None


def test_items_with_the_same_structure_pass_and_a_deviating_item_is_reported():
    same = "### أ\nنص\n\n- x\n- y\n### ب\nنص\n\n- x\n### ج\nنص\n\n- z"
    assert run("min_items_same_structure", same, value=3) is None
    odd = same + "\n### د\nنص فقط"
    assert "د" in run("min_items_same_structure", odd, value=3)
    assert "min_items_same_structure" in run("min_items_same_structure", "### أ\nنص", value=3)


# ------------------------------------------------------------------ format_structure

def test_a_complete_guide_passes_format_structure(guide):
    check = checks.format_structure(parsed(), BRIEF, guide)
    assert (check["id"], check["label"], check["status"], check["score"]) == (
        "format_structure", "هيكل الفورمات", "pass", 1.0)
    assert check["missing"] == []


def test_marker_less_draft_falls_back_to_the_outline_heading(guide):
    text = "\n".join(line for line in DRAFT.splitlines() if "<!-- section:" not in line)
    assert checks.format_structure(parsed(text), BRIEF, guide)["status"] == "pass"


def test_without_marker_and_with_unrelated_heading_the_section_is_missing(guide):
    text = DRAFT.replace("<!-- section: faq -->\n", "").replace("## الأسئلة الشائعة", "## عنوان آخر تمامًا")
    check = checks.format_structure(parsed(text), BRIEF, guide)
    assert check["status"] == "fail" and check["score"] < 1.0
    assert any("faq" in item for item in check["missing"])


def test_empty_intro_fails_the_intro_section(guide):
    text = DRAFT.replace(DRAFT.split("# ")[1].split("<!-- section: subtopics -->")[0], f"{KEYWORD}\n\n")
    check = checks.format_structure(parsed(text), BRIEF, guide)
    assert any("intro_answer" in item for item in check["missing"])


def test_sections_out_of_order_are_reported(guide):
    text = DRAFT.replace("<!-- section: faq -->", "<!-- section: tmp -->").replace(
        "<!-- section: conclusion -->", "<!-- section: faq -->").replace("<!-- section: tmp -->",
                                                                        "<!-- section: conclusion -->")
    check = checks.format_structure(parsed(text), BRIEF, guide)
    assert check["status"] == "fail"
    assert any("الترتيب" in item for item in check["missing"])


def test_a_failing_section_check_names_the_fix(guide):
    text = DRAFT.replace("### قراءتها قبل النوم", "قراءتها قبل النوم")
    check = checks.format_structure(parsed(text), BRIEF, guide)
    assert check["status"] == "fail"
    assert any("subtopics" in item and "min_subheadings" in item for item in check["missing"])


def test_document_check_failure_fails_the_check(guide):
    text = DRAFT.replace("## معلومات إضافية", "### معلومات إضافية")
    check = checks.format_structure(parsed(text), BRIEF, guide)
    assert check["status"] == "fail" and check["score"] < 1.0
    assert any("min_h2" in item for item in check["missing"])


def test_optional_sections_are_not_required(tmp_path):
    niche = make_niche(tmp_path)
    niche.paths.formats.mkdir()
    (niche.paths.formats / "x.md").write_text(
        "---\nid: x\nsections:\n  - {id: faq, label: أسئلة}\n  - {id: bonus, label: إضافي, required: false}\n---\nb\n",
        encoding="utf-8")
    spec = formats.load_format(niche, "x")
    assert checks.format_structure(parsed(), BRIEF, spec)["status"] == "pass"


# ------------------------------------------------------------------ featured_snippet

def snippet(text: str, target: str = "paragraph") -> dict:
    return checks.featured_snippet(parsed(text), brief(featured_snippet_target=target))


def test_paragraph_snippet_in_the_intro_passes():
    check = snippet(DRAFT)
    assert (check["id"], check["status"]) == ("featured_snippet", "pass")


def test_paragraph_snippet_must_be_40_to_60_words_and_mention_the_keyword():
    short = DRAFT.replace(DRAFT.split("\n\n")[1].split("\n")[0], f"{KEYWORD} " + filler(10))
    assert snippet(short)["status"] == "fail"
    no_keyword = DRAFT.replace("# " + KEYWORD, "# عنوان").replace(f"{KEYWORD} " + filler(43), filler(46))
    assert snippet(no_keyword)["status"] == "fail"


def test_paragraph_snippet_can_be_the_first_paragraph_under_a_heading():
    text = DRAFT.replace(f"{KEYWORD} " + filler(43), filler(20)).replace(
        f"## {KEYWORD} وأهميتها\n" + filler(30), f"## {KEYWORD} وأهميتها\n{KEYWORD} " + filler(43))
    assert snippet(text)["status"] == "pass"


def test_list_snippet_needs_three_items_in_the_intro_or_under_a_heading():
    in_intro = DRAFT.replace(f"{KEYWORD} " + filler(43), "- أ\n- ب\n- ج")
    assert snippet(in_intro, "list")["status"] == "pass"
    under_heading = DRAFT.replace("### نزول السورة\n", "### نزول السورة\n1. أ\n2. ب\n3. ج\n\n")
    assert snippet(under_heading, "list")["status"] == "pass"
    with_lead_in = DRAFT.replace("### نزول السورة\n", "### نزول السورة\nالخطوات:\n\n1. أ\n2. ب\n3. ج\n\n")
    assert snippet(with_lead_in, "list")["status"] == "pass"
    two = DRAFT.replace(f"{KEYWORD} " + filler(43), "- أ\n- ب")
    assert snippet(two, "list")["status"] == "fail"
    assert snippet(DRAFT, "list")["status"] == "fail"


def test_table_snippet_needs_a_table_and_none_always_passes():
    table = DRAFT + "\n| أ | ب |\n|---|---|\n| 1 | 2 |\n"
    assert snippet(table, "table")["status"] == "pass"
    assert snippet(DRAFT, "table")["status"] == "fail"
    check = snippet(DRAFT, "none")
    assert check["status"] == "pass" and "غير مستهدف" in " ".join(check["details"])


# ------------------------------------------------------------------ internal_links

def test_all_required_links_must_appear():
    check = checks.internal_links(parsed(), BRIEF)
    assert (check["id"], check["status"], check["score"], check["threshold"]) == ("internal_links", "pass", 1.0, 1.0)
    two = brief(internal_links=[*BRIEF["internal_links"], {"target": "other-page", "anchor_hint": "صفحة أخرى"}])
    failed = checks.internal_links(parsed(), two)
    assert failed["status"] == "fail" and failed["score"] == 0.5
    assert failed["missing"] == ["other-page (anchor: صفحة أخرى)"]
    assert checks.internal_links(parsed(), brief(internal_links=[]))["status"] == "pass"


def test_internal_links_off_passes_without_page_links_and_fails_listing_them():
    clean = parsed(DRAFT.replace("[تفسير سورة الملك](page:tafsir-surah-al-mulk)", "تفسير سورة الملك"))
    ok = checks.internal_links(clean, brief(internal_links=[]), enabled=False)
    assert ok["status"] == "pass" and "internal links are off for this niche" in " ".join(ok["details"])
    bad = checks.internal_links(parsed(), brief(internal_links=[]), enabled=False)
    assert bad["status"] == "fail" and "page:tafsir-surah-al-mulk" in " ".join(bad["missing"])


@pytest.mark.parametrize("label", ["**الخلاصة:**", "**Take Away**"])
def test_the_take_away_bullets_are_not_the_snippet_list(label):
    take_away = f"{label}\n\n- أ\n- ب\n- ج"
    assert snippet(DRAFT.replace(f"{KEYWORD} " + filler(43), take_away), "list")["status"] == "fail"


def test_a_list_snippet_accepts_three_consecutive_manual_numbered_lines():
    steps = "1- أ\n2- ب\n3- ج"
    text = DRAFT.replace("### نزول السورة\n", f"### نزول السورة\nالخطوات:\n{steps}\n\n")
    assert snippet(text, "list")["status"] == "pass"
    two = DRAFT.replace("### نزول السورة\n", "### نزول السورة\n1- أ\n2- ب\n\n")
    assert snippet(two, "list")["status"] == "fail"
    split = DRAFT.replace("### نزول السورة\n", "### نزول السورة\n1- أ\nنص\n2- ب\n3- ج\n\n")
    assert snippet(split, "list")["status"] == "fail"


# ------------------------------------------------------------------ main_keyword_placement

def test_keyword_in_title_intro_and_h2_passes():
    check = checks.main_keyword_placement(parsed(), BRIEF)
    assert (check["id"], check["status"], check["score"]) == ("main_keyword_placement", "pass", 1.0)


def test_partial_matches_count_and_missing_places_are_named():
    text = DRAFT.replace(f"## {KEYWORD} وأهميتها", "## أهمية عامة").replace(f"# {KEYWORD}: دليل كامل", "# دليل كامل")
    check = checks.main_keyword_placement(parsed(text), BRIEF)
    assert check["status"] == "fail"
    assert any("H2" in item for item in check["missing"]) and any("العنوان" in item for item in check["missing"])
    partial = DRAFT.replace(f"## {KEYWORD} وأهميتها", "## فضل وأهمية سورة الملك")
    assert checks.main_keyword_placement(parsed(partial), BRIEF)["status"] == "pass"


def test_keyword_must_appear_within_the_first_100_words():
    late = DRAFT.replace(f"{KEYWORD} " + filler(43), filler(120))
    check = checks.main_keyword_placement(parsed(late), BRIEF)
    assert any("100" in item for item in check["missing"])


def test_keyword_with_article_and_preposition_still_counts():
    text = DRAFT.replace(KEYWORD + " " + filler(43), "عن بفضل سورة الملك " + filler(43), 1)
    assert checks.main_keyword_placement(parsed(text), BRIEF)["status"] == "pass"


# ------------------------------------------------------------------ over_optimization

def test_keyword_density_below_the_limit_passes():
    check = checks.over_optimization(parsed(), BRIEF, THRESHOLDS)
    assert (check["id"], check["status"], check["threshold"]) == ("over_optimization", "pass", 0.025)
    assert check["score"] < 0.025


FRONT = "---\npage_id: p\n---\n"
LONG_KEYWORD = "أفضل تفسير لسورة الملك للمبتدئين بالصور"  # six words


def test_density_counts_each_occurrence_once_whatever_the_keyword_length():
    # 3 occurrences (title, intro, one H2) in ~300 words is 1%, not 3 × 6 words ÷ 300 = 6%.
    text = (f"{FRONT}# {LONG_KEYWORD}\n\n{LONG_KEYWORD} {filler(120)}\n\n## {LONG_KEYWORD} خطوة\n\n{filler(160, 3)}\n")
    check = checks.over_optimization(parsed(text), brief(main_keyword=LONG_KEYWORD), THRESHOLDS)
    assert check["status"] == "pass" and check["score"] == pytest.approx(3 / 300, abs=0.002)
    assert "3" in check["details"][0]


def test_stuffed_draft_fails():
    stuffed = DRAFT + ("\n\n" + KEYWORD + " ") * 15
    check = checks.over_optimization(parsed(stuffed), BRIEF, THRESHOLDS)
    assert check["status"] == "fail" and check["score"] > 0.025
    assert checks.over_optimization(parsed(stuffed), BRIEF, Thresholds.from_mapping(
        {"keyword_density_max": 0.5}))["status"] == "pass"


# ------------------------------------------------------------------ length

@pytest.mark.parametrize(("words", "status"), [(100, "fail"), (300, "pass"), (900, "warn")])
def test_length_fails_below_and_warns_above_the_brief_target(words, status):
    text = f"{FRONT}# {KEYWORD}\n\n{filler(words - 3)}\n"
    check = checks.length_check(parsed(text), brief(target_length={"min_words": 250, "max_words": 600}))
    assert (check["id"], check["status"], check["score"]) == ("length", status, words)
    assert bool(check["missing"]) == (status != "pass")
    if status != "pass":
        assert "250" in check["missing"][0] and "600" in check["missing"][0]
    if status == "fail":
        assert "الحد الأدنى 250" in check["details"][-1]


def test_length_below_min_only_warns_when_min_is_not_enforced():
    text = f"{FRONT}# {KEYWORD}\n\n{filler(97)}\n"
    target = brief(target_length={"min_words": 250, "max_words": 600})
    assert checks.length_check(parsed(text), target, enforce_min=False)["status"] == "warn"


def test_length_without_a_target_passes():
    assert checks.length_check(parsed(), brief())["status"] == "pass"


# ------------------------------------------------------------------ meta

def test_meta_is_pass_or_warn_never_fail():
    assert checks.meta_check(parsed())["status"] == "pass"
    long_title = DRAFT.replace(f'meta_title: "{KEYWORD} وأسراره"', "meta_title: \"" + "ك" * 80 + '"')
    check = checks.meta_check(parsed(long_title))
    assert check["status"] == "warn" and any("meta_title" in item for item in check["missing"])
    no_meta = "\n".join(line for line in DRAFT.splitlines() if not line.startswith("meta_"))
    check = checks.meta_check(parsed(no_meta))
    assert check["status"] == "warn" and len(check["missing"]) == 2


# ------------------------------------------------------------------ fact_check

def test_fact_check_maps_issue_severity(monkeypatch, tmp_path):
    niche = make_niche(tmp_path)
    seen = {}

    def fake(niche_arg, text):
        seen["args"] = (niche_arg, text)
        return seen["issues"]

    monkeypatch.setattr(factcheck, "run_factcheck", fake)
    seen["issues"] = []
    assert checks.fact_check(niche, DRAFT)["status"] == "pass"
    assert seen["args"] == (niche, DRAFT)
    seen["issues"] = [{"id": "r1", "severity": "warning", "message": "تحذير", "quote": "ق"}]
    assert checks.fact_check(niche, DRAFT)["status"] == "warn"
    seen["issues"].append({"id": "r2", "severity": "error", "message": "خطأ", "quote": "نص"})
    check = checks.fact_check(niche, DRAFT)
    assert check["status"] == "fail" and any("خطأ" in item for item in check["missing"])
    assert check["label"] == "صحة المعلومات"


def test_judgment_placeholders_need_the_reviewer():
    assert checks.niche_rules_placeholder()["status"] == "needs_judgment"
    assert checks.information_gain_placeholder()["status"] == "needs_judgment"


# ------------------------------------------------------------------ how scores are shown

@pytest.mark.parametrize(("check_id", "value", "shown"), [
    ("over_optimization", 0.025, "2.5%"), ("over_optimization", 0.0261, "2.6%"), ("semantic_coverage", 0.85, "85%"),
    ("semantic_coverage", 1.0, "100%"), ("length", 719, "719"), ("meta", None, "-"),
])
def test_score_text_keeps_one_decimal_and_shows_counts_as_counts(check_id, value, shown):
    assert checkresult.score_text(check_id, value) == shown


# ------------------------------------------------------------------ exact_sections

def _marked(*ids: str) -> mdparse.Draft:
    body = "\n".join(f"<!-- section: {i} -->\n## H {i}\n\ntext\n" for i in ids)
    return mdparse.parse_draft("---\nx: 1\n---\n" + body)


def _spec(*ids: str) -> formats.FormatSpec:
    sections = tuple(formats.SectionSpec(i, i, True, "body") for i in ids)
    return formats.FormatSpec("t", "t", "none", sections, (), "", None, strict=True)  # type: ignore[arg-type]


def test_exact_sections_passes_when_the_markers_match_in_order():
    result = checks.exact_sections(_marked("a", "b", "c"), _spec("a", "b", "c"))
    assert (result["id"], result["status"]) == ("exact_sections", "pass")


def test_exact_sections_names_missing_extra_and_reordered_ids():
    missing = checks.exact_sections(_marked("a", "c"), _spec("a", "b", "c"))
    assert missing["status"] == "fail" and any("b" in m and "ناقص" in m for m in missing["missing"])
    extra = checks.exact_sections(_marked("a", "b", "x"), _spec("a", "b"))
    assert extra["status"] == "fail" and any("x" in m and "زائد" in m for m in extra["missing"])
    moved = checks.exact_sections(_marked("b", "a"), _spec("a", "b"))
    assert moved["status"] == "fail" and any("الترتيب" in m for m in moved["missing"])


def test_exact_sections_flags_an_h2_without_a_marker():
    draft = mdparse.parse_draft("---\nx: 1\n---\n<!-- section: a -->\n## A\n\ntext\n\n## Loose\n\ntext\n")
    result = checks.exact_sections(draft, _spec("a"))
    assert result["status"] == "fail" and any("Loose" in m for m in result["missing"])


def test_min_and_max_items_count_h3_items_or_else_list_items():
    spec_min, spec_max = CheckSpec("min_items", {"value": 3}), CheckSpec("max_items", {"value": 3})
    cards = "## S\n\n### a\n\nx\n\n### b\n\nx\n\n### c\n\nx\n"
    bullets = "## S\n\n- a\n- b\n- c\n- d\n"
    for check, text, ok in ((spec_min, cards, True), (spec_max, cards, True), (spec_min, bullets, True),
                            (spec_max, bullets, False), (spec_min, "## S\n\n- a\n", False)):
        message = sectioncheck.evaluate(check, text, mdparse.parse_draft("---\nx: 1\n---\n" + text))
        assert (message is None) is ok, (check, text, message)
