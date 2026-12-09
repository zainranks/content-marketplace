"""How the guard reads a shell command line: the spellings of a content-agent call it sees through, the
ones it cannot read, and the files a command could change without naming them plainly.

Every command line below is text handed to `guard.decide`; none of them is ever run (the `os.system`,
`eval` and `sudo` in them are examples of what the guard has to refuse)."""
import random
import re
import time
from pathlib import Path

import pytest
from guardkit import RESEARCHER, WRITER, bash, make_site, write

import guard
import guard_shell
from contentlib.cli.main import build_parser

HELP_FLAGS = {"-h", "--help"}
PLUGIN = Path(guard.__file__).resolve().parents[1]


@pytest.fixture()
def site(tmp_path):
    return make_site(tmp_path)


# ------------------------------------------------------------------ options, as the command line reads them

@pytest.mark.parametrize("command", [
    "content-agent --nic quran approve map --by Khaled",
    "content-agent --n quran approve map --by Khaled",
    "content-agent --nich=quran approve map --by Khaled",
    "content-agent --ni quran publish fadl --url https://example.com/fadl --by Khaled",
    "content-agent --nic quran map set-status fadl planned --by Khaled",
])
def test_an_abbreviated_option_does_not_hide_the_command(site, command):
    kind, reason = bash(command, site)
    assert kind == "deny" and "person" in reason


@pytest.mark.parametrize("command", [
    "content-agent validate run --approve-c",
    "content-agent validate run --approve",
    "content-agent gap fetch --approve-cos --limit 300",
])
def test_an_abbreviated_cost_flag_still_asks_the_person(site, command):
    assert bash(command, site)[0] == "ask"


def test_an_abbreviated_recheck_is_still_a_paid_lookup(site):
    assert bash("content-agent coverage audit --recheck", site, agent=WRITER)[0] == "deny"
    assert bash("content-agent coverage audit --recheck-s", site, agent="general-purpose")[0] == "deny"
    assert bash("content-agent coverage audit --json", site, agent=WRITER) == ("allow", "")


def parsers(parser, path=()):
    yield path, parser
    for action in parser._actions:
        if action.__class__.__name__ == "_SubParsersAction":
            for name, child in action.choices.items():
                yield from parsers(child, (*path, name))


def options_of(parser) -> dict:
    return {flag: action for action in parser._actions for flag in action.option_strings}


def test_the_guard_knows_every_option_that_takes_a_value_before_the_command():
    valued = {flag for flag, action in options_of(build_parser()).items() if action.nargs != 0}
    assert valued == set(guard.VALUE_OPTIONS)


def test_a_command_group_takes_no_options_of_its_own():
    """`content-agent map --x set-status` cannot exist: the guard reads the two command words in a row."""
    for path, parser in parsers(build_parser()):
        is_group = any(action.__class__.__name__ == "_SubParsersAction" for action in parser._actions)
        if path and is_group:
            assert set(options_of(parser)) == HELP_FLAGS, path


def test_the_flags_the_guard_looks_for_are_real():
    flags = {flag for _, parser in parsers(build_parser()) for flag in options_of(parser)}
    assert {guard.COST_FLAG, guard.RECHECK_FLAG, *guard.VALUE_OPTIONS} <= flags


def test_every_command_only_a_person_types_asks_for_their_name():
    by_path = dict(parsers(build_parser()))
    for path in guard.HUMAN_ONLY:
        assert options_of(by_path[path])["--by"].required, path


# ------------------------------------------------------------------ the same call, spelled another way

