import json

import pytest
from support import FADL, MP3, SLEEP, TAFSIR, TEXT, blog_results, make_serp, plan_setup, run_cli

from contentlib import calibrate, validate
from contentlib.errors import UserFixableError
from contentlib.store import read_csv, read_json, read_text, write_csv

AGREEING = {FADL: ("blog_post", "guide"), SLEEP: ("blog_post", "guide"), TEXT: ("text_page", ""),
            TAFSIR: ("blog_post", "guide"), MP3: ("video", "")}
MIXED_KEYWORD = "مختلطة"


def validated(tmp_path, **kwargs):
    niche, _, fetcher = plan_setup(tmp_path, **kwargs)
    validate.run(niche, fetcher)
    return niche


def label(niche, labels, second=None):
    path = niche.paths.decisions / "calibration.csv"
    rows = read_csv(path)
    for row in rows:
        if row["keyword"] in labels:
            row["human_type"], row["human_format"] = labels[row["keyword"]]
        if second and row["keyword"] in second:
            row["human2_type"], row["human2_format"] = second[row["keyword"]]
    write_csv(path, rows, calibrate.COLUMNS)


def with_a_mixed_serp(tmp_path):
    mixed = blog_results("m", 3) + [(f"https://agency{n}.com/services/x", "خدمة") for n in range(4)] + [
        (f"https://www.youtube.com/watch?v={n}", "فيديو") for n in range(3)]
    rows = [{"keyword": FADL, "type": "main", "notes": ""}, {"keyword": MIXED_KEYWORD, "type": "main", "notes": ""}]
    serps = {FADL: make_serp(FADL, blog_results("site")), MIXED_KEYWORD: make_serp(MIXED_KEYWORD, mixed)}
    overview = {k: {"search_volume": 900, "keyword_difficulty": 5, "intent": None} for k in serps}
    return validated(tmp_path, rows=rows, serps=serps, overview=overview)


def test_init_writes_a_blind_sheet_and_the_serps_without_the_script_labels(tmp_path):
    niche = validated(tmp_path)
    summary = calibrate.init(niche, count=3)
    rows = read_csv(niche.paths.decisions / "calibration.csv")
    assert summary["keywords"] == 3 and [row["keyword"] for row in rows] == [FADL, SLEEP, TEXT]
    assert list(rows[0]) == calibrate.COLUMNS and rows[0]["human_type"] == ""
    serps = read_text(niche.paths.reports / "calibration-serps.md")
    assert FADL in serps and "https://site1.com/blog/post" in serps and "people_also_ask" in serps
    assert "blog/article URL" not in serps and "strong" not in serps and "confidence" not in serps
    assert "text_page" in serps and "mixed" in serps  # the allowed answers are listed


def test_init_keeps_the_labels_already_written(tmp_path):
    niche = validated(tmp_path)
    calibrate.init(niche, count=2)
    label(niche, {FADL: ("blog_post", "guide")})
    calibrate.init(niche, count=4)
    rows = {row["keyword"]: row for row in read_csv(niche.paths.decisions / "calibration.csv")}
    assert len(rows) == 4 and rows[FADL]["human_type"] == "blog_post" and rows[TAFSIR]["human_type"] == ""


def test_init_needs_a_validation_run(tmp_path):
    niche, _, _ = plan_setup(tmp_path)
    with pytest.raises(UserFixableError, match="Run it first"):
        calibrate.init(niche)


def test_score_measures_agreement_on_the_keywords_the_script_settled(tmp_path):
    niche = validated(tmp_path)
    calibrate.init(niche)
    label(niche, {**AGREEING, SLEEP: ("blog_post", "how_to")})

    result = calibrate.score(niche)

    assert (result["labelled"], result["settled"], result["settled_share"]) == (5, 5, 1.0)
    assert result["type_agreement"] == 1.0 and result["format_agreement"] == 0.67
    assert result["overall_agreement"] == 0.8 and result["target"] == 0.9 and result["passed"] is False
    assert [(d["keyword"], d["script"], d["human"]) for d in result["disagreements"]] == [
        (SLEEP, "blog_post / guide", "blog_post / how_to")]
    assert read_json(niche.paths.runs / "calibration" / "result.json")["overall_agreement"] == 0.8
    report = read_text(niche.paths.reports / "calibration.md")
    assert SLEEP in report and "80%" in report and "blog_post / how_to" in report


