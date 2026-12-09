import hashlib

import pytest
from review_fixtures import PAGE_ID, brief, filler, setup_page, skip_brief_standards
from support import make_niche

from contentlib import checkresult, factcheck, mdparse, review
from contentlib import standards_judgments as sj
from contentlib import writing_standards as ws
from contentlib.checkresult import FAIL, NEEDS_JUDGMENT, PASS, make_result
from contentlib.errors import UserFixableError
from contentlib.store import write_json

QUOTES = [filler(8, i) for i in range(6)]  # distinct quotes that exist in DRAFT below
DRAFT = "---\npage_id: p\n---\n# عنوان المقال هنا\n\n" + "\n\n".join(QUOTES) + "\n"
BRIEF = brief(
    information_gain_items=["a b c d", "e f g h", "i j k l"],
    conversion={"offer": "x", "objections": [{"objection": "a", "answered_in": "b"}] * 2},
)


@pytest.fixture(autouse=True)
def label(monkeypatch):
    """The label of the placeholder check is owned by checkresult; tolerate its absence."""
    monkeypatch.setitem(checkresult.LABELS, "standards_judgment", "حكم المعايير")


def draft() -> mdparse.Draft:
    return mdparse.parse_draft(DRAFT)


def crit(cid: str, passed: bool, evidence=None, fix: str = "fix it") -> dict:
    entry: dict = {"id": cid, "pass": passed}
    if evidence is not None:
        entry["evidence"] = evidence
    if not passed:
        entry["fix"] = fix
    return entry


COUNTED = {"information_gain_items": QUOTES[:3], "soft_ctas": QUOTES[:2], "objections_defused": QUOTES[:2]}


def full(**overrides: dict) -> list[dict]:
    """A passing answer for every criterion; `overrides` replace entries by id."""
    entries = []
    for cid, (kind, _) in ws.CRITERIA.items():
        if cid in overrides:
            entries.append(overrides[cid])
        elif kind == ws.VIOLATION:
            entries.append(crit(cid, True))
        else:
            entries.append(crit(cid, True, COUNTED.get(cid, QUOTES[0])))
    return entries


def build(entries: list[dict], brief_data: dict = BRIEF) -> dict:
    return sj.build_check({"standards": {"criteria": entries}}, draft(), brief_data)


# ------------------------------------------------------------------ shape

@pytest.mark.parametrize("data, message", [
    ({"standards": []}, "'standards' must be a JSON object"),
    ({"standards": {"criteria": {}}}, "'standards.criteria' must be a list"),
    ({"standards": {"criteria": ["x"]}}, "every criterion is an object"),
    ({"standards": {"criteria": [{"id": "nope", "pass": True}]}}, "unknown criterion id 'nope'"),
    ({"standards": {"criteria": [{"id": "intent_match", "pass": "yes"}]}}, "'pass' must be true or false"),
    ({"standards": {"criteria": [{"id": "intent_match", "pass": True}] * 2}}, "listed twice"),
    ({"standards": {"criteria": [{"id": "intent_match", "pass": True, "evidence": 5}]}}, "'evidence' must be"),
    ({"standards": {"criteria": [{"id": "intent_match", "pass": True, "evidence": ["a", 1]}]}}, "'evidence' must be"),
    ({"standards": {"criteria": [{"id": "intent_match", "pass": False, "evidence": "x"}]}}, "needs a 'fix'"),
])
def test_shape_errors_are_clear(data, message):
    with pytest.raises(UserFixableError, match=message):
        sj.check_shape(data, "j.json")


def test_shape_accepts_no_block_and_a_good_block():
    assert sj.check_shape({}, "j.json") == {}
    good = {"standards": {"criteria": full()}}
    assert sj.check_shape(good, "j.json") is good


# ------------------------------------------------------------------ missing ids

def test_no_block_or_missing_ids_stay_needs_judgment():
    none = sj.build_check({}, draft(), BRIEF)
    assert none["status"] == NEEDS_JUDGMENT and "intent_match" in " ".join(none["missing"])
    partial = build([e for e in full() if e["id"] != "no_hype"])
    assert partial["status"] == NEEDS_JUDGMENT
    assert "no_hype" in " ".join(partial["missing"]) and "intent_match" not in " ".join(partial["missing"])
    assert partial["id"] == "standards_judgment"


def test_all_passing_passes():
    result = build(full())
    assert result["status"] == PASS and result["missing"] == []


# ------------------------------------------------------------------ PRESENCE