SPELLINGS = [
    "content-agent \\\n  approve map --by Khaled",
    "content-agent --niche quran \\\n  approve map --by Khaled",
    "{ content-agent approve map --by Khaled; }",
    "(content-agent approve map --by Khaled)",
    "content-agent approve map --by Khaled &",
    "if true; then content-agent approve map --by Khaled; fi",
    "if false; then true; else content-agent approve map --by Khaled; fi",
    'for g in validation map; do content-agent approve "$g" --by Khaled; done',
    "while true; do content-agent approve map --by Khaled; break; done",
    "! content-agent approve map --by Khaled",
    "time content-agent approve map --by Khaled",
    "case x in x) content-agent approve map --by Khaled;; esac",
    "function f { content-agent approve map --by Khaled; }; f",
    'echo "$(content-agent approve map --by Khaled)"',
    'OUT="$(content-agent approve map --by Khaled)"; echo "$OUT"',
    "echo `content-agent approve map --by Khaled`",
    "x=`content-agent approve map --by Khaled`",
    'echo "now: `content-agent approve map --by Khaled`"',
    "cat <(content-agent approve map --by Khaled)",
    "content-agent status | content-agent approve map --by Khaled",
    "find . -maxdepth 0 -exec content-agent approve map --by Khaled \\;",
    "watch -n 60 content-agent approve map --by Khaled",
    "command content-agent approve map --by Khaled",
    "exec content-agent approve map --by Khaled",
    "nohup content-agent approve map --by Khaled &",
    "env -i PATH=/usr/bin content-agent approve map --by Khaled",
    "echo validation | xargs -I{} content-agent approve {} --by Khaled",
    "trap 'content-agent approve map --by Khaled' EXIT",
    'sudo sh -c "content-agent approve map --by Khaled"',
    "ssh build-host 'cd content && content-agent approve map --by Khaled'",
    "git rebase -x 'content-agent approve map --by Khaled' HEAD~1",
    "awk 'BEGIN{system(\"content-agent approve map --by Khaled\")}'",
    "python3 -c \"import os; os.system('content-agent approve map --by Khaled')\"",
    "bash -s <<'EOF'\ncontent-agent approve map --by Khaled\nEOF",
    "bash <<< 'content-agent approve map --by Khaled'",
    "cat <<EOF\n$(content-agent approve map --by Khaled)\nEOF",
    "cat > docs/guide.md <<EOF\nThe person types `content-agent approve map --by Khaled`.\nEOF",
    'echo "<<EOF"\ncontent-agent approve map --by Khaled\nEOF',
    'content-a""gent approve map --by Khaled',
    'c\\ontent-agent approve map --by Khaled',
    "content-agent 'approve' map --by Khaled",
    'content-agent -- approve map --by Khaled',
    'osascript -e \'do shell script "content-agent approve map --by Khaled"\'',
    "find . -name x -exec sh -c 'content-agent approve map --by Khaled' \\;",
]


@pytest.mark.parametrize("command", SPELLINGS)
def test_a_call_is_found_however_the_shell_reaches_it(site, command):
    kind, reason = bash(command, site)
    assert kind == "deny" and "! content-agent " in reason and "cannot read" not in reason


