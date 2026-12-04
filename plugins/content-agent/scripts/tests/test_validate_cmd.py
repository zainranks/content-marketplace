import json

from support import FADL, SLEEP, blog_results, make_serp, plan_setup, run_cli, use_fake_dfs, weak_example

from contentlib import calibrate
from contentlib.store import read_csv, write_csv, write_json


def test_estimate_shows_the_cost_and_spends_nothing(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path)
    use_fake_dfs(monkeypatch, fake)
    code, out, _ = run_cli(capsys, niche, "validate", "estimate")
    assert code == 0 and "7 requests" in out and "5 keywords" in out
    code, out, _ = run_cli(capsys, niche, "validate", "estimate", "--json")
    assert json.loads(out)["requests"] == 7 and json.loads(out)["needs_approval"] is False
    assert fake.calls == []


def test_run_says_what_was_decided_and_where_the_files_are(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path)
    use_fake_dfs(monkeypatch, fake)
    code, out, _ = run_cli(capsys, niche, "validate", "run")
    assert code == 0
    assert "5 keywords" in out and "decisions/validation.csv" in out and "reports/validation.md" in out
    assert "keep: 1" in out and "merge: 1" in out

    code, out, _ = run_cli(capsys, niche, "validate", "run", "--json")
    data = json.loads(out)
    assert data["keywords"] == 5 and data["needs_review"] == []
    assert data["suggested"] == {"keep": 1, "merge": 1, "different page type": 1, "separate page": 1, "not a fit": 1}
    assert data["files"]["decisions"] == "decisions/validation.csv"


def test_run_reminds_that_the_labels_are_not_calibrated_until_they_are(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path)
    use_fake_dfs(monkeypatch, fake)

    code, out, _ = run_cli(capsys, niche, "validate", "run")
    assert code == 0 and "not been compared with a person" in out and "calibrate init" in out
    code, out, _ = run_cli(capsys, niche, "validate", "run", "--json")
    assert json.loads(out)["calibrated"] is False

    write_json(calibrate.result_path(niche), {"passed": True, "overall_agreement": 0.95})
    code, out, _ = run_cli(capsys, niche, "validate", "run")
    assert code == 0 and "calibrate" not in out
    code, out, _ = run_cli(capsys, niche, "validate", "run", "--json")
    assert json.loads(out)["calibrated"] is True


def test_run_stops_with_exit_3_until_the_cost_is_approved(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path, thresholds={"approval_request_threshold": 3})
    use_fake_dfs(monkeypatch, fake)
    code, _, err = run_cli(capsys, niche, "validate", "run")
    assert code == 3 and "7 requests" in err and "--approve-cost" in err and fake.calls == []
    code, _, _ = run_cli(capsys, niche, "validate", "run", "--approve-cost", "--limit", "2")
    assert code == 0 and fake.count("serp") == 2


def test_ideas_estimate_then_buy_and_land_in_the_suggestions(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path, thresholds={"approval_request_threshold": 4})
    fake.related = {FADL: [{"keyword": "فضل سورة الملك قبل النوم", "search_volume": 300}]}
    use_fake_dfs(monkeypatch, fake)

    code, out, _ = run_cli(capsys, niche, "validate", "ideas", "--estimate")
    assert code == 0 and "6 requests" in out and fake.calls == []
    code, _, err = run_cli(capsys, niche, "validate", "ideas")
    assert code == 3 and "--approve-cost" in err and fake.calls == []

    code, out, _ = run_cli(capsys, niche, "validate", "ideas", "--seeds", "1", "--per-seed", "20")
    assert code == 0 and "1 idea(s)" in out and "decisions/suggestions.csv" in out
    assert ("related", FADL, 20) in fake.calls and fake.count("related") == 1
    rows = read_csv(niche.paths.decisions / "suggestions.csv")
    assert [row["keyword"] for row in rows] == ["فضل سورة الملك قبل النوم"]


def test_queue_then_set_settles_an_uncertain_keyword(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path, *weak_example())
    use_fake_dfs(monkeypatch, fake)
    code, out, _ = run_cli(capsys, niche, "validate", "run")
    assert code == 0 and "1 keyword(s) need a review" in out

    code, out, _ = run_cli(capsys, niche, "validate", "queue", "--json")
    queue = json.loads(out)
    assert queue[0]["keyword"] == "كلمة" and queue[0]["status"] == "uncertain" and len(queue[0]["results"]) == 10
    code, out, _ = run_cli(capsys, niche, "validate", "queue")
    assert "كلمة" in out and "uncertain" in out and "plain0.net" in out

    code, out, _ = run_cli(capsys, niche, "validate", "set", "كلمة", "--type", "blog_post", "--format", "how_to",
                           "--by", "agent", "--reason", "step-by-step tutorials")
    assert code == 0 and "blog_post / how_to" in out and "keep" in out
    code, out, _ = run_cli(capsys, niche, "validate", "queue", "--json")
    assert json.loads(out) == []
    code, out, _ = run_cli(capsys, niche, "validate", "queue")
    assert "nothing" in out.lower()