def test_presence_pass_needs_verified_evidence():
    result = build(full(entity_definitions=crit("entity_definitions", True, "a quote that is not in the draft")))
    assert result["status"] == FAIL
    line = next(m for m in result["missing"] if m.startswith("entity_definitions"))
    assert "غير موجود" in line


def test_presence_pass_without_evidence_fails():
    assert build(full(expert_detail=crit("expert_detail", True)))["status"] == FAIL


def test_presence_false_lists_the_fix():
    result = build(full(practitioner_detail=crit("practitioner_detail", False, fix="add a common mistake")))
    assert result["status"] == FAIL
    assert any(m.startswith("practitioner_detail: add a common mistake") for m in result["missing"])


# ------------------------------------------------------------------ counted criteria

def test_information_gain_items_needs_one_quote_per_brief_item():
    assert build(full(information_gain_items=crit("information_gain_items", True, QUOTES[:2])))["status"] == FAIL
    assert build(full(information_gain_items=crit("information_gain_items", True, QUOTES[:3])))["status"] == PASS


def test_unverified_quotes_do_not_count():
    entry = crit("information_gain_items", True, [QUOTES[0], QUOTES[1], "invented quote about nothing at all"])
    assert build(full(information_gain_items=entry))["status"] == FAIL


def test_the_same_quote_twice_counts_once():
    entry = crit("soft_ctas", True, [QUOTES[0], QUOTES[0]])
    assert build(full(soft_ctas=entry))["status"] == FAIL


def build_on(text: str, entries: list[dict]) -> dict:
    return sj.build_check({"standards": {"criteria": entries}}, mdparse.parse_draft(text), BRIEF)


def test_the_same_sentence_in_another_case_or_with_a_dot_counts_once():
    entry = crit("soft_ctas", True, [QUOTES[0], QUOTES[0] + "."])
    assert build(full(soft_ctas=entry))["status"] == FAIL


def test_two_overlapping_windows_of_one_sentence_count_once():
    sentence = "جرب خدمتنا المجانية اليوم واحصل على تقرير كامل عن موقعك"
    words = sentence.split()
    text = DRAFT.replace("# عنوان المقال هنا\n\n", f"# عنوان المقال هنا\n\n{sentence}\n\n")
    entry = crit("soft_ctas", True, [" ".join(words[0:5]), " ".join(words[3:8])])
    assert build_on(text, full(soft_ctas=entry))["status"] == FAIL


def test_a_counted_quote_from_a_heading_does_not_count():
    body = "\n\n".join(QUOTES[:5])
    text = f"---\npage_id: p\n---\n# عنوان المقال هنا\n\n## {QUOTES[5]}\n\n{body}\n"
    entry = crit("soft_ctas", True, [QUOTES[0], QUOTES[5]])
    assert build_on(text, full(soft_ctas=entry))["status"] == FAIL


def test_a_quote_inside_an_html_comment_never_counts():
    hidden = "هذا نص مخفي داخل تعليق لا يراه القارئ أبدا"
    text = DRAFT.replace("# عنوان المقال هنا\n\n", f"# عنوان المقال هنا\n\n<!-- soft cta: {hidden} -->\n\n")
    entry = crit("soft_ctas", True, [QUOTES[0], hidden])
    assert build_on(text, full(soft_ctas=entry))["status"] == FAIL


def test_soft_ctas_inside_the_hard_cta_block_do_not_count():
    body = "\n\n".join(QUOTES[:4])
    hard = f"<!-- section: hard_cta -->\n## احجز الآن\n\n{QUOTES[4]}\n\n{QUOTES[5]}\n"
    text = f"---\npage_id: p\n---\n# عنوان المقال هنا\n\n{body}\n\n{hard}"
    assert build_on(text, full(soft_ctas=crit("soft_ctas", True, QUOTES[4:6])))["status"] == FAIL
    assert build_on(text, full(soft_ctas=crit("soft_ctas", True, QUOTES[:2])))["status"] == PASS


@pytest.mark.parametrize("bad_id", [["soft_ctas"], {"a": 1}])
def test_a_non_string_id_is_a_clear_error(bad_id):
    with pytest.raises(UserFixableError, match="unknown criterion id"):
        sj.check_shape({"standards": {"criteria": [{"id": bad_id, "pass": True}]}}, "j.json")


def test_soft_ctas_need_the_standards_minimum():
    one = crit("soft_ctas", True, QUOTES[:ws.SOFT_CTA_MIN - 1])
    assert build(full(soft_ctas=one))["status"] == FAIL


