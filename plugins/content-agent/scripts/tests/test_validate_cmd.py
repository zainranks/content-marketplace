import json

from support import FADL, SLEEP, blog_results, make_serp, plan_setup, run_cli, use_fake_dfs, weak_example

from contentlib import calibrate, validate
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


def test_a_limited_run_says_how_many_keywords_it_kept_from_the_last_run(tmp_path, capsys, monkeypatch):
    niche, fake, _ = plan_setup(tmp_path)
    use_fake_dfs(monkeypatch, fake)
    run_cli(capsys, niche, "validate", "run")
    code, out, _ = run_cli(capsys, niche, "validate", "run", "--limit", "2")
    assert code == 0 and "Validated 2 keywords" in out and "Kept 3 keyword(s)" in out
    assert len(read_csv(niche.paths.decisions / "validation.csv")) == 5


# ---- Main-keyword candidates (spec §6.2)
SHEET_KW = "coffee machine for beginners"
SHEET_ALT = "espresso machine for beginners"
SHEET_OTHER = "best espresso machine"
SHEET_TITLES = ["Best espresso machine for beginners"] * 6 + ["Coffee machine for beginners"] * 2 + ["Top picks"] * 2
SHEET_SITES = [(f"https://site{n}.com/post", title) for n, title in enumerate(SHEET_TITLES, start=1)]
SHEET_RELATED = {"type": "related_searches", "rank_absolute": 30, "items": [SHEET_ALT]}


def candidate_setup(tmp_path, alt_volume=900, rows=None):
    rows = rows or [{"keyword": SHEET_KW, "type": "main", "notes": "", "page_ref": "Blog!2"}]
    other = [(f"https://other{n}.com/x", "Unrelated") for n in range(10)]
    serps = {SHEET_KW: make_serp(SHEET_KW, SHEET_SITES, [SHEET_RELATED]),
             SHEET_ALT: make_serp(SHEET_ALT, SHEET_SITES), SHEET_OTHER: make_serp(SHEET_OTHER, other)}
    volumes = {SHEET_KW: 300, SHEET_ALT: alt_volume, SHEET_OTHER: 50}
    overview = {k: {"search_volume": v, "keyword_difficulty": 5, "intent": None} for k, v in volumes.items()}
    niche, fake, fetcher = plan_setup(tmp_path, rows, serps, overview)
    write_csv(niche.paths.keywords_input, rows, ["keyword", "type", "notes", "page_ref"])
    return niche, fake, fetcher


def test_estimate_adds_two_serps_only_for_imported_main_rows(tmp_path):
    rows = [{"keyword": SHEET_KW, "type": "main", "notes": "", "page_ref": "Blog!2"},
            {"keyword": "secondary one", "type": "secondary", "notes": "", "page_ref": "Blog!2"},
            {"keyword": "typed by hand", "type": "main", "notes": "", "page_ref": ""}]
    niche, fake, fetcher = candidate_setup(tmp_path, rows=rows)
    count, plan = validate.estimate(niche, fetcher)
    assert count == 3 and "5 SERPs" in plan.detail and "2 SERPs for main-keyword candidates" in plan.detail
    assert plan.requests == 5 + 1 + 1  # SERPs, one overview batch, one possible Google Ads batch
    assert fake.calls == []

    hand_only = [{"keyword": "typed by hand", "type": "main", "notes": "", "page_ref": ""}]
    niche, _, fetcher = candidate_setup(tmp_path / "hand", rows=hand_only)
    assert "candidate" not in validate.estimate(niche, fetcher)[1].detail


def test_a_better_phrase_replaces_the_sheet_keyword(tmp_path):
    niche, fake, fetcher = candidate_setup(tmp_path)
    record = by_keyword(validate.run(niche, fetcher))[SHEET_KW]
    found = record["main_keyword_candidate"]
    assert found["candidate"] == SHEET_ALT and found["replace"] is True and found["shared_urls"] == 10
    assert fake.count("serp") == 3  # the keyword and its two candidates


