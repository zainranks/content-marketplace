import json

import pytest

from contentlib import gates
from contentlib.cli.main import build_parser, main
from contentlib.niche import load_niche


def run(capsys, *argv):
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def init_niche(tmp_path, capsys, name="quran"):
    folder = tmp_path / "quran-site"
    code, out, err = run(
        capsys, "niche", "init", "--dir", str(folder), "--name", name, "--domain", "https://www.example.com/",
        "--language", "ar", "--location", "2818", "--supported-types", "blog_post,hub",
        "--competitors", "mawdoo3.com,islamweb.net",
    )
    assert code == 0, err
    return folder


def test_no_command_prints_help_and_fails(capsys):
    code, out, _ = run(capsys)
    assert code == 2 and "usage" in out.lower()


def test_user_fixable_errors_become_exit_code_2_with_a_message(tmp_path, capsys):
    code, _, err = run(capsys, "--niche", str(tmp_path), "niche", "check")
    assert code == 2 and "niche.md" in err and err.startswith("ERROR:")


def test_niche_init_creates_a_loadable_niche_folder(tmp_path, capsys):
    folder = init_niche(tmp_path, capsys)
    niche = load_niche(folder)
    assert (niche.name, niche.domain, niche.location_code) == ("quran", "example.com", 2818)
    assert niche.supported_types == ("blog_post", "hub")
    assert niche.competitors == ("mawdoo3.com", "islamweb.net")
    for sub in ("decisions", "reports", "briefs", "drafts", "reviews", "serp-cache", "sources", "formats"):
        assert (folder / sub).is_dir()
    assert (folder / "keywords-input.csv").read_text(encoding="utf-8-sig").startswith("keyword,type,notes")


def test_niche_init_refuses_to_overwrite_an_existing_niche(tmp_path, capsys):
    folder = init_niche(tmp_path, capsys)
    code, _, err = run(
        capsys, "niche", "init", "--dir", str(folder), "--name", "x", "--domain", "x.com",
        "--language", "ar", "--location", "2818",
    )
    assert code == 2 and "already" in err


def test_niche_check_reports_the_loaded_configuration_as_json(tmp_path, capsys):
    folder = init_niche(tmp_path, capsys)
    code, out, _ = run(capsys, "--niche", str(folder), "niche", "check", "--json")
    data = json.loads(out)
    assert code == 0 and data["name"] == "quran" and data["thresholds"]["min_shared_urls"] == 4


def test_approve_and_gates_commands_record_a_named_approval(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(gates, "_PRECHECKS", {})  # what a gate checks first is tested with the module that owns it
    folder = init_niche(tmp_path, capsys)
    (folder / "decisions" / "gap.csv").write_text("keyword,decision\nx,add\n", encoding="utf-8")
    code, _, err = run(capsys, "--niche", str(folder), "approve", "gap", "--by", "Khaled")
    assert code == 0, err
    code, out, _ = run(capsys, "--niche", str(folder), "gates", "--json")
    gates_state = json.loads(out)
    assert gates_state["gap"]["by"] == "Khaled" and gates_state["validation"] is None


def every_parser(parser):
    yield parser
    for action in parser._actions:
        if action.__class__.__name__ == "_SubParsersAction":
            for child in action.choices.values():
                yield from every_parser(child)


def test_no_parser_accepts_an_abbreviated_option():
    """The plugin's guard reads the command line the way it is written: `--nic` must not mean `--niche`."""
    assert all(parser.allow_abbrev is False for parser in every_parser(build_parser()))


@pytest.mark.parametrize("argv", [
    ["--nic", "somewhere", "status"],
    ["validate", "run", "--approve-c"],
    ["coverage", "audit", "--recheck"],
    ["gates", "--js"],
    ["stat"],
])
def test_a_shortened_option_or_command_is_a_usage_error(argv, capsys):
    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2
    assert "content-agent" in capsys.readouterr().err
