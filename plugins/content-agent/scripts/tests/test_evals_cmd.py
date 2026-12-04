from covkit import write_scenario
from support import make_niche, run_cli

from contentlib import evals
from contentlib.store import read_csv, write_csv, write_text


def niche_with_reference(tmp_path):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    write_text(niche.paths.evals / "reference" / "human-1.md", "# مقال\n\nنص بشري.\n")
    return niche


def test_blind_pack_summarises_and_points_to_the_sheet(tmp_path, capsys):
    niche = niche_with_reference(tmp_path)
    code, out, _ = run_cli(capsys, niche, "eval", "blind-pack", "--count", "1")
    assert code == 0 and "2 items" in out and "1 agent" in out and "1 human" in out
    assert "decisions/blind-eval.csv" in out and "Next:" in out and "blind-score" in out
    assert len(read_csv(niche.paths.decisions / "blind-eval.csv")) == 2


def test_blind_pack_with_nothing_exits_2(tmp_path, capsys):
    niche = make_niche(tmp_path)
    code, _, err = run_cli(capsys, niche, "eval", "blind-pack")
    assert code == 2 and "evals/reference" in err


def test_blind_score_prints_the_per_source_summary(tmp_path, capsys):
    niche = niche_with_reference(tmp_path)
    run_cli(capsys, niche, "eval", "blind-pack")
    rows = read_csv(evals.sheet_path(niche))
    for row in rows:
        row.update({"accuracy_1_5": "4", "usefulness_1_5": "4", "natural_language_1_5": "3", "would_publish": "yes"})
    write_csv(evals.sheet_path(niche), rows, evals.SHEET_COLUMNS)
    code, out, _ = run_cli(capsys, niche, "eval", "blind-score")
    assert code == 0 and "agent: 2 rated" in out and "human: 1 rated" in out and "accuracy 4" in out
    assert "gap (agent - human)" in out and "reports/blind-eval.md" in out


def test_blind_score_on_bad_ratings_exits_2_and_names_the_rows(tmp_path, capsys):
    niche = niche_with_reference(tmp_path)
    run_cli(capsys, niche, "eval", "blind-pack")
    rows = read_csv(evals.sheet_path(niche))
    rows[0].update({"accuracy_1_5": "9"})
    write_csv(evals.sheet_path(niche), rows, evals.SHEET_COLUMNS)
    code, _, err = run_cli(capsys, niche, "eval", "blind-score")
    assert code == 2 and "item-01" in err and "accuracy_1_5" in err