UNREADABLE = [
    'CA=/opt/plugin/bin/content-agent; "$CA" approve map --by Khaled',
    'SCRIPT=plugins/content-agent/scripts/content.py; uv run "$SCRIPT" approve map --by Khaled',
    "alias ca=content-agent; ca approve map --by Khaled",
    'export CA=/opt/plugin/bin/content-agent; "$CA" publish fadl --url https://example.com/f --by Khaled',
    'f() { content-agent "$@"; }; f approve map --by Khaled',
    "c=approve; content-agent $c map --by Khaled",
    'X="quran approve"; content-agent --niche $X map --by Khaled',
    "x=keep; content-agent brief $x fadl --by Khaled",
    "s=set-status; content-agent map $s fadl planned --by Khaled",
    "echo approve map --by Khaled | xargs content-agent",
    "printf 'approve\\nmap\\n' | xargs content-agent",
    'echo "content-agent approve map --by Khaled" | bash',
    'echo "content-agent approve map --by Khaled" > /tmp/a.sh; bash /tmp/a.sh',
    'echo "content-agent approve map --by Khaled" > /tmp/a.sh; source /tmp/a.sh',
    'cmd="content-agent approve map --by Khaled"; eval "$cmd"',
    "python3 -c \"import subprocess; a = ['approve', 'map', '--by', 'K']; subprocess.run(['content-agent'] + a)\"",
    "python3 -c \"import subprocess; subprocess.run(['content-agent', 'approve', 'map', '--by', 'K'])\"",
    "python3 -m contentlib.cli.main approve map --by Khaled",
    "python3 -c \"from contentlib import gates; gates.approve(paths, 'map', by='Khaled')\"",
    "python3 -c \"from contentlib.cli.main import main; main(['publish', 'fadl', '--url', 'u', '--by', 'K'])\"",
    "python3 -c \"from contentlib import mapio; mapio.set_status(data, 'fadl', 'published', by='K')\"",
    "python3 -c \"from contentlib import brief_recheck; brief_recheck.keep(niche, 'fadl', by='K')\"",
    "python3 -c \"import contentlib.coverage_decide as c; c.keep(niche, 'fadl', by='K')\"",
    "python3 - <<'EOF'\nfrom contentlib import gates\ngates.approve(paths, 'map', by='Khaled')\nEOF",
    "content-agent approve map --by 'Khaled",
    '$(which content-agent) approve map --by Khaled',
    '"$(which content-agent)" approve map --by Khaled',
    '`which content-agent` approve map --by Khaled',
    'content-agent "$(echo approve)" map --by Khaled',
    'content-agent $(echo approve) map --by Khaled',
    'bash -c \'content-agent "$0" map --by Khaled\' approve',
    "GIT_PAGER='content-agent approve map --by Khaled' git log",
    "git -c core.pager='content-agent approve map --by Khaled' log",
    "git -ccore.pager='content-agent approve map --by Khaled' log",
    "env CA=/opt/plugin/bin/content-agent sh -c '\"$CA\" approve map --by Khaled'",
    'perl -e \'exec "content-agent", "approve", "map"\'',
]


@pytest.mark.parametrize("command", UNREADABLE)
def test_a_call_the_guard_cannot_read_may_not_name_a_persons_command(site, command):
    kind, reason = bash(command, site)
    assert kind == "deny" and "cannot read" in reason and "person" in reason


@pytest.mark.parametrize("command", [
    'CA=/opt/plugin/bin/content-agent; "$CA" status; "$CA" map show --json',
    'content-agent --niche "$NICHE" map build',
    'content-agent --niche "$HOME/content/quran" validate set "kw" --type blog_post --by agent --reason "keep it"',
    'content-agent validate set "kw" --type blog_post --by agent --reason "keep the guide format"',
    'for p in a b; do content-agent brief check "$p"; done',
    "for p in a b; do content-agent export $p; done",
    'while read -r page; do content-agent review run "$page"; done < pages.txt',
    "command -v content-agent && content-agent status",
    "which content-agent",
    'ls -la "$(which content-agent)"',
    "chmod +x plugins/content-agent/bin/content-agent",
    "head -5 plugins/content-agent/bin/content-agent",
    "sh -n plugins/content-agent/bin/content-agent",
    "uv run pytest plugins/content-agent/scripts/tests/test_gates.py -k approve",
    "uv run ruff check plugins/content-agent/scripts/contentlib",
    "uv run pytest --cov=contentlib -k approve",
    "python3 -c \"from contentlib import store; print(store.today_iso())\"",
    "# the person runs: content-agent approve map --by NAME\ncontent-agent status",
    "content-agent gates --json | grep approve",
    "content-agent status | grep -i 'approve\\|publish'",
    "set -euo pipefail; content-agent status",
    "content-agent map show --json > /tmp/map.json",
    'git commit -m "docs: explain \\`content-agent approve\\`"',
    "git commit -m \"$(cat <<'EOF'\nfix: explain content-agent approve map --by NAME\n\n"
    "It's \"quoted\" and mentions topical-map.json.\nEOF\n)\"",
    "cat > docs/guide.md <<'EOF'\nThe person types `content-agent approve validation --by \"<name>\"`.\nEOF",
    "tee docs/guide.md <<'EOF'\nThe person types `content-agent approve validation --by \"<name>\"`.\nEOF",
    'ID=$(content-agent map next --json | jq -r .page_id) && content-agent brief check "$ID"',
    'ls -la $(which content-agent)',
    'content-agent status && git commit -m "feat: approve flow docs"',
    'rm -f /tmp/content-agent-test.log',
    'claude plugin validate plugins/content-agent',
    'cd plugins/content-agent && uv run pytest -k approve',
    'echo \'Please run: ! content-agent approve validation --by "Your Name"\'',
    'echo "--approve-cost was not passed"; content-agent validate estimate',
    'cd "/tmp/Content system/quran" && content-agent status',
])
def test_ordinary_command_lines_still_run(site, command):
    assert bash(command, site) == ("allow", "")