def test_the_sheet_keyword_stays_when_the_candidate_is_weaker(tmp_path):
    niche, _, fetcher = candidate_setup(tmp_path, alt_volume=100)
    record = by_keyword(validate.run(niche, fetcher))[SHEET_KW]
    assert record["main_keyword_candidate"] is None
    assert {d["candidate"] for d in record["main_keyword_candidates_checked"]} == {SHEET_ALT, SHEET_OTHER}


def test_hand_made_rows_get_no_candidates(tmp_path):
    rows = [{"keyword": SHEET_KW, "type": "main", "notes": "", "page_ref": ""}]
    niche, fake, fetcher = candidate_setup(tmp_path, rows=rows)
    record = by_keyword(validate.run(niche, fetcher))[SHEET_KW]
    assert "main_keyword_candidate" not in record and fake.count("serp") == 1


def test_cached_candidate_serps_are_not_bought_again(tmp_path):
    niche, fake, fetcher = candidate_setup(tmp_path)
    validate.run(niche, fetcher)
    validate.run(niche, fetcher, refresh=True)
    assert fake.count("serp") == 3 + 1  # only the keyword itself was refreshed
    assert validate.estimate(niche, fetcher)[1].requests == 0


def by_keyword(state):
    return {record["keyword"]: record for record in state["records"]}


# ---- Exceptions only (spec §6.2)
def import_page(role="informational", ref="Blog!2", keyword=SHEET_KW):
    return {"page_ref": ref, "tab": "Blog", "row": 2, "main_keyword": keyword, "secondary": [], "cluster": None,
            "pillar": None, "page_role": role, "url": None, "url_kind": None, "client_doc": None,
            "references": [], "notes": None}


def write_import(niche, *pages):
    write_json(niche.paths.import_json, {"source": "sheet.xlsx", "imported_at": "2026-12-07", "pages": list(pages)})


def decision_row(niche, keyword=SHEET_KW):
    return {r["keyword"]: r for r in read_csv(niche.paths.decisions / "validation.csv")}[keyword]


def test_a_clean_imported_row_needs_no_review_and_is_prefilled(tmp_path):
    niche, _, fetcher = candidate_setup(tmp_path, alt_volume=100)
    write_import(niche, import_page(role="money"))
    validate.run(niche, fetcher)
    cells = decision_row(niche)
    assert cells["needs_review"] == "no" and cells["review_reason"] == ""
    assert cells["decision"] == cells["suggested_decision"] != ""
    report = (niche.paths.reports / "validation.md").read_text(encoding="utf-8")
    assert "مفيش استثناءات" in report and "اكتبها في خانة `keyword`" not in report


def test_a_better_main_keyword_makes_the_row_an_exception_listed_first_in_the_report(tmp_path):
    niche, _, fetcher = candidate_setup(tmp_path)
    write_import(niche, import_page(role="money"))
    validate.run(niche, fetcher)
    cells = decision_row(niche)
    assert cells["needs_review"] == "yes" and cells["review_reason"] == f"main_keyword_changed:{SHEET_ALT}"
    assert cells["decision"] == ""
    report = (niche.paths.reports / "validation.md").read_text(encoding="utf-8")
    assert report.index("استثناءات") < report.index("ملخص القرارات")
    assert "Blog!2" in report.split("ملخص القرارات")[0]
    assert "اكتبها في خانة `keyword`" in report  # how to accept the suggested main keyword


def test_an_unknown_role_and_a_role_that_the_serp_contradicts_are_exceptions(tmp_path):
    niche, _, fetcher = candidate_setup(tmp_path, alt_volume=100)
    write_import(niche, import_page(role=None))
    validate.run(niche, fetcher)
    assert decision_row(niche)["review_reason"] == "role_unknown"
    write_import(niche, import_page(role="informational"))
    validate.run(niche, fetcher)
    assert decision_row(niche)["review_reason"] == "role_vs_serp:informational/commercial"


