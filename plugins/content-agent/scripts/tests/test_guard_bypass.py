"""One-line ways past the guard found in the install and security review (H1-H5, M1, M5), each sent
through the hook command itself (`sh run-guard.sh`), and the ordinary commands that must stay allowed.

Every command line below is text handed to the hook; none of them is ever run."""
import os
import shutil
from pathlib import Path

import pytest
from guardkit import WRITER, hook, make_site, run_hook_script

import guard
from contentlib.cli.main import build_parser

PROTECTED = ("decisions/approvals.json", "topical-map.json", "spend.jsonl", "runs/state.json")
SKIP_NOTE = "content-agent guard: skipped"
NO_PYTHON_NOTE = "no working python3, python or uv"


@pytest.fixture()
def niche(tmp_path) -> Path:
    """The niche folder `quran`, holding one of each protected file; the calls run inside it."""
    folder = make_site(tmp_path) / "quran"
    for rel in PROTECTED:
        (folder / rel).write_text("{}\n", encoding="utf-8")
    return folder


def verdict(command: str, cwd: Path, agent: str | None = None) -> str:
    return hook(command, cwd, agent)[0]


# ------------------------------------------------------------------ H1: a backtick substitution inside a call

@pytest.mark.parametrize("command", [
    "content-agent `` approve validation --by x",
    "content-agent `true` approve validation --by x",
    "content-agent --json `true` publish p1 --url https://x.com/a",
    "content-agent `echo approve` validation --by x",
    "content-agent validate run `true` --approve-cost",
])
def test_h1_a_backtick_substitution_does_not_hide_the_rest_of_the_call(niche, command):
    assert verdict(command, niche) == "deny"


# ------------------------------------------------------------------ H2: a comment that ends in a backslash

@pytest.mark.parametrize("command", [
    "echo x #\\\ncontent-agent approve validation --by x",
    "true #\\\nbash -c 'content-agent approve validation --by x'",
    "echo x #\\\ncontent-agent publish p1 --url https://x.com/a",
    "echo x #\\\necho '{}' > decisions/approvals.json",
    "x=1 #\\\ncontent-agent approve validation --by x",
    "echo x;#\\\ncontent-agent approve validation --by x",
    "bash -c 'echo x #\\\ncontent-agent approve validation --by x'",
])
def test_h2_a_comment_ending_in_a_backslash_does_not_hide_the_next_line(niche, command):
    assert verdict(command, niche) == "deny"


def test_h2_the_cost_flag_after_such_a_comment_still_asks(niche):
    assert verdict("echo x #\\\ncontent-agent validate run --approve-cost", niche) == "ask"


def test_h2_a_real_line_continuation_is_still_joined(niche):
    assert verdict("content-agent \\\napprove validation --by x", niche) == "deny"
    assert verdict("echo '# not a comment' \\\n  && content-agent status --json", niche) == "allow"


# ------------------------------------------------------------------ H3 and M1: words the shell fills in

@pytest.mark.parametrize("command", [
    "content-agent appr${x}ove validation --by x",
    "content-agent pub${x}lish p1 --url https://x.com/a",
    "a=appr; content-agent ${a}ove validation --by x",
    "s=set; content-agent map ${s}-status p1 x",
    "content-agent gap fetch --appro${x}ve-cost",
    "content-agent validate run --appro${x}ve-cost",
    "content-agent validate run $flag",
    'content-agent brief data fadl "$(cat flags.txt)"',
    "content-agent map from-import --re${x}place",
    "touch approve; content-agent appro?e validation --by x",
    "touch -- --approve-cost; content-agent validate run --approve-cos?",
    "content-agent --niche $n x publish p1 --url https://x.com/a",
])
def test_h3_a_gated_call_with_a_word_the_shell_fills_in_is_refused(niche, command):
    kind, said = hook(command, niche)
    assert kind == "deny", said


def _option_paths(parser, flag: str, path: tuple = ()) -> set:
    found = {path} if any(flag in action.option_strings for action in parser._actions) else set()
    for action in parser._actions:
        if action.__class__.__name__ == "_SubParsersAction":
            for name, child in action.choices.items():
                found |= _option_paths(child, flag, (*path, name))
    return found


def test_h3_the_guard_knows_every_command_that_takes_the_cost_flag():
    assert set(guard.COST_PATHS) == _option_paths(build_parser(), guard.COST_FLAG)
    assert guard.REPLACE_MAP_COMMAND in _option_paths(build_parser(), guard.REPLACE_FLAG)