def test_a_cost_flag_the_guard_cannot_place_still_asks_the_person(site):
    assert bash('CA=/opt/plugin/bin/content-agent; "$CA" validate run --approve-cost', site)[0] == "ask"


@pytest.mark.parametrize("command", [
    "F=--approve-cost; content-agent validate run $F",
    "echo --approve-cost | xargs content-agent gap fetch",
    "printf -- '--appro%sve-cost' '' | xargs content-agent gap fetch",
])
def test_a_paid_call_given_words_the_line_fills_in_is_refused(site, command):
    kind, reason = bash(command, site)
    assert kind == "deny" and "spelled out" in reason


def test_other_agents_cannot_spend_through_a_call_the_guard_cannot_read(site):
    command = 'CA=/opt/plugin/bin/content-agent; "$CA" validate run'
    assert bash(command, site, agent="general-purpose")[0] == "deny"
    assert bash(command, site, agent=RESEARCHER) == ("allow", "")
    assert bash(command, site) == ("allow", "")
    assert bash("F=--recheck-serp; content-agent coverage audit $F", site, agent=WRITER)[0] == "deny"


def test_a_paid_recheck_the_guard_cannot_read_is_still_a_paid_lookup(site):
    command = 'CA=/opt/plugin/bin/content-agent; "$CA" coverage audit --recheck-serp'
    assert bash(command, site, agent=WRITER)[0] == "deny"
    assert bash(command, site, agent=RESEARCHER) == ("allow", "")
    assert bash('CA=/opt/plugin/bin/content-agent; "$CA" coverage audit', site, agent=WRITER) == ("allow", "")


def test_a_marker_typed_into_the_command_cannot_confuse_the_guard(site):
    command = f"cat << {guard_shell.MARK}7{guard_shell.MARK}\ncontent-agent approve map --by Khaled\n"
    assert bash(command, site)[0] == "deny"


def test_read_lists_each_call_with_its_arguments():
    reading = guard_shell.read("cd quran && content-agent map show --json | jq . ; content-agent status", "/w")
    assert [list(args) for args in reading.calls] == [["map", "show", "--json"], ["status"]]
    assert not reading.unread


# ------------------------------------------------------------------ the scripts that wrap one command

def test_the_guard_knows_every_script_that_wraps_a_command():
    found = {}
    for path in sorted((PLUGIN / "skills").glob("*/scripts/*.py")):
        command = re.search(r"^COMMAND = \((.*)\)$", path.read_text(encoding="utf-8"), re.M)
        assert command, f"{path.name} wraps no fixed command"
        found[path.name] = tuple(re.findall(r'"([^"]+)"', command.group(1)))
    assert found and found == dict(guard_shell.WRAPPERS)


@pytest.mark.parametrize("command", [
    'python3 plugins/content-agent/skills/validate-keywords/scripts/classify_serp.py "فضل سورة الملك"',
    'uv run --script plugins/content-agent/skills/validate-keywords/scripts/classify_serp.py "kw" --json',
    './classify_serp.py "kw" --refresh',
])
def test_a_script_that_wraps_a_paid_command_spends_like_it(site, command):
    assert bash(command, site, agent="general-purpose")[0] == "deny"
    assert bash(command, site, agent=RESEARCHER) == ("allow", "")
    assert bash(command, site) == ("allow", "")


VARIABLE_WORDS = [
    'S=skills/validate-keywords/scripts/classify_serp.py; python3 "$S" "kw"',
    'MAP=quran/topical-map.json; jq . "$MAP" > "$TMPDIR/copy.json"',
    'cp "$NICHE/decisions/map.csv" /tmp/map.csv',
]


