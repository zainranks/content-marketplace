import json

from fc_support import quran_niche, write_niche

from contentlib.cli.main import main


def write_draft(niche, name, text):
    path = niche.paths.draft(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_json_output_is_the_issue_list_and_exit_is_zero(tmp_path, capsys):
    niche = quran_niche(tmp_path)
    write_draft(niche, "p1", "---\npage_id: p1\n---\n﴿كلام ملفق﴾ [الإخلاص: 1]\n")
    assert main(["--niche", str(tmp_path), "factcheck", "p1", "--json"]) == 0
    issues = json.loads(capsys.readouterr().out)
    assert [i["kind"] for i in issues] == ["misquote"]


def test_readable_output_lists_issues_and_a_summary(tmp_path, capsys):
    niche = quran_niche(tmp_path)
    write_draft(niche, "p1", "﴿قُلْ هُوَ اللَّهُ واحِدٌ﴾ [الإخلاص: 1]\n\n﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾\n")
    assert main(["--niche", str(tmp_path), "factcheck", "p1"]) == 0
    out = capsys.readouterr().out
    assert "ERROR misquote [quran]" in out
    assert "suggestion: 112:1 قل هو الله احد" in out
    assert "missing_citation" in out
    assert out.strip().splitlines()[-1] == "2 issue(s): 2 error(s), 0 warning(s)"


def test_clean_draft_prints_ok_summary(tmp_path, capsys):
    niche = quran_niche(tmp_path)
    write_draft(niche, "p1", "﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ [الإخلاص: 1]\n")
    assert main(["--niche", str(tmp_path), "factcheck", "p1"]) == 0
    assert capsys.readouterr().out.strip() == "No fact-check issues found."


def test_niche_without_fact_check_says_nothing_was_checked(tmp_path, capsys):
    niche = write_niche(tmp_path, {})
    write_draft(niche, "p1", "text")
    assert main(["--niche", str(tmp_path), "factcheck", "p1"]) == 0
    assert "fact_check is not configured" in capsys.readouterr().out


def test_missing_draft_is_a_user_error(tmp_path, capsys):
    quran_niche(tmp_path)
    assert main(["--niche", str(tmp_path), "factcheck", "nope"]) == 2
    assert "drafts/nope.md" in capsys.readouterr().err


def test_page_id_cannot_escape_the_drafts_folder(tmp_path, capsys):
    quran_niche(tmp_path)
    assert main(["--niche", str(tmp_path), "factcheck", "../niche"]) == 2
    assert "page id" in capsys.readouterr().err


def test_config_error_exits_with_code_two(tmp_path, capsys):
    corpus = {"id": "x", "file": "sources/none.txt", "quote_pattern": "(?P<text>.+)"}
    niche = write_niche(tmp_path, {"corpora": [corpus]})
    write_draft(niche, "p1", "text")
    assert main(["--niche", str(tmp_path), "factcheck", "p1"]) == 2
    assert "fact_check.corpora[0].file" in capsys.readouterr().err
