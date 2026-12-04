import json

from covkit import write_scenario
from support import make_niche, run_cli


def test_json_output_has_the_documented_keys(tmp_path, capsys):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    code, out, _ = run_cli(capsys, niche, "status", "--json")
    data = json.loads(out)
    assert code == 0
    assert set(data) == {"niche", "pages", "gates", "briefs_waiting_approval", "calibration", "spend", "next"}
    assert data["pages"]["total"] == 7 and all(set(i) == {"action", "command", "why"} for i in data["next"])


def test_text_output_is_a_compact_summary_with_next_steps(tmp_path, capsys):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    code, out, _ = run_cli(capsys, niche, "status")
    assert code == 0 and out.startswith("Niche: quran")
    assert "Pages: 7" in out and "published 2" in out and "Gates:" in out and "Spend:" in out
    assert "Next:" in out and "1. " in out and len(out.splitlines()) < 25


def test_text_output_with_nothing_to_do(tmp_path, capsys):
    niche = make_niche(tmp_path)
    code, out, _ = run_cli(capsys, niche, "status")
    assert code == 0 and "Pages: 0" in out and "add_keywords" in out