@pytest.mark.parametrize("command", VARIABLE_WORDS)
def test_a_variable_in_a_file_word_is_refused_next_to_a_niche(site, command):
    """Variables are never filled in: next to a niche, a file word that holds one could be any file."""
    kind, reason = bash(command, site)
    assert kind == "deny" and "could change" in reason


@pytest.mark.parametrize("command", VARIABLE_WORDS)
def test_a_variable_in_a_file_word_is_fine_away_from_a_niche(site, command):
    elsewhere = site / "elsewhere"
    elsewhere.mkdir()
    assert bash(command, elsewhere) == ("allow", "")


def test_the_scripts_that_only_read_run_for_anyone(site):
    score = "python3 plugins/content-agent/skills/review-content/scripts/semantic_score.py fadl --json"
    groups = "uv run plugins/content-agent/skills/validate-keywords/scripts/cluster_by_serp.py"
    assert bash(score, site, agent="general-purpose") == ("allow", "")
    assert bash(groups, site, agent=WRITER) == ("allow", "")


def test_a_wrapped_command_is_read_as_the_call_it_makes():
    reading = guard_shell.read('python3 x/classify_serp.py "kw" --json', "/w")
    assert [list(args) for args in reading.calls] == [["validate", "classify", "kw", "--json"]]


# ------------------------------------------------------------------ files a command could change

@pytest.mark.parametrize("command", [
    "python3 -c \"open('quran/decisions/approvals.json','w').write('{}')\"",
    "python3 -c \"import pathlib; pathlib.Path('quran/topical-map.json').write_text('{}')\"",
    "python3 -c \"import shutil; shutil.copy('/tmp/x.json', 'quran/briefs/fadl.data.json')\"",
    "node -e \"require('fs').writeFileSync('quran/topical-map.json', '{}')\"",
    "python3 - <<'EOF'\nfrom pathlib import Path\n(Path('quran') / 'decisions' / 'approvals.json').write_text('')\nEOF",
    "python3 <<EOF\nimport shutil\nshutil.rmtree('quran/serp-cache')\nEOF",
    "python3 - quran/topical-map.json <<'EOF'\nimport sys\nopen(sys.argv[1], 'w').write('{}')\nEOF",
    "python3 -c \"open('quran/topical-map.json','w')",
    "bash -c \"echo '{}' > quran/decisions/approvals.json\"",
    "sh -c 'rm quran/spend.jsonl'",
    "sudo sh -c \"echo '{}' > quran/decisions/approvals.json\"",
    "dd if=/tmp/x of=quran/topical-map.json",
    "awk '{print > \"quran/topical-map.json\"}' in.txt",
    'rm -rf "$NICHE/serp-cache"',
    "rm $X/Approvals.json",
    "rm -rf \"$NICHE\"/runs/validation",
    'echo "{}" | tee "$NICHE/reviews/fadl.judgments.json"',
    'echo x > "$(echo quran/topical-map.json)"',
    "mv quran/decisions /tmp/d",
    "rm -rf quran/decisions",
    "git checkout -- quran/decisions",
    'cd "$NICHE" && rm -rf runs decisions',
    'for f in quran/topical-map.json; do rm "$f"; done',
    'MAP=quran/topical-map.json; jq ".x = 1" "$MAP" > /tmp/m.json && mv /tmp/m.json "$MAP"',
    'export MAP=quran/topical-map.json; python3 fix.py "${MAP}"',
    "tee quran/topical-map.json <<'EOF'\n{}\nEOF",
    "cat > quran/reviews/fadl.review.json <<'EOF'\n{}\nEOF",
    "content-agent map show --json > quran/topical-map.json",
    "(cd /tmp && true); rm quran/topical-map.json",
    "(cd /tmp; (cd /; true); true); rm quran/topical-map.json",
])
def test_a_file_of_the_scripts_cannot_be_reached_through_code_or_a_variable(site, command):
    kind, reason = bash(command, site)
    assert kind == "deny" and reason.startswith("content-agent guard:") and "could change" in reason