def test_objections_need_one_quote_per_brief_objection():
    one = crit("objections_defused", True, QUOTES[:1])
    assert build(full(objections_defused=one))["status"] == FAIL
    assert build(full(objections_defused=crit("objections_defused", True, QUOTES[:2])))["status"] == PASS


# ------------------------------------------------------------------ VIOLATION

def test_violation_with_a_verified_quote_fails_and_shows_it():
    result = build(full(no_hype=crit("no_hype", False, QUOTES[1], fix="drop the metaphor")))
    assert result["status"] == FAIL
    assert any(m.startswith("no_hype: drop the metaphor") and QUOTES[1] in m for m in result["missing"])


def test_violation_with_an_unverified_quote_is_dropped():
    result = build(full(no_hype=crit("no_hype", False, "a quote nobody wrote anywhere", fix="x")))
    assert result["status"] == PASS and result["missing"] == []
    assert any("no_hype" in d for d in result["details"])


def test_violation_pass_true_needs_nothing():
    assert build(full(no_fake_proof=crit("no_fake_proof", True)))["status"] == PASS


# ------------------------------------------------------------------ finalize round trip

PAGE_DRAFT = """---
page_id: {pid}
title: "t"
meta_title: "t"
meta_description: "d"
---
# فضل سورة الملك

{quotes}
"""


def seo_niche(tmp_path):
    return make_niche(tmp_path, writing_standards="seo-acuity", internal_links=False)


def prepared(tmp_path, monkeypatch):
    monkeypatch.setattr(factcheck, "run_factcheck", lambda niche, text: [])
    skip_brief_standards(monkeypatch)
    niche = seo_niche(tmp_path)
    text = PAGE_DRAFT.format(pid=PAGE_ID, quotes="\n\n".join(QUOTES))
    setup_page(niche, draft=text, brief_data=BRIEF)
    original = review._run_checks
    monkeypatch.setattr(review, "_run_checks",
                        lambda *a: [*original(*a), make_result("standards_judgment", NEEDS_JUDGMENT)])
    review.run_review(niche, PAGE_ID)
    return niche, text


def write_judgments(niche, text: str, entries: list[dict]) -> None:
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    write_json(niche.paths.judgments(PAGE_ID), {
        "draft_sha256": sha, "items": [], "niche_rules": {"checked": [], "violations": []},
        "information_gain": {"present": True, "evidence": QUOTES[0]},
        "language": {"issues": []}, "fact_check": {"issues": []},
        "standards": {"criteria": entries},
    })
    write_json(niche.paths.factcheck(PAGE_ID), {"draft_sha256": sha, "checked": [], "issues": []})


def standards_check(result: dict) -> dict:
    return next(c for c in result["checks"] if c["id"] == "standards_judgment")


def test_finalize_turns_the_placeholder_into_pass(tmp_path, monkeypatch):
    niche, text = prepared(tmp_path, monkeypatch)
    write_judgments(niche, text, full())
    assert standards_check(review.finalize_review(niche, PAGE_ID))["status"] == PASS


def test_finalize_turns_a_violation_into_fail(tmp_path, monkeypatch):
    niche, text = prepared(tmp_path, monkeypatch)
    write_judgments(niche, text, full(no_hype=crit("no_hype", False, QUOTES[2], fix="cut it")))
    result = review.finalize_review(niche, PAGE_ID)
    check = standards_check(result)
    assert check["status"] == FAIL and "no_hype" in check["missing"][0]
    assert result["verdict"] != "pass"


def test_finalize_rejects_a_malformed_standards_block(tmp_path, monkeypatch):
    niche, text = prepared(tmp_path, monkeypatch)
    write_judgments(niche, text, [{"id": "bogus", "pass": True}])
    with pytest.raises(UserFixableError, match="unknown criterion id"):
        review.finalize_review(niche, PAGE_ID)


def test_missing_judgments_file_message_names_the_standards_block(tmp_path, monkeypatch):
    niche, _ = prepared(tmp_path, monkeypatch)
    with pytest.raises(UserFixableError, match="standards"):
        review.finalize_review(niche, PAGE_ID)


def test_a_judgments_file_without_the_conclusion_take_away_waits_for_it():
    partial = build([e for e in full() if e["id"] != "conclusion_takeaway"])
    assert partial["status"] == NEEDS_JUDGMENT and "conclusion_takeaway" in " ".join(partial["missing"])