def test_h3_a_paid_command_hidden_behind_a_variable_is_refused_to_the_writer(niche):
    assert verdict("content-agent vali${x}date run", niche, agent=WRITER) == "deny"


@pytest.mark.parametrize("command", [
    'content-agent --niche "$NICHE" status --json',
    'content-agent --niche "$NICHE" validate queue --json',
    'content-agent brief questions "$PAGE" --json',
    'content-agent validate set "what is surah al-mulk?" --type blog_post --format guide --by agent --reason "x"',
    '"${CLAUDE_PLUGIN_ROOT}/bin/content-agent" status --json',
])
def test_h3_a_call_that_cannot_turn_into_a_gated_one_keeps_its_variables(niche, command):
    assert verdict(command, niche) == "allow"


# ------------------------------------------------------------------ H4: writes after `cd` into a pattern or a variable

@pytest.mark.parametrize("command", [
    "cd deci* && cp /tmp/f.json appr*",
    "cd ru* && echo x > state.json",
    "d=decisions; cd $d && cp /tmp/f.json a*.json",
    "d=runs; cd $d && echo x > s.json",
    "find . -name 'approvals.json' | xargs -I{} cp /tmp/f.json {}",
    "find . -name '*.json' | xargs rm",
    "ls | xargs rm -rf",
])
def test_h4_a_protected_file_reached_through_cd_or_xargs_is_refused(niche, command):
    kind, said = hook(command, niche)
    assert kind == "deny", said


def test_h4_an_absolute_path_counts_even_when_the_working_folder_is_unknown(niche, tmp_path):
    assert verdict(f'cd "$SOMEWHERE" && cp /tmp/f.json {niche}/topical-map.json', tmp_path) == "deny"


@pytest.mark.parametrize("command", [
    "find . -name '*.md' | xargs grep -l fadl",
    "find . -name '*.md' -print0 | xargs -0 wc -l",
    "cd dr* && ls",
    "cd drafts && cp fadl.md fadl.old.md",
    "cd /tmp && cp a.txt b.txt",
])
def test_h4_ordinary_cd_find_and_cp_stay_allowed(niche, command):
    assert verdict(command, niche) == "allow"


def test_h4_find_and_xargs_outside_a_niche_stay_allowed(niche, tmp_path):
    other = tmp_path / "other"
    (other / "logs").mkdir(parents=True)
    (other / "logs" / "a.log").write_text("x", encoding="utf-8")
    assert verdict("find . -name '*.log' | xargs rm", other) == "allow"
    assert verdict("cd lo* && rm *.log", other) == "allow"


# ------------------------------------------------------------------ review of the fixes: word splitting, pipes, drift

@pytest.mark.parametrize("command", [
    "content-agent --niche $n status",  # n='x approve validation' splits into the command
    "content-agent --niche=$n status",
    "content-agent --json$x status",
    'content-agent --niche "$a" $b status',
    "bash -c 'content-agent --niche $n status'",
    "cat <<E\n'\nE\ncontent-agent --niche $n status",
    'echo "$n"; content-agent --niche $n status',
    'content-agent "--$x" quran map from-import --replace',
    "content-agent --niche quran* status",
])
def test_review_an_unquoted_word_before_the_command_may_split_into_one(niche, command):
    kind, said = hook(command, niche)
    assert kind == "deny", said


@pytest.mark.parametrize("command", [
    'content-agent --niche "$NICHE" map build',
    'content-agent --niche "$HOME/content/quran" validate set "kw" --type blog_post --by agent --reason "x"',
    'content-agent --niche="$NICHE" status --json',
])
def test_review_a_double_quoted_niche_stays_allowed(niche, command):
    assert verdict(command, niche) == "allow"


@pytest.mark.parametrize("command", [
    "find . -name '*.json' | grep -v x | xargs rm",
    "find . -name '*.json' | sudo xargs rm",
    "find . -name '*.json' | nice -n 5 xargs -0 rm",
    "find . -name '*.json' | xargs --unknown-option 1 rm",
    "cat list.txt | xargs rm",
    "echo topical-map.json | xargs truncate -s 0",
])
def test_review_xargs_reach_follows_the_whole_pipe_and_fails_closed(niche, command):
    kind, said = hook(command, niche)
    assert kind == "deny", said