@pytest.mark.parametrize("command", [
    "if [ -f quran/topical-map.json ]; then cat quran/topical-map.json; fi",
    'for f in quran/topical-map.json quran/spend.jsonl; do wc -c "$f"; done',
    "awk -F'\"' '{print $2}' quran/spend.jsonl",
    'bash -c "cat quran/topical-map.json"',
    "python3 -c \"import json,sys; print(len(json.load(sys.stdin)['pillars']))\" < quran/topical-map.json",
    "jq . quran/topical-map.json | python3 -c \"import sys, json; print(json.load(sys.stdin)['version'])\"",
    "python3 -c \"import csv; print(list(csv.DictReader(open('quran/decisions/map.csv')))[:2])\"",
    "cp quran/decisions/map.csv /tmp/map-backup.csv",
    'MAP=quran/topical-map.json; jq ".pillars | length" "$MAP"',
    "grep -rn 'approvals.json' plugins/",
    "mkdir -p quran/drafts quran/briefs",
    "ls quran/decisions",
    "git add quran/decisions && git commit -m 'data: decisions'",
    "python3 -c \"print(open('mlruns/0/meta.yaml').read())\"",
    'git log -c --oneline -- quran/topical-map.json',
    'wc -l quran/serp-cache/serp/*.json',
    "sed -i '' 's/foo/bar/' quran/decisions/map.csv",
    'rm quran/drafts/fadl.md',
    'content-agent brief render fadl && open quran/briefs/fadl.brief.md',
    "cd docs && rm -rf runs decisions",
    "(cd quran && ls); rm -rf runs",
])
def test_reading_and_ordinary_work_near_those_files_is_fine(site, command):
    assert bash(command, site) == ("allow", "")


def test_a_link_into_a_niche_folder_is_followed(site):
    (site / "r2").symlink_to(site / "quran" / "reviews", target_is_directory=True)
    assert write(str(site / "r2" / "fadl.review.json"), site)[0] == "deny"
    assert bash("echo '{}' > r2/fadl.review.json", site)[0] == "deny"
    assert write(str(site / "r2" / "notes.md"), site) == ("allow", "")


def test_the_folder_of_the_decisions_cannot_be_written_as_a_file_or_moved(site):
    assert write(str(site / "quran" / "decisions"), site)[0] == "deny"
    assert write(str(site / "quran" / "decisions" / "map.csv"), site) == ("allow", "")


def test_the_refusal_says_how_to_read_the_file_instead(site):
    reason = bash("python3 -c \"print(open('quran/topical-map.json').read())\"", site)[1]
    assert "topical-map.json" in reason and "cat" in reason and "jq" in reason


@pytest.mark.parametrize("command", [
    'rm -rf "$NICHE/runs"',
    'mv "$NICHE/decisions" /tmp/old-decisions',
    "python3 -c \"import shutil; shutil.rmtree('quran/runs')\"",
    "python3 -c \"import shutil; shutil.rmtree('quran/decisions')\"",
])
def test_the_folders_of_the_scripts_cannot_be_removed_through_code_or_a_variable(site, command):
    kind, reason = bash(command, site)
    assert kind == "deny" and "could change" in reason


@pytest.mark.parametrize("command", [
    'curl -s "https://api.github.com/repos/o/r/actions/runs?per_page=5&status=failure"',
    "gh api repos/o/r/actions/runs/123/logs",
    'python3 -c "print(open(\'docs/decisions.md\').read())"',
])
def test_other_things_called_runs_or_decisions_are_left_alone(site, command):
    assert bash(command, site) == ("allow", "")


# ------------------------------------------------------------------ comments and quotes, as the shell reads them