def test_set_explains_a_wrong_type_and_exits_2(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path, *weak_example())
    use_fake_dfs(monkeypatch, fake)
    run_cli(capsys, niche, "validate", "run")
    code, _, err = run_cli(capsys, niche, "validate", "set", "كلمة", "--type", "podcast", "--by", "agent",
                           "--reason", "x")
    assert code == 2 and "podcast" in err


def test_classify_fetches_one_serp_and_leaves_the_run_alone(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path)
    use_fake_dfs(monkeypatch, fake)
    code, out, _ = run_cli(capsys, niche, "validate", "classify", FADL, "--json")
    data = json.loads(out)
    assert code == 0 and data["classification"]["content_type"] == "blog_post" and len(data["results"]) == 10
    assert fake.count("serp") == 1 and fake.count("overview") == 0
    assert not (niche.paths.runs / "validation" / "records.json").exists()
    code, out, _ = run_cli(capsys, niche, "validate", "classify", FADL)
    assert "blog_post" in out and "site1.com" in out and fake.count("serp") == 1


def test_groups_lists_each_page_with_the_keywords_merged_into_it(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path)
    use_fake_dfs(monkeypatch, fake)
    run_cli(capsys, niche, "validate", "run")
    code, out, _ = run_cli(capsys, niche, "validate", "groups", "--json")
    groups = {entry["head"]: entry for entry in json.loads(out)}
    assert code == 0 and groups[FADL]["members"] == [{"keyword": SLEEP, "shared_urls": 7}]
    code, out, _ = run_cli(capsys, niche, "validate", "groups")
    assert FADL in out and SLEEP in out


def test_report_rebuilds_the_files_without_fetching(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path)
    use_fake_dfs(monkeypatch, fake)
    run_cli(capsys, niche, "validate", "run")
    report = niche.paths.reports / "validation.md"
    report.unlink()
    calls = len(fake.calls)
    code, out, _ = run_cli(capsys, niche, "validate", "report")
    assert code == 0 and report.exists() and len(fake.calls) == calls


def test_commands_that_need_a_run_say_so(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path)
    use_fake_dfs(monkeypatch, fake)
    for command in ("queue", "groups", "report"):
        code, _, err = run_cli(capsys, niche, "validate", command)
        assert code == 2 and "Run it first" in err


def test_promote_suggestions_adds_the_accepted_keywords(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path)
    use_fake_dfs(monkeypatch, fake)
    run_cli(capsys, niche, "validate", "run")
    path = niche.paths.decisions / "suggestions.csv"
    rows = read_csv(path)
    rows[0]["decision"] = "new"
    write_csv(path, rows, list(rows[0]))
    code, out, _ = run_cli(capsys, niche, "validate", "promote-suggestions")
    assert code == 0 and rows[0]["keyword"] in out and "validate run" in out
    code, out, _ = run_cli(capsys, niche, "validate", "promote-suggestions")
    assert code == 0 and "no accepted suggestions" in out.lower()


def test_the_validation_gate_stays_closed_while_a_decision_is_open(tmp_path, capsys, monkeypatch):
    mixed = blog_results("m", 3) + [(f"https://agency{n}.com/services/x", "خدمة") for n in range(4)] + [
        (f"https://www.youtube.com/watch?v={n}", "فيديو") for n in range(3)]
    rows = [{"keyword": "مختلطة", "type": "main", "notes": ""}]
    overview = {"مختلطة": {"search_volume": 900, "keyword_difficulty": 5, "intent": None}}
    niche, fake, _ = plan_setup(tmp_path, rows, {"مختلطة": make_serp("مختلطة", mixed)}, overview)
    use_fake_dfs(monkeypatch, fake)
    run_cli(capsys, niche, "validate", "run")

    code, _, err = run_cli(capsys, niche, "approve", "validation", "--by", "Zain")
    assert code == 2 and "not ready" in err and "مختلطة" in err

    path = niche.paths.decisions / "validation.csv"
    decided = [{**row, "decision": "not a fit"} for row in read_csv(path)]
    write_csv(path, decided, list(decided[0]))
    code, out, _ = run_cli(capsys, niche, "approve", "validation", "--by", "Zain")
    assert code == 0 and "Approved" in out