def test_full_agreement_on_every_sampled_keyword_passes(tmp_path):
    niche = validated(tmp_path)
    calibrate.init(niche)
    label(niche, AGREEING)
    result = calibrate.score(niche)
    assert result["overall_agreement"] == 1.0 and result["complete"] is True and result["passed"] is True
    assert result["disagreements"] == []


def test_unlabelled_rows_keep_the_calibration_open(tmp_path):
    niche = validated(tmp_path)
    calibrate.init(niche)
    label(niche, {k: v for k, v in AGREEING.items() if k != MP3})
    result = calibrate.score(niche)
    assert (result["labelled"], result["unlabelled"], result["complete"], result["passed"]) == (4, 1, False, False)
    assert result["overall_agreement"] == 1.0


def test_nothing_labelled_is_an_error_that_says_what_to_fill(tmp_path):
    niche = validated(tmp_path)
    calibrate.init(niche)
    with pytest.raises(UserFixableError, match="human_type"):
        calibrate.score(niche)


def test_a_mixed_serp_is_deferred_to_a_person_not_counted_as_a_mistake(tmp_path):
    niche = with_a_mixed_serp(tmp_path)
    calibrate.init(niche)
    label(niche, {FADL: ("blog_post", "guide"), MIXED_KEYWORD: ("service_page", "")})
    result = calibrate.score(niche)
    assert (result["settled"], result["settled_share"], result["overall_agreement"]) == (1, 0.5, 1.0)
    assert [d["keyword"] for d in result["deferred"]] == [MIXED_KEYWORD] and result["disagreements"] == []

    label(niche, {MIXED_KEYWORD: ("mixed", "")})
    assert calibrate.score(niche)["deferred"][0]["human"] == "mixed"


def test_a_person_calling_a_settled_serp_mixed_is_a_disagreement(tmp_path):
    niche = validated(tmp_path)
    calibrate.init(niche, count=2)
    label(niche, {FADL: ("mixed", ""), SLEEP: ("blog_post", "guide")})
    result = calibrate.score(niche)
    assert result["overall_agreement"] == 0.5 and result["disagreements"][0]["human"] == "mixed"


def test_labels_that_are_not_real_types_are_reported_with_their_keyword(tmp_path):
    niche = validated(tmp_path)
    calibrate.init(niche)
    label(niche, {FADL: ("podcast", ""), SLEEP: ("blog_post", "essay")})
    with pytest.raises(UserFixableError) as error:
        calibrate.score(niche)
    assert "podcast" in str(error.value) and FADL in str(error.value) and "essay" in str(error.value)


def test_a_second_rater_shows_how_much_two_people_agree(tmp_path):
    niche = validated(tmp_path)
    calibrate.init(niche)
    label(niche, AGREEING, second={**AGREEING, TAFSIR: ("blog_post", "what_is")})
    assert calibrate.score(niche)["human_agreement"] == 0.8
    label(niche, AGREEING, second={k: ("", "") for k in AGREEING})
    assert calibrate.score(niche)["human_agreement"] is None


def test_tuning_ranks_other_weights_and_thresholds_by_agreement(tmp_path):
    niche = with_a_mixed_serp(tmp_path)
    calibrate.init(niche)
    label(niche, {FADL: ("blog_post", "guide"), MIXED_KEYWORD: ("blog_post", "guide")})
    tuning = calibrate.score(niche)["tuning"]
    assert {"weights", "type_dominance_share", "overall_agreement", "settled_share", "current"} <= set(tuning[0])
    assert sum(1 for option in tuning if option["current"]) == 1
    best = tuning[0]
    assert best["settled_share"] == 1.0 and best["overall_agreement"] == 1.0 and best["current"] is False


def test_calibrate_commands(tmp_path, capsys):
    niche = validated(tmp_path)
    code, out, _ = run_cli(capsys, niche, "calibrate", "init", "--count", "5")
    assert code == 0 and "5 keywords" in out and "decisions/calibration.csv" in out
    label(niche, {**AGREEING, SLEEP: ("blog_post", "how_to")})
    code, out, _ = run_cli(capsys, niche, "calibrate", "score")
    assert code == 0 and "80%" in out and "target 90%" in out and "NOT passed" in out
    code, out, _ = run_cli(capsys, niche, "calibrate", "score", "--json")
    assert json.loads(out)["passed"] is False