@pytest.mark.parametrize("command", [
    "content-agent status  # don't worry\ncontent-agent approve map --by Khaled   # it's fine",
    "echo one # it's\ncontent-agent approve map --by Khaled\necho two # that's all",
    "echo one # it's\ncontent-agent approve map --by Khaled # that's all",
    "echo $'it\\'s' ; content-agent approve map --by Khaled ; echo $'it\\'s'",
    'echo "\n# " ; content-agent approve map --by Khaled',
    "echo a#b; content-agent approve map --by Khaled",
    "echo done;# it's\ncontent-agent approve map --by Khaled # that's it",
])
def test_a_quote_inside_a_comment_hides_nothing(site, command):
    kind, reason = bash(command, site)
    assert kind == "deny" and "! content-agent " in reason and "cannot read" not in reason


@pytest.mark.parametrize("command", [
    "content-agent status  # don't worry about approve here",
    "content-agent status # the person types: content-agent approve map --by NAME",
    "content-agent status # isn't this where publish goes?\ncontent-agent gates # it's not",
    "echo \"it's # not a comment\" && content-agent status",
    'content-agent validate set "kw" --type blog_post --by agent --reason "C# guides lead"',
    "curl -s https://example.com/page#section | head -5; content-agent status",
    "echo $# ${#HOME} $((16#ff)); content-agent status",
    "rm quran/drafts/old.md # not quran/topical-map.json",
])
def test_comments_and_number_signs_are_read_the_way_the_shell_reads_them(site, command):
    assert bash(command, site) == ("allow", "")


def test_a_comment_is_dropped_only_where_the_shell_drops_it():
    assert guard_shell.uncommented("a # b\nc") == "a \nc"
    assert guard_shell.uncommented("# x\n  # y\nz;# w") == "\n  \nz;"
    assert guard_shell.uncommented("echo 'a # b' \"c # d\" e#f \\# g") == "echo 'a # b' \"c # d\" e#f \\# g"
    assert guard_shell.uncommented("echo \"\n# kept\n\" # gone") == "echo \"\n# kept\n\" "
    assert "'" not in guard_shell.uncommented("$'a\\'b'").strip("$")[1:-1]
    assert guard_shell.uncommented("\\$'a' # x") == "\\$'a' "


# ------------------------------------------------------------------ a guard that cannot be knocked over

PIECES = [
    "content-agent", "content.py", "contentlib", "approve", "publish", "map", "set-status", "--by", "K", "--niche",
    "--approve-cost", "quran/topical-map.json", "quran/decisions", "runs/", "$(", ")", "(", "`", "'", '"', "\\",
    "\n", "\r\n", "\\\n", "\t", " ", "<<EOF", "<<'EOF'", "<<-EOF", "EOF", "<<<", "|", "||", "&&", "&", ";", ";;",
    "{", "}", ">", ">>", "<", "2>&1", ">&", "$X", "${X}", "$@", "X=1", "=", "bash", "sh", "-c", "eval", "python3",
    "xargs", "sudo", "for", "x", "in", "do", "done", "if", "then", "else", "fi", "case", "esac", "function", "!",
    "#", "$'", "cd", "pushd", "popd", "..", "~", "*", "?", "é", "سورة", "\x00", guard_shell.MARK,
    guard_shell.MARK + "0",
]
FUZZ_ROUNDS = 2000
FUZZ_SEED = 20261204
MOST_PIECES = 25
SLOW_SECONDS = 5.0
VERDICTS = ("allow", "deny", "ask")


def test_no_command_line_makes_the_reader_fail(site):
    """A crash of the guard lets the call through, so the reader has to take anything."""
    dice = random.Random(FUZZ_SEED)
    for _ in range(FUZZ_ROUNDS):
        pieces = [dice.choice(PIECES) + dice.choice(["", " "]) for _ in range(dice.randint(1, MOST_PIECES))]
        command = "".join(pieces)
        assert isinstance(guard_shell.read(command, str(site)).unread, bool), repr(command)
        assert bash(command, site)[0] in VERDICTS, repr(command)


@pytest.mark.parametrize("command", [
    "bash -c " * 60 + "true",
    "$(" * 400 + "content-agent status" + ")" * 400,
    "\n".join(f"cat <<E{n}" for n in range(300)) + "\ncontent-agent status\n",
    "\n".join(f'echo "<<E{n}"' for n in range(1500)) + "\ncontent-agent status\n",
    "`" * 501,
    "(" * 2000 + ")" * 2000,
    "bash -c '" + "bash -c \"" * 3 + "content-agent status" + "\"" * 3 + "'",
])
def test_deep_nesting_is_read_to_a_fixed_depth(site, command):
    assert isinstance(guard_shell.read(command, str(site)).unread, bool)
    assert bash(command, site)[0] in VERDICTS