def test_secondary_rows_follow_their_page_and_hand_made_rows_are_prefilled(tmp_path):
    rows = [{"keyword": SHEET_KW, "type": "main", "notes": "", "page_ref": "Blog!2"},
            {"keyword": SHEET_ALT, "type": "secondary", "notes": "", "page_ref": "Blog!2"},
            {"keyword": SHEET_OTHER, "type": "main", "notes": "", "page_ref": ""}]
    niche, _, fetcher = candidate_setup(tmp_path, rows=rows)
    write_import(niche, import_page(role=None))
    validate.run(niche, fetcher)
    secondary = decision_row(niche, SHEET_ALT)
    assert secondary["needs_review"] == "yes" and secondary["decision"] == ""
    assert secondary["review_reason"] == f"page_needs_review:{SHEET_KW}"
    hand = decision_row(niche, SHEET_OTHER)
    assert hand["needs_review"] == "no" and hand["review_reason"] == ""


def test_two_imported_pages_on_one_serp_name_each_other(tmp_path):
    rows = [{"keyword": SHEET_KW, "type": "main", "notes": "", "page_ref": "Blog!2"},
            {"keyword": SHEET_ALT, "type": "main", "notes": "", "page_ref": "Blog!3"}]
    niche, _, fetcher = candidate_setup(tmp_path, alt_volume=100, rows=rows)
    write_import(niche, import_page(role="money"), import_page(role="money", ref="Blog!3", keyword=SHEET_ALT))
    validate.run(niche, fetcher)
    reason = decision_row(niche)["review_reason"]
    assert f"shares_serp_with:{SHEET_ALT} (Blog!3)" in reason


def test_a_main_keyword_that_another_page_lists_as_a_secondary_is_reviewed_for_its_own_page(tmp_path):
    """An older import: Blog!2 lists SHEET_ALT as a secondary and Blog!3 has it as its main keyword."""
    rows = [{"keyword": SHEET_KW, "type": "main", "notes": "", "page_ref": "Blog!2"},
            {"keyword": SHEET_ALT, "type": "secondary", "notes": "", "page_ref": "Blog!2"},
            {"keyword": SHEET_ALT, "type": "main", "notes": "", "page_ref": "Blog!3"}]
    niche, _, fetcher = candidate_setup(tmp_path, alt_volume=100, rows=rows)
    write_import(niche, {**import_page(role="money"), "secondary": [SHEET_ALT]},
                 import_page(role="money", ref="Blog!3", keyword=SHEET_ALT))
    validate.run(niche, fetcher)
    row = decision_row(niche, SHEET_ALT)
    assert row["input_type"] == "main" and row["needs_review"] == "yes" and row["decision"] == ""
    assert "also_secondary_of:Blog!2" in row["review_reason"].split("; ")
    record = by_keyword(validate.load_state(niche))[SHEET_ALT]
    assert record["page_ref"] == "Blog!3" and "main_keyword_candidates_checked" in record
    report = (niche.paths.reports / "validation.md").read_text(encoding="utf-8")
    assert "also_secondary_of:Blog!2" in report.split("ملخص القرارات")[0]


def test_a_page_marked_at_import_as_also_a_secondary_elsewhere_is_reviewed(tmp_path):
    rows = [{"keyword": SHEET_KW, "type": "main", "notes": "", "page_ref": "Blog!2"},
            {"keyword": SHEET_ALT, "type": "main", "notes": "", "page_ref": "Blog!3"}]
    niche, _, fetcher = candidate_setup(tmp_path, alt_volume=100, rows=rows)
    marked = {**import_page(role="money", ref="Blog!3", keyword=SHEET_ALT), "also_secondary_of": ["Blog!2"]}
    write_import(niche, import_page(role="money"), marked)
    validate.run(niche, fetcher)
    assert "also_secondary_of:Blog!2" in decision_row(niche, SHEET_ALT)["review_reason"].split("; ")
    assert "also_secondary_of" not in decision_row(niche)["review_reason"]


