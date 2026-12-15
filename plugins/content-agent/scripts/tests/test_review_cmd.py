import hashlib
import json

import pytest
from review_fixtures import DRAFT, PAGE_ID, make_niche, setup_page

from contentlib import factcheck
from contentlib.cli.main import main
from contentlib.store import write_json

QUOTE = "نص عام يشرح الفكرة بوضوح"


@pytest.fixture(autouse=True)
def quiet_factcheck(monkeypatch):
    monkeypatch.setattr(factcheck, "run_factcheck", lambda niche, text: [])


@pytest.fixture()
def niche(tmp_path):
    found = make_niche(tmp_path)
    setup_page(found)
    return found


def run(capsys, niche, *argv):
    code = main(["--niche", str(niche.root), *argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def write_judgments(niche, **parts):
    digest = hashlib.sha256(DRAFT.encode("utf-8")).hexdigest()
    body = {"draft_sha256": digest, "items": [], "niche_rules": {"checked": [], "violations": []},
            "information_gain": {"present": True, "evidence": QUOTE}}
    write_json(niche.paths.judgments(PAGE_ID), {**body, **parts})
    write_json(niche.paths.factcheck(PAGE_ID), {"draft_sha256": digest, "issues": []})


def test_review_run_prints_a_table_and_the_next_step(niche, capsys):
    code, out, _ = run(capsys, niche, "review", "run", PAGE_ID)
    assert code == 0
    assert "format_structure" in out and "semantic_coverage" in out and "needs_judgment" in out
    assert "review finalize" in out and "round 1" in out.lower()


def test_review_run_json_emits_the_review_dict(niche, capsys):
    code, out, _ = run(capsys, niche, "review", "run", PAGE_ID, "--json")
    data = json.loads(out)
    assert code == 0 and data["page_id"] == PAGE_ID and data["verdict"] == "pending"


def test_a_revise_verdict_still_exits_zero(niche, capsys):
    run(capsys, niche, "review", "run", PAGE_ID)
    write_judgments(niche, information_gain={"present": False, "evidence": ""})
    code, out, _ = run(capsys, niche, "review", "finalize", PAGE_ID)
    assert code == 0 and "revise" in out
    assert "information_gain" in out  # the exact list of what is missing is printed


def test_finalize_pass_json_and_by(niche, capsys):
    run(capsys, niche, "review", "run", PAGE_ID)
    write_judgments(niche)
    code, out, _ = run(capsys, niche, "review", "finalize", PAGE_ID, "--json", "--by", "dina")
    data = json.loads(out)
    assert code == 0 and data["verdict"] == "pass" and data["history"][-1]["by"] == "dina"


def test_finalize_without_judgments_is_exit_2(niche, capsys):
    run(capsys, niche, "review", "run", PAGE_ID)
    code, _, err = run(capsys, niche, "review", "finalize", PAGE_ID)
    assert code == 2 and err.startswith("ERROR:") and "judgments.json" in err


def test_finalize_without_the_fact_check_is_exit_2(niche, capsys):
    run(capsys, niche, "review", "run", PAGE_ID)
    write_judgments(niche)
    niche.paths.factcheck(PAGE_ID).unlink()
    code, _, err = run(capsys, niche, "review", "finalize", PAGE_ID)
    assert code == 2 and err.startswith("ERROR:") and "factcheck.json" in err


def test_review_run_names_both_files_the_reviewers_write(niche, capsys):
    _, out, _ = run(capsys, niche, "review", "run", PAGE_ID)
    assert f"reviews/{PAGE_ID}.judgments.json" in out and f"reviews/{PAGE_ID}.factcheck.json" in out


def test_run_without_an_approved_brief_is_exit_5(tmp_path, capsys):
    found = make_niche(tmp_path)
    setup_page(found, approve=False)
    code, _, err = run(capsys, found, "review", "run", PAGE_ID)
    assert code == 5 and "brief:" in err


def test_review_score_prints_coverage_and_supports_json(niche, capsys):
    code, out, _ = run(capsys, niche, "review", "score", PAGE_ID)
    assert code == 0 and "6/6" in out
    code, out, _ = run(capsys, niche, "review", "score", PAGE_ID, "--json")
    assert json.loads(out)["covered"] == 6


@pytest.mark.parametrize("parts", [
    {"niche_rules": {"checked": [], "violations": ["no hype"]}},
    {"language": {"issues": ["typo"]}},
    {"fact_check": {"issues": ["wrong date"]}},
    {"items": ["x"]},
])
def test_malformed_judgment_entries_give_a_clear_error_not_a_traceback(niche, capsys, parts):
    run(capsys, niche, "review", "run", PAGE_ID)
    write_judgments(niche, **parts)
    code, _, err = run(capsys, niche, "review", "finalize", PAGE_ID)
    assert code == 2 and err.startswith("ERROR:") and "judgments.json" in err and "Traceback" not in err


def test_the_passed_draft_hash_survives_a_new_review_round(niche, capsys):
    run(capsys, niche, "review", "run", PAGE_ID)
    write_judgments(niche)
    assert run(capsys, niche, "review", "finalize", PAGE_ID)[0] == 0
    passed = hashlib.sha256(DRAFT.encode("utf-8")).hexdigest()
    assert json.loads(niche.paths.review_json(PAGE_ID).read_text(encoding="utf-8"))["passed_draft_sha256"] == passed
    niche.paths.draft(PAGE_ID).write_text(DRAFT + "\nتعديل.\n", encoding="utf-8")
    run(capsys, niche, "review", "run", PAGE_ID)
    stored = json.loads(niche.paths.review_json(PAGE_ID).read_text(encoding="utf-8"))
    assert stored["verdict"] == "pending" and stored["passed_draft_sha256"] == passed


def test_review_run_names_the_scripted_failures_for_the_writer_first(tmp_path, capsys):
    niche = make_niche(tmp_path)
    setup_page(niche, draft=DRAFT.replace("[تفسير سورة الملك](page:tafsir-surah-al-mulk)", "تفسير سورة الملك"))
    _, out, _ = run(capsys, niche, "review", "run", PAGE_ID)
    assert "Scripted failures" in out and "internal_links" in out
    assert "back to the writer before the reviewer" in out


def test_review_run_with_pack_builds_the_reviewers_packs_and_prints_a_short_summary(niche, capsys):
    code, out, _ = run(capsys, niche, "review", "run", PAGE_ID, "--pack", "--json")
    data = json.loads(out)
    assert code == 0 and data["verdict"] == "pending" and data["scripted_failures"] == []
    assert set(data["packs"]) == {"reviewer", "fact-checker"}
    assert all(path.endswith(".md") for paths in data["packs"].values() for path in paths)
    assert "checks" not in data and len(out) < 2000


def test_review_run_with_pack_adds_the_writers_pack_when_scripts_failed(tmp_path, capsys):
    niche = make_niche(tmp_path)
    setup_page(niche, draft=DRAFT.replace("[تفسير سورة الملك](page:tafsir-surah-al-mulk)", "تفسير سورة الملك"))
    _, out, _ = run(capsys, niche, "review", "run", PAGE_ID, "--pack", "--json")
    data = json.loads(out)
    assert [item["id"] for item in data["scripted_failures"]] == ["internal_links"]
    assert set(data["packs"]) == {"writer", "reviewer", "fact-checker"}


def test_review_finalize_with_pack_builds_the_writers_pack_on_revise(niche, capsys):
    run(capsys, niche, "review", "run", PAGE_ID)
    write_judgments(niche, information_gain={"present": False, "evidence": ""})
    _, out, _ = run(capsys, niche, "review", "finalize", PAGE_ID, "--pack", "--json")
    data = json.loads(out)
    assert data["verdict"] == "revise" and "information_gain" in data["open_checks"]
    assert set(data["packs"]) == {"writer"}