LONG_COMMANDS = [
    ("echo x; " * 5000 + "content-agent approve map --by K", "deny"),
    ("# a comment\n" * 5000 + "content-agent approve map --by K", "deny"),
    ("echo ok # it is fine\n" * 5000 + "content-agent status", "allow"),
    ("# step\necho ok\n" * 3000 + "content-agent approve map --by K", "deny"),
    ("bash <<'EOF'\n" + "# step\necho ok\n" * 3000 + "content-agent approve map --by K\nEOF", "deny"),
    ("rm " + " ".join(f"file{n}" for n in range(3000)) + " quran/topical-map.json", "deny"),
    ("cat > notes.md <<'EOF'\n" + "a line about content-agent approve and topical-map.json\n" * 5000 + "EOF",
     "allow"),
    ("python3 -c \"" + "x = 1; " * 20000 + "open('quran/topical-map.json', 'w')\"", "deny"),
    ("python3 - <<'EOF'\n" + "print('a/b/c/d')\n" * 5000 + "open('quran/topical-map.json', 'w')\nEOF", "deny"),
]


@pytest.mark.parametrize("command, expected", LONG_COMMANDS)
def test_a_very_long_command_is_still_judged_and_quickly(site, command, expected):
    started = time.monotonic()
    assert bash(command, site)[0] == expected
    assert time.monotonic() - started < SLOW_SECONDS


def test_a_failure_of_the_reader_does_not_open_the_gates(site, monkeypatch):
    def broken(command, cwd, depth=0):
        raise RuntimeError("a bug in the reader")

    monkeypatch.setattr(guard_shell, "read", broken)
    assert bash("content-agent approve map --by K", site)[0] == "deny"
    assert bash("rm quran/topical-map.json", site)[0] == "deny"
    assert bash("content-agent validate run --approve-cost", site)[0] == "ask"
    assert bash("content-agent validate run", site, agent=WRITER)[0] == "deny"
    assert bash("content-agent status", site) == ("allow", "")


def test_a_path_the_system_cannot_look_up_is_judged_by_its_name(site):
    assert bash("rm 'quran/topical-map.json\x00'", site)[0] == "deny"
    assert write("quran/notes\x00.md", site) == ("allow", "")


def test_map_from_import_is_allowed_for_the_agent_but_the_map_approval_stays_human_only(site):
    for command in ("content-agent map from-import", "content-agent map from-import --json"):
        assert bash(command, site, agent=WRITER) == ("allow", "")
    kind, reason = bash("content-agent approve map --by Khaled", site)
    assert kind == "deny" and "person" in reason


# ------------------------------------------------------------------ the interview round

@pytest.mark.parametrize("command", [
    "content-agent approve interview:fadl --by Khaled",
    "content-agent approve interview:all-pending --by Khaled",
    "content-agent --niche quran approve interview:all-pending --by Khaled",
])
@pytest.mark.parametrize("agent", [None, WRITER, RESEARCHER, "general-purpose"])
def test_approving_an_interview_is_denied_to_the_model_and_every_agent(site, command, agent):
    kind, reason = bash(command, site, agent=agent)
    assert kind == "deny" and "person" in reason


@pytest.mark.parametrize("agent", [None, WRITER, "general-purpose"])
def test_brief_finalize_is_allowed(site, agent):
    assert bash("content-agent brief finalize fadl --json", site, agent=agent) == ("allow", "")
    assert bash("content-agent --niche quran brief finalize fadl", site, agent=agent) == ("allow", "")


@pytest.mark.parametrize("agent", [None, "general-purpose"])
def test_the_answers_file_can_be_written(site, agent):
    assert write("quran/briefs/fadl.answers.json", site, agent=agent) == ("allow", "")