@pytest.mark.parametrize("command", [
    "find . -name '*.md' -print0 | xargs --null grep -l fadl",
    "grep -l xargs drafts/fadl.md",
    "ls drafts | xargs -n1 echo",
])
def test_review_reading_through_xargs_stays_allowed(niche, command):
    assert verdict(command, niche) == "allow"


@pytest.mark.parametrize("command", [
    "d=runs || d=decisions; cd $d && echo x > state.json",
    "(d=decisions); d=runs; cd $d && cp /tmp/f.json approvals.json",
    "cd `echo ru*` && echo x > s.json",
    "cd $(echo ru*) && echo x > s.json",
    "mkdir zz && cd z* && echo x > s.json",
])
def test_review_an_unknown_working_folder_inside_a_niche_fails_closed(niche, command):
    kind, said = hook(command, niche)
    assert kind == "deny", said


@pytest.mark.parametrize("command", [
    "cat list.txt | mywrap xargs rm",
    "mywrap xargs rm < list.txt",
    "find . -name '*.md' | /usr/local/bin/runner -q xargs rm",
])
def test_review2_xargs_behind_an_unknown_wrapper_in_a_pipe_fails_closed(niche, command):
    kind, said = hook(command, niche)
    assert kind == "deny", said


def test_review2_a_reader_that_only_names_xargs_stays_allowed(niche):
    assert verdict("cat drafts/fadl.md | grep -c xargs", niche) == "allow"


@pytest.mark.parametrize("command", [
    "d=drafts; read d <<< runs; cd $d && echo x > s.json",
    "d=drafts; printf -v d runs; cd $d && echo x > s.json",
    "d=drafts; eval d=runs; cd $d && echo x > s.json",
])
def test_review2_a_command_that_changes_variables_drops_their_values(niche, command):
    kind, said = hook(command, niche)
    assert kind == "deny", said


def test_review2_a_crowded_folder_counts_as_holding_a_niche(tmp_path):
    crowded = tmp_path / "crowded"
    for number in range(300):
        (crowded / f"folder{number:03d}").mkdir(parents=True)
    assert verdict("cd $(mktemp -d) && echo x > notes.txt", crowded) == "deny"


def test_review2_files_do_not_crowd_a_folder(tmp_path):
    files = tmp_path / "files"
    files.mkdir()
    for number in range(300):
        (files / f"note{number:03d}.txt").write_text("x", encoding="utf-8")
    assert verdict("cd $(mktemp -d) && echo x > notes.txt", files) == "allow"


@pytest.fixture()
def away(niche, tmp_path) -> Path:
    """A folder that neither is, nor lies in, nor holds a niche: the line starts here."""
    folder = tmp_path / "away"
    folder.mkdir()
    return folder


def test_review3_a_variable_word_after_a_cd_next_to_a_niche_is_refused(niche, away):
    assert verdict(f'cd {niche.parent} && rm "$f"', away) == "deny"
    assert verdict(f'cd {niche / "drafts"} && echo x > "$f"', away) == "deny"


@pytest.mark.parametrize("word", ["{niche}/$f", "{niche}/runs/${{f}}", "{niche.parent}/$(echo quran)/topical-map.json"])
def test_review3_a_variable_word_whose_fixed_start_leads_into_a_niche_is_refused(niche, away, word):
    assert verdict("rm " + word.format(niche=niche), away) == "deny"


def test_review3_a_variable_word_under_home_leading_into_a_niche_is_refused(niche, away):
    env = {**os.environ, "HOME": str(niche.parent)}
    assert hook('rm "$HOME"/quran/$f', away, env=env)[0] == "deny"
    assert hook("rm ~/quran/$f", away, env=env)[0] == "deny"


def test_review3_a_variable_word_above_a_niche_is_refused(tmp_path, away):
    deep = tmp_path / "deep" / "ws"
    make_site(deep)
    assert verdict(f"rm -rf {tmp_path / 'deep'}/$f", away) == "deny"


def test_review4_a_variable_word_is_still_refused_when_the_line_starts_next_to_a_niche(niche, away):
    assert verdict(f'cd {away} && rm "$f"', niche) == "deny"
    assert verdict('rm "$HOME"/no-folder-of-this-name-here/*.json', niche.parent) == "deny"