def test_without_an_import_file_nothing_is_marked(tmp_path):
    niche, _, fetcher = candidate_setup(tmp_path)
    validate.run(niche, fetcher)
    cells = decision_row(niche)
    assert cells["needs_review"] == "" and cells["review_reason"] == "" and cells["decision"] != ""
    assert "استثناءات" not in (niche.paths.reports / "validation.md").read_text(encoding="utf-8")


def test_a_persons_decision_survives_a_rerun_of_an_exception_row(tmp_path):
    niche, _, fetcher = candidate_setup(tmp_path)
    write_import(niche, import_page())
    validate.run(niche, fetcher)
    path = niche.paths.decisions / "validation.csv"
    rows = read_csv(path)
    rows[0]["decision"] = "separate page"
    write_csv(path, rows, list(rows[0]))
    validate.run(niche, fetcher)
    assert decision_row(niche)["decision"] == "separate page"


def accept_candidate(niche):
    """What the report tells the person: write the suggested main keyword in the keyword cell."""
    path = niche.paths.decisions / "validation.csv"
    rows = read_csv(path)
    for row in rows:
        if row["keyword"] == SHEET_KW:
            row.update(keyword=SHEET_ALT, decision="keep", reviewer_notes="accept candidate", final_angle="beginner")
    write_csv(path, rows, list(rows[0]))


def assert_candidate_kept(niche):
    rows = {r["keyword"]: r for r in read_csv(niche.paths.decisions / "validation.csv")}
    assert SHEET_KW not in rows
    kept = rows[SHEET_ALT]
    assert (kept["decision"], kept["reviewer_notes"], kept["final_angle"]) == ("keep", "accept candidate", "beginner")
    assert kept["review_reason"].startswith(f"main_keyword_changed:{SHEET_ALT}")


def test_an_accepted_main_keyword_candidate_survives_every_rewrite_and_reaches_the_map(tmp_path):
    from contentlib import gates, mapimport

    niche, _, fetcher = candidate_setup(tmp_path)
    write_import(niche, {**import_page(role="money"), "pillar": "Blog", "cluster": "Coffee"})
    validate.run(niche, fetcher)
    accept_candidate(niche)
    report = (niche.paths.reports / "validation.md").read_text(encoding="utf-8")
    assert "اكتبها في خانة `keyword`" in report

    validate.rebuild(niche)  # `validate report`
    assert_candidate_kept(niche)
    validate.set_override(niche, SHEET_KW, "blog_post", None, None, "agent", "settled")  # `validate set`
    assert_candidate_kept(niche)
    validate.run(niche, fetcher)  # a re-run
    assert_candidate_kept(niche)

    gates.approve(niche.paths, "validation", by="Sara")
    assert [row["main_keyword"] for row in mapimport.rows_from_import(niche)] == [SHEET_ALT]


def test_candidate_cost_alone_trips_the_50_request_approval_gate(tmp_path, capsys, monkeypatch):
    """20 uncached rows cost 22 requests (20 SERPs + one overview batch + one Ads batch), under the default
    limit of 50; as imported main rows their candidate upper bound adds 40 SERPs, so the run must stop."""
    keywords = [f"imported keyword {n}" for n in range(20)]
    hand = [{"keyword": k, "type": "main", "notes": "", "page_ref": ""} for k in keywords]
    niche, fake, fetcher = candidate_setup(tmp_path / "hand", rows=hand)
    assert niche.thresholds.approval_request_threshold == 50
    assert validate.estimate(niche, fetcher)[1].requests == 22
    use_fake_dfs(monkeypatch, fake)
    assert run_cli(capsys, niche, "validate", "estimate", "--json")[0] == 0

    imported = [{**row, "page_ref": f"Blog!{n}"} for n, row in enumerate(hand, start=2)]
    niche, fake, fetcher = candidate_setup(tmp_path / "imported", rows=imported)
    assert validate.estimate(niche, fetcher)[1].requests == 62
    use_fake_dfs(monkeypatch, fake)
    code, _, err = run_cli(capsys, niche, "validate", "run")
    assert code == 3 and "62 requests" in err and "--approve-cost" in err and fake.calls == []
