import json

from covkit import FADL_KEYWORD, HUB_KEYWORD, SERVICE_RESULTS, TAFSIR_KEYWORD, write_scenario
from support import FakeDfs, blog_results, make_niche, make_serp, run_cli, use_fake_dfs

from contentlib import mapio
from contentlib.store import read_json, today_iso


def serps():
    return {
        HUB_KEYWORD: make_serp(HUB_KEYWORD, blog_results("hub")),
        FADL_KEYWORD: make_serp(FADL_KEYWORD, SERVICE_RESULTS),
        TAFSIR_KEYWORD: make_serp(TAFSIR_KEYWORD, SERVICE_RESULTS),
    }


def test_audit_writes_report_and_json_without_paying(tmp_path, capsys, monkeypatch):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    fake = FakeDfs(serps=serps())
    use_fake_dfs(monkeypatch, fake)
    code, out, _ = run_cli(capsys, niche, "coverage", "audit")
    assert code == 0 and fake.calls == []
    assert "reports/coverage.md" in out and "--recheck-serp" in out and "3 pages" in out
    report = (niche.paths.reports / "coverage.md").read_text(encoding="utf-8")
    assert "## التغطية لكل Pillar" in report and "ghost" in report and "Intent Shift" in report
    audit = read_json(niche.paths.runs / "coverage" / "audit.json")
    assert audit["summary"]["broken_links"] == 1 and audit["intent_shift"]["checked"] is False


def test_audit_says_the_link_check_is_off_when_internal_links_are_off(tmp_path, capsys):
    niche = make_niche(tmp_path, internal_links=False)
    write_scenario(niche)
    code, out, _ = run_cli(capsys, niche, "coverage", "audit")
    assert code == 0 and "Internal links: off for this niche" in out and "orphan" not in out


def test_audit_says_when_no_page_is_due(tmp_path, capsys):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    data = mapio.load_map(niche.paths.topical_map)
    for page_id in ("mulk-hub", "fadl", "tafsir"):
        found = mapio.find_page(data, page_id)
        data = mapio.update_page(data, page_id, {"classification": {**found["classification"],
                                                                    "classified_at": today_iso()}})
    mapio.save_map(niche.paths.topical_map, data)
    code, out, _ = run_cli(capsys, niche, "coverage", "audit")
    assert code == 0 and "no page is due" in out and "--recheck-serp" not in out


def test_one_page_due_is_said_in_the_singular(tmp_path, capsys):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    data = mapio.load_map(niche.paths.topical_map)
    for page_id in ("mulk-hub", "fadl"):
        found = mapio.find_page(data, page_id)
        data = mapio.update_page(data, page_id, {"classification": {**found["classification"],
                                                                    "classified_at": today_iso()}})
    mapio.save_map(niche.paths.topical_map, data)
    _, out, _ = run_cli(capsys, niche, "coverage", "audit")
    assert "1 page is due" in out


def test_json_flag_prints_the_audit(tmp_path, capsys):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    code, out, _ = run_cli(capsys, niche, "coverage", "audit", "--json")
    assert code == 0 and json.loads(out)["coverage"]["overall"]["total"] == 7


def test_recheck_moves_a_shifted_published_page_and_says_so(tmp_path, capsys, monkeypatch):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    use_fake_dfs(monkeypatch, FakeDfs(serps=serps()))
    code, out, _ = run_cli(capsys, niche, "coverage", "audit", "--recheck-serp")
    assert code == 0 and "needs_rewrite" in out and "Next:" in out
    assert mapio.find_page(mapio.load_map(niche.paths.topical_map), "fadl")["status"] == "needs_rewrite"
    assert "blog_post/guide" in (niche.paths.reports / "coverage.md").read_text(encoding="utf-8")
    assert niche.paths.spend.exists()


def test_recheck_over_the_threshold_exits_3_without_calls(tmp_path, capsys, monkeypatch):
    niche = make_niche(tmp_path, thresholds={"approval_request_threshold": 1})
    write_scenario(niche)
    fake = FakeDfs(serps=serps())
    use_fake_dfs(monkeypatch, fake)
    code, _, err = run_cli(capsys, niche, "coverage", "audit", "--recheck-serp")
    assert code == 3 and "--approve-cost" in err and fake.calls == []
    code, _, _ = run_cli(capsys, niche, "coverage", "audit", "--recheck-serp", "--approve-cost")
    assert code == 0 and fake.count("serp") == 3


def test_missing_map_exits_2(tmp_path, capsys):
    niche = make_niche(tmp_path)
    code, _, err = run_cli(capsys, niche, "coverage", "audit")
    assert code == 2 and "topical-map.json" in err


def test_keep_puts_a_moved_page_back_and_says_so(tmp_path, capsys, monkeypatch):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    use_fake_dfs(monkeypatch, FakeDfs(serps=serps()))
    code, out, _ = run_cli(capsys, niche, "coverage", "audit", "--recheck-serp")
    assert code == 0 and "coverage keep" in out  # the audit says how a person answers a finding

    code, out, _ = run_cli(capsys, niche, "coverage", "keep", "fadl", "--by", "Sara", "--note", "stays a guide")

    assert code == 0 and "fadl" in out and "published" in out
    assert mapio.find_page(mapio.load_map(niche.paths.topical_map), "fadl")["status"] == "published"
    code, _, err = run_cli(capsys, niche, "coverage", "keep", "fadl", "--by", "Sara")
    assert code == 2 and "Nothing to decide" in err