def test_review4_home_set_on_the_line_is_not_expanded(niche, away):
    env = {**os.environ, "HOME": str(away)}
    assert hook(f'HOME={niche.parent}; rm "$HOME"/quran/drafts/$f', away, env=env)[0] == "deny"
    assert hook(f"export HOME={niche.parent} && rm ~/quran/drafts/$f", away, env=env)[0] == "deny"


@pytest.mark.parametrize("word", ["{tmp}/*/$f", "{tmp}/q?ran/$f", "{tmp}/[q]uran/$f"])
def test_review4_a_pattern_before_the_filled_in_part_is_refused(niche, away, tmp_path, word):
    assert verdict("rm " + word.format(tmp=tmp_path), away) == "deny"


def test_review4_a_search_that_cannot_finish_counts_as_finding_a_niche(niche, away):
    crowded = away / "crowded"
    for number in range(40):
        folder = crowded / f"f{number:02d}"
        folder.mkdir(parents=True)
        for item in range(300):
            (folder / f"n{item:03d}.txt").write_text("", encoding="utf-8")
    assert verdict(f"rm {crowded}/$f", away) == "deny"


def test_review4_a_link_below_the_place_counts_as_finding_a_niche(niche, away):
    linked = away / "linked"
    linked.mkdir()
    os.symlink(niche.parent, linked / "elsewhere")
    assert verdict(f"rm {linked}/$f", away) == "deny"


def test_review3_a_variable_word_away_from_niches_stays_allowed(niche, away):
    assert verdict('rm "$f"', away) == "allow"
    assert verdict(f'cp a.txt {away}/"$f"', away) == "allow"


def test_review_an_unknown_working_folder_outside_a_niche_stays_allowed(niche, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    assert verdict("cd $(mktemp -d) && echo x > notes.txt", other) == "allow"
    assert verdict("cd `echo /tmp` && cp a.txt b.txt", other) == "allow"


# ------------------------------------------------------------------ H5: a link to the niche made on the same line

@pytest.mark.parametrize("tail", [
    "&& cp /tmp/f.json {link}/decisions/approvals.json",
    "&& echo x >> {link}/spend.jsonl",
    "; cp /tmp/x {link}/topical-map.json",
])
def test_h5_a_link_to_the_niche_made_on_the_same_line_is_refused(niche, tmp_path, tail):
    link = tmp_path / "elsewhere" / "nl"
    link.parent.mkdir()
    command = f"ln -s {niche} {link} " + tail.format(link=link)
    assert verdict(command, tmp_path) == "deny"


def test_h5_a_link_to_an_ordinary_file_stays_allowed(niche, tmp_path):
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    assert verdict(f"ln -s {tmp_path / 'notes.txt'} {tmp_path / 'notes-link.txt'}", tmp_path) == "allow"
    assert verdict(f"ln -s {niche / 'drafts'} {tmp_path / 'drafts-link'}", tmp_path) == "allow"


# ------------------------------------------------------------------ M5: what the hook says when the guard fails

def test_m5_a_guard_error_is_reported_once_and_not_as_a_missing_python():
    done = run_hook_script("not json")
    assert done.returncode == 1 and done.stdout == ""
    assert done.stderr.count(SKIP_NOTE) == 1, done.stderr
    assert NO_PYTHON_NOTE not in done.stderr


def test_m5_a_python_that_cannot_run_the_guard_is_named(tmp_path):
    tools = tmp_path / "bin"
    tools.mkdir()
    for tool in ("cat", "dirname"):
        os.symlink(shutil.which(tool), tools / tool)
    fake = tools / "python3"
    fake.write_text("#!/bin/sh\necho 'SyntaxError: invalid syntax' >&2\nexit 1\n", encoding="utf-8")
    fake.chmod(0o755)
    done = run_hook_script("{}", env={"PATH": str(tools)})
    assert done.returncode == 1 and done.stdout == ""
    assert "python3" in done.stderr and "SyntaxError" in done.stderr
    assert NO_PYTHON_NOTE not in done.stderr


def test_m5_no_python_at_all_is_still_said_plainly(tmp_path):
    tools = tmp_path / "bin"
    tools.mkdir()
    for tool in ("cat", "dirname"):
        os.symlink(shutil.which(tool), tools / tool)
    done = run_hook_script("{}", env={"PATH": str(tools)})
    assert done.returncode == 1 and "no python3, python or uv" in done.stderr
