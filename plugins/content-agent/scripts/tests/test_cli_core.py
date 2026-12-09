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


def test_niche_init_defaults_to_the_default_standards_and_links_on(tmp_path, capsys):
    niche = load_niche(init_niche(tmp_path, capsys))
    assert (niche.writing_standards, niche.internal_links) == ("default", True)


def test_niche_init_can_choose_seo_acuity_and_the_links_switch(tmp_path, capsys):
    folder = tmp_path / "acuity"
    code, _, err = run(
        capsys, "niche", "init", "--dir", str(folder), "--name", "a", "--domain", "a.com", "--language", "ar",
        "--location", "2682", "--writing-standards", "seo-acuity", "--internal-links", "true",
    )
    assert code == 0, err
    niche = load_niche(folder)
    assert (niche.writing_standards, niche.internal_links) == ("seo-acuity", True)
    body = (folder / "niche.md").read_text("utf-8")
    assert "sources/" in body and "CTA button placeholder" in body


def test_niche_init_seo_acuity_keeps_links_on_unless_asked(tmp_path, capsys):
    """The team's writing guide (2026-12-09) does not accept an article without internal links."""
    folder = tmp_path / "acuity"
    run(capsys, "niche", "init", "--dir", str(folder), "--name", "a", "--domain", "a.com", "--language", "ar",
        "--location", "2682", "--writing-standards", "seo-acuity")
    assert load_niche(folder).internal_links is True
    off = tmp_path / "off"
    run(capsys, "niche", "init", "--dir", str(off), "--name", "a", "--domain", "a.com", "--language", "ar",
        "--location", "2682", "--writing-standards", "seo-acuity", "--internal-links", "false")
    assert load_niche(off).internal_links is False


def test_niche_check_shows_the_writing_standards_and_internal_links(tmp_path, capsys):
    folder = tmp_path / "acuity"
    run(capsys, "niche", "init", "--dir", str(folder), "--name", "a", "--domain", "a.com", "--language", "ar",
        "--location", "2682", "--writing-standards", "seo-acuity")
    _, out, _ = run(capsys, "--niche", str(folder), "niche", "check")
    assert "Writing standards: seo-acuity" in out and "Internal links: on" in out
    _, out, _ = run(capsys, "--niche", str(folder), "niche", "check", "--json")
    data = json.loads(out)
    assert data["writing_standards"] == "seo-acuity" and data["internal_links"] is True


def test_niche_check_shows_default_standards_with_links_on(tmp_path, capsys):
    folder = init_niche(tmp_path, capsys)
    _, out, _ = run(capsys, "--niche", str(folder), "niche", "check")
    assert "Writing standards: default" in out and "Internal links: on" in out


def test_approve_and_gates_commands_record_a_named_approval(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(gates, "_PRECHECKS", {})  # what a gate checks first is tested with the module that owns it
    folder = init_niche(tmp_path, capsys)
    (folder / "decisions" / "gap.csv").write_text("keyword,decision\nx,add\n", encoding="utf-8")
    code, _, err = run(capsys, "--niche", str(folder), "approve", "gap", "--by", "Sam")
    assert code == 0, err
    code, out, _ = run(capsys, "--niche", str(folder), "gates", "--json")
    gates_state = json.loads(out)
    assert gates_state["gap"]["by"] == "Sam" and gates_state["validation"] is None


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


def test_niche_check_warns_about_an_unknown_top_level_key_and_names_the_closest(tmp_path, capsys):
    folder = init_niche(tmp_path, capsys)
    path = folder / "niche.md"
    path.write_text(path.read_text(encoding="utf-8").replace("competitors:", "competitorz:", 1), encoding="utf-8")
    code, out, _ = run(capsys, "--niche", str(folder), "niche", "check")
    assert code == 0 and "niche.md is valid" in out
    assert "Warning: unknown key 'competitorz' in niche.md (closest known key: 'competitors')" in out
    _, out, _ = run(capsys, "--niche", str(folder), "niche", "check", "--json")
    assert json.loads(out)["warnings"] == [
        "unknown key 'competitorz' in niche.md (closest known key: 'competitors')"]


def test_niche_check_has_no_warning_for_a_clean_niche(tmp_path, capsys):
    folder = init_niche(tmp_path, capsys)
    _, out, _ = run(capsys, "--niche", str(folder), "niche", "check")
    assert "Warning" not in out
