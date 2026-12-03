import pytest
from fc_support import write_niche

from contentlib.errors import UserFixableError
from contentlib.factcheck import run_factcheck

HADITH_RULE = {
    "id": "hadith-source",
    "severity": "error",
    "trigger_patterns": ["قال رسول الله", "في الحديث"],
    "require_patterns": ["رواه\\s+\\S+", "متفق عليه"],
    "message": "حديث من غير مصدر",
}


def niche_with(tmp_path, *rules):
    return write_niche(tmp_path, {"rules": list(rules)})


def test_hadith_without_source_is_flagged(tmp_path):
    draft = "مقدمة\n\nقال رسول الله ﷺ إنما الأعمال بالنيات.\n\nخاتمة"
    [issue] = run_factcheck(niche_with(tmp_path, HADITH_RULE), draft)
    assert issue["id"] == "hadith-source"
    assert issue["kind"] == "rule"
    assert issue["severity"] == "error"
    assert issue["message"] == "حديث من غير مصدر"
    assert issue["quote"].startswith("قال رسول الله")
    assert issue["suggestion"] == ""


def test_hadith_with_source_in_same_paragraph_passes(tmp_path):
    draft = "قال رسول الله ﷺ إنما الأعمال بالنيات. رواه البخاري."
    assert run_factcheck(niche_with(tmp_path, HADITH_RULE), draft) == []


def test_alternative_require_pattern_passes(tmp_path):
    assert run_factcheck(niche_with(tmp_path, HADITH_RULE), "في الحديث الصحيح خبر، متفق عليه.") == []


def test_source_in_another_paragraph_does_not_count(tmp_path):
    draft = "قال رسول الله ﷺ إنما الأعمال بالنيات.\n\nرواه البخاري."
    assert len(run_factcheck(niche_with(tmp_path, HADITH_RULE), draft)) == 1


def test_diacritics_do_not_hide_a_trigger(tmp_path):
    draft = "قَالَ رَسُولُ اللَّهِ ﷺ إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ."
    assert len(run_factcheck(niche_with(tmp_path, HADITH_RULE), draft)) == 1


def test_diacritics_do_not_hide_a_require_pattern(tmp_path):
    draft = "قال رسول الله ﷺ كذا. رَوَاهُ البخاري"
    rule = {**HADITH_RULE, "require_patterns": ["رواه"]}
    assert run_factcheck(niche_with(tmp_path, rule), draft) == []


def test_each_failing_paragraph_is_reported_once(tmp_path):
    draft = "قال رسول الله أ في الحديث ب\n\nنص عادي\n\nقال رسول الله ج"
    assert len(run_factcheck(niche_with(tmp_path, HADITH_RULE), draft)) == 2


def test_warning_severity_and_quote_is_trimmed(tmp_path):
    rule = {**HADITH_RULE, "severity": "warning"}
    [issue] = run_factcheck(niche_with(tmp_path, rule), "قال رسول الله " + "كلمة " * 100)
    assert issue["severity"] == "warning"
    assert len(issue["quote"]) == 200


def test_front_matter_and_code_blocks_are_ignored(tmp_path):
    draft = "---\ntitle: قال رسول الله\n---\n# عنوان\n\n```\nقال رسول الله\n```\n\n~~~\nفي الحديث\n~~~\n"
    assert run_factcheck(niche_with(tmp_path, HADITH_RULE), draft) == []


def test_unclosed_fence_hides_the_rest(tmp_path):
    assert run_factcheck(niche_with(tmp_path, HADITH_RULE), "مقدمة\n\n```\nقال رسول الله") == []


def test_english_rule(tmp_path):
    rule = {"id": "stats", "severity": "warning", "trigger_patterns": ["\\d+%"],
            "require_patterns": ["source:"], "message": "Statistic without a source"}
    issues = run_factcheck(niche_with(tmp_path, rule), "Sales grew 40% last year.\n\n12% said yes (source: survey).")
    assert [i["message"] for i in issues] == ["Statistic without a source"]


def test_multiple_rules_run_independently(tmp_path):
    other = {**HADITH_RULE, "id": "second", "trigger_patterns": ["نص"], "message": "ثان"}
    issues = run_factcheck(niche_with(tmp_path, HADITH_RULE, other), "قال رسول الله نص")
    assert [i["id"] for i in issues] == ["hadith-source", "second"]


@pytest.mark.parametrize("change, match", [
    ({"id": None}, r"rules\[0\]\.id"),
    ({"trigger_patterns": None}, r"rules\[0\]\.trigger_patterns"),
    ({"trigger_patterns": []}, r"rules\[0\]\.trigger_patterns"),
    ({"require_patterns": None}, r"rules\[0\]\.require_patterns"),
    ({"severity": "fatal"}, r"rules\[0\]\.severity.*error.*warning"),
    ({"trigger_patterns": ["(unclosed"]}, r"rules\[0\]\.trigger_patterns\[0\].*not a valid regex"),
    ({"require_patterns": ["ok", "[bad"]}, r"rules\[0\]\.require_patterns\[1\].*not a valid regex"),
    ({"trigger_patterns": "قال"}, r"rules\[0\]\.trigger_patterns.*list"),
])
def test_rule_config_errors(tmp_path, change, match):
    rule = {k: v for k, v in {**HADITH_RULE, **change}.items() if v is not None}
    with pytest.raises(UserFixableError, match=match):
        run_factcheck(niche_with(tmp_path, rule), "نص")


def test_rules_must_be_a_list(tmp_path):
    with pytest.raises(UserFixableError, match=r"fact_check\.rules must be a list"):
        run_factcheck(write_niche(tmp_path, {"rules": "x"}), "نص")


def test_duplicate_rule_ids(tmp_path):
    with pytest.raises(UserFixableError, match="duplicate"):
        run_factcheck(niche_with(tmp_path, HADITH_RULE, HADITH_RULE), "نص")
