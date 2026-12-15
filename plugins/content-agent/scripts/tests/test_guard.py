"""The plugin's PreToolUse guard (hooks/guard.py): who may run what, and which files only the scripts write."""
import ast
import fnmatch
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from guardkit import FACT_CHECKER, RESEARCHER, REVIEWER, WRITER, bash, make_site, write

import guard
import guard_shell
from contentlib.cli.main import build_parser

GUARD_FILE = Path(guard.__file__)
DFS_TOOL = "mcp__plugin_content-agent_dataforseo__api_request"


@pytest.fixture()
def site(tmp_path):
    """A workspace with one niche folder in it."""
    return make_site(tmp_path)


# ------------------------------------------------------------------ commands only a person types

HUMAN_COMMANDS = [
    'content-agent approve validation --by "Sam"',
    "content-agent approve brief:fadl --by Sam --note ok",
    "content-agent publish fadl --url https://example.com/fadl --by Sam",
    "content-agent map set-status fadl planned --by Sam",
    "content-agent brief reclassify fadl --by Sam",
    "content-agent brief keep fadl --by Sam",
    "content-agent coverage keep fadl --by Sam",
]


@pytest.mark.parametrize("command", HUMAN_COMMANDS)
def test_a_command_that_records_a_persons_decision_is_refused(site, command):
    kind, reason = bash(command, site / "quran")
    typed = "! content-agent " + shlex.join(shlex.split(command)[1:])  # what the person is told to type
    assert kind == "deny"
    assert "person" in reason and typed in reason


@pytest.mark.parametrize("command", [
    "content-agent --niche quran approve map --by Sam",
    "content-agent --niche=quran approve map --by Sam",
    "cd quran && content-agent approve map --by Sam",
    "uv run plugins/content-agent/scripts/content.py approve map --by Sam",
    "python3 /opt/plugin/scripts/content.py --niche quran approve map --by Sam",
    '"/Users/me/.claude/plugins/cache/x/bin/content-agent" approve map --by Sam',
    "NICHE=quran content-agent approve map --by Sam",
    'bash -c "content-agent approve map --by Sam"',
    "sh -lc 'cd quran; content-agent approve map --by Sam'",
    "echo ok; (content-agent approve map --by Sam)",
    "true\ncontent-agent approve map --by Sam\n",
    "echo $(content-agent approve map --by Sam)",
    "bash <<EOF\ncontent-agent approve map --by Sam\nEOF",
    "python3 -c \"import subprocess; subprocess.run(['content-agent', 'approve', 'map', '--by', 'K'])\"",
    "content-agent {approve,map} --by Sam",
    "{content-agent,approve} map --by Sam",
    "content-agent ap{prove,} map --by Sam",
    "content-agent $'\\x61pprove' map --by Sam",
    "content-agent $'\\141pprove' map --by Sam",
    "content-agent $'appro\\u0076e' map --by Sam",
    "bash -c \"content-agent $'\\x61pprove' map --by Sam\"",
])
def test_the_refusal_does_not_depend_on_how_the_command_is_spelled(site, command):
    assert bash(command, site)[0] == "deny"


@pytest.mark.parametrize("command", [
    "echo $'line one\\nline two'",
    "content-agent {status,doctor}",
    "awk '{print $1}' quran/keywords-input.csv",
    "find quran -name '*.md' -exec cat {} \\;",
])
def test_shell_expansions_alone_are_not_refused(site, command):
    assert bash(command, site) == ("allow", "")


@pytest.mark.parametrize("text, decoded", [
    ("$'\\x61b'", "ab"),
    ("$'\\141'", "a"),
    ("$'\\u00e9'", "é"),
    ("$'it\\'s'", "it's"),
    ("$'tab\\there'", "tab\there"),
    ("$'\\q'", "\\q"),
])
def test_ansi_strings_are_decoded_the_way_bash_decodes_them(text, decoded):
    assert shlex.split(guard_shell.ansi_decoded(f"echo {text}")) == ["echo", decoded]


def test_a_refusal_also_gives_the_full_path_of_the_command(site):
    reason = bash("content-agent approve map --by Sam", site)[1]
    assert str(GUARD_FILE.parent.parent / "bin" / "content-agent") in reason


def test_the_full_path_form_is_ready_to_type_even_with_spaces_in_it(site, monkeypatch):
    monkeypatch.setattr(guard, "LAUNCHER", "/Users/someone/My Plugins/content-agent/bin/content-agent")
    reason = bash('content-agent approve map --by "Sam Lee"', site)[1]
    assert "! '/Users/someone/My Plugins/content-agent/bin/content-agent' approve map --by 'Sam Lee'" in reason


@pytest.mark.parametrize("command", [
    "content-agent gates --json",
    "content-agent map show --status planned",
    "content-agent status",
    'content-agent gap promote --by "Sam"',
    'content-agent validate set "فضل سورة الملك" --type blog_post --format guide --by agent --reason "guides lead"',
    'content-agent gap place "كلمة" --pillar p --cluster c --by agent --reason "same topic"',
    "content-agent review finalize fadl --by review",
    "content-agent brief check fadl",
    "content-agent coverage audit",
])
def test_the_other_commands_run(site, command):
    assert bash(command, site / "quran") == ("allow", "")


@pytest.mark.parametrize("command", [
    'grep -rn "content-agent approve" docs/',
    'git commit -m "docs: explain content-agent approve map --by NAME"',
    'echo "the person types: ! content-agent approve map --by NAME"',
    "cat docs/approvals.md",
    "ls -la",
    "",
])
def test_text_that_only_mentions_a_command_is_not_a_command(site, command):
    assert bash(command, site) == ("allow", "")


# ------------------------------------------------------------------ paid lookups

PAID_COMMANDS = [
    "content-agent validate run",
    "content-agent validate onpage",
    'content-agent validate classify "فضل سورة الملك"',
    "content-agent validate ideas --seeds 3",
    "content-agent gap fetch --limit 100",
    "content-agent gap onpage",
    "content-agent brief data fadl",
    "content-agent coverage audit --recheck-serp",
]


@pytest.mark.parametrize("command", PAID_COMMANDS)
def test_paid_lookups_run_in_the_main_conversation_and_in_the_researcher(site, command):
    assert bash(command, site / "quran") == ("allow", "")
    assert bash(command, site / "quran", agent=RESEARCHER) == ("allow", "")
    assert bash(command, site / "quran", agent="seo-researcher") == ("allow", "")


@pytest.mark.parametrize("command", PAID_COMMANDS)
@pytest.mark.parametrize("agent", [WRITER, REVIEWER, FACT_CHECKER, "general-purpose"])
def test_other_agents_cannot_spend(site, command, agent):
    kind, reason = bash(command, site / "quran", agent=agent)
    assert kind == "deny" and "seo-researcher" in reason


@pytest.mark.parametrize("command", [
    "content-agent validate estimate", "content-agent gap estimate", "content-agent coverage audit",
    "content-agent validate queue --json", "content-agent validate competitors",
])
def test_free_commands_are_open_to_every_agent(site, command):
    assert bash(command, site / "quran", agent=REVIEWER) == ("allow", "")


@pytest.mark.parametrize("command", [
    "content-agent validate run --approve-cost",
    "content-agent gap fetch --approve-cost --limit 300",
    "content-agent --niche quran coverage audit --recheck-serp --approve-cost",
    "uv run scripts/content.py brief data fadl --approve-cost",
])
def test_a_run_above_the_request_limit_asks_the_person(site, command):
    for agent in (None, RESEARCHER):
        kind, reason = bash(command, site, agent=agent)
        assert kind == "ask" and "DataForSEO" in reason


def test_a_refusal_wins_over_a_question(site):
    command = "content-agent validate run --approve-cost && content-agent approve validation --by K"
    assert bash(command, site)[0] == "deny"
    assert bash("content-agent validate run --approve-cost", site, agent=WRITER)[0] == "deny"


@pytest.mark.parametrize("agent, expected", [(RESEARCHER, "allow"), ("seo-researcher", "allow"), (None, "deny"),
                                             (WRITER, "deny"), ("general-purpose", "deny")])
def test_the_dataforseo_tools_belong_to_the_researcher(agent, expected):
    event = {"tool_name": DFS_TOOL, "tool_input": {"path": "/v3/serp"}, "cwd": "/"}
    kind, reason = guard.decide({**event, **({"agent_type": agent} if agent else {})})
    assert kind == expected and ("seo-researcher" in reason) == (expected == "deny")


def test_other_tools_are_none_of_its_business(site):
    for tool in ("mcp__dataforseo__api_request", "Read", "Grep", "WebFetch"):
        assert guard.decide({"tool_name": tool, "tool_input": {"file_path": "x"}, "cwd": str(site)}) == ("allow", "")


# ------------------------------------------------------------------ files only the scripts write

OWNED_FILES = [
    "topical-map.json", "decisions/approvals.json", "spend.jsonl", "serp-cache/serp/abc.json",
    "runs/validation/records.json", "runs/applied.json", "runs/evals/key.json",
    "briefs/fadl.data.json", "briefs/fadl.current.md", "reviews/fadl.review.json", "reviews/fadl.review.md",
]


@pytest.mark.parametrize("name", OWNED_FILES)
@pytest.mark.parametrize("tool", ["Write", "Edit", "MultiEdit"])
def test_files_of_the_scripts_cannot_be_edited_by_hand(site, name, tool):
    kind, reason = write(str(site / "quran" / name), site, tool=tool)
    assert kind == "deny" and name in reason


def test_the_refusal_says_how_the_file_does_change(site):
    assert "decisions/map.csv" in write(str(site / "quran" / "topical-map.json"), site)[1]
    assert "! content-agent approve" in write(str(site / "quran" / "decisions" / "approvals.json"), site)[1]
    assert "--refresh" in write(str(site / "quran" / "serp-cache" / "serp" / "a.json"), site)[1]


@pytest.mark.parametrize("name", [
    "niche.md", "keywords-input.csv", "decisions/validation.csv", "decisions/map.csv", "decisions/gap.csv",
    "briefs/fadl.brief.json", "drafts/fadl.md", "formats/text_page.md", "sources/names.csv", "notes.md",
])
def test_the_files_people_and_agents_work_on_stay_editable(site, name):
    assert write(str(site / "quran" / name), site) == ("allow", "")


def test_a_relative_path_is_read_from_the_working_folder(site):
    assert write("topical-map.json", site / "quran")[0] == "deny"
    assert write("quran/topical-map.json", site)[0] == "deny"
    assert write("./quran/../quran/spend.jsonl", site)[0] == "deny"


def test_a_file_with_the_same_name_outside_a_niche_is_left_alone(site):
    assert write(str(site / "topical-map.json"), site) == ("allow", "")
    assert write(str(site / "other" / "runs" / "log.json"), site) == ("allow", "")


def test_a_notebook_path_is_checked_too(site):
    event = {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": str(site / "quran" / "runs" / "a.ipynb")},
             "cwd": str(site)}
    assert guard.decide(event)[0] == "deny"


# ------------------------------------------------------------------ who writes what in a review

@pytest.mark.parametrize("agent, name, expected", [
    (WRITER, "drafts/fadl.md", "allow"),
    (WRITER, "briefs/fadl.brief.json", "deny"),
    (WRITER, "reviews/fadl.judgments.json", "deny"),
    (WRITER, "niche.md", "deny"),
    (REVIEWER, "reviews/fadl.judgments.json", "allow"),
    (REVIEWER, "reviews/fadl.factcheck.json", "deny"),
    (REVIEWER, "drafts/fadl.md", "deny"),
    (FACT_CHECKER, "reviews/fadl.factcheck.json", "allow"),
    (FACT_CHECKER, "reviews/fadl.judgments.json", "deny"),
    (FACT_CHECKER, "drafts/fadl.md", "deny"),
    (None, "reviews/fadl.judgments.json", "deny"),
    (None, "reviews/fadl.factcheck.json", "deny"),
    ("general-purpose", "reviews/fadl.judgments.json", "deny"),
    (RESEARCHER, "drafts/fadl.md", "deny"),
    (None, "drafts/fadl.md", "allow"),
    ("content-agent:brief-writer", "briefs/fadl.brief.json", "allow"),
    ("content-agent:brief-writer", "briefs/fadl.answers.json", "deny"),
    ("content-agent:brief-writer", "drafts/fadl.md", "deny"),
    (None, "packs/fadl.writer.md", "deny"),
    (WRITER, "packs/fadl.writer.2.md", "deny"),
    (None, "reviews/fadl.reviewed.md", "deny"),
])
def test_each_agent_writes_its_own_file_only(site, agent, name, expected):
    kind, reason = write(str(site / "quran" / name), site, agent=agent)
    assert kind == expected
    if expected == "deny":
        assert name in reason


def test_a_review_file_names_the_agent_that_writes_it(site):
    assert "content-reviewer" in write(str(site / "quran" / "reviews" / "fadl.judgments.json"), site)[1]
    assert "fact-checker" in write(str(site / "quran" / "reviews" / "fadl.factcheck.json"), site)[1]


def test_a_role_is_not_limited_outside_niche_folders(site):
    assert write(str(site / "scratch.md"), site, agent=WRITER) == ("allow", "")


# ------------------------------------------------------------------ the same files, through the shell

@pytest.mark.parametrize("command", [
    "echo '{}' > quran/decisions/approvals.json",
    "cat new.json >> quran/topical-map.json",
    "python3 -c \"import json; json.dump({}, open('x','w'))\" quran/topical-map.json",
    "python3 fix_map.py quran/topical-map.json",
    "rm -rf quran/serp-cache",
    "rm quran/runs/validation/records.json",
    "sed -i '' 's/planned/written/' quran/topical-map.json",
    "git checkout -- quran/topical-map.json",
    "git restore quran/decisions/approvals.json",
    "cp /tmp/map.json quran/topical-map.json",
    "mv quran/spend.jsonl /tmp/",
    "cat x.json | tee quran/topical-map.json",
    "jq '.pillars = []' a.json > quran/topical-map.json",
    "truncate -s 0 quran/spend.jsonl",
    "echo '{}' > quran/reviews/fadl.judgments.json",
    "sort -o quran/spend.jsonl quran/spend.jsonl",
    "find quran/serp-cache -name '*.json' -delete",
    "sudo cat quran/topical-map.json",
])
def test_the_shell_cannot_change_them_either(site, command):
    kind, reason = bash(command, site)
    assert kind == "deny" and reason.startswith("content-agent guard:")


@pytest.mark.parametrize("command", [
    "cp -R /tmp/x/ quran",
    "cp -a /tmp/x/ quran/",
    "ditto /tmp/x quran",
    "cp -R /tmp/y/quran .",
    "rsync -a /tmp/x/ quran",
    "rsync -av /tmp/y/quran ./",
])
def test_a_folder_copied_over_a_niche_cannot_replace_the_scripts_files(site, command):
    assert bash(command, site)[0] == "deny"


@pytest.mark.parametrize("command", [
    "cp -R /tmp/x quran",
    "cp -R /tmp/formats/ quran/formats",
    "cp /tmp/x/notes.md quran/",
    "rsync -a /tmp/x/ quran/drafts",
])
def test_a_folder_copied_beside_the_scripts_files_is_fine(site, command):
    assert bash(command, site) == ("allow", "")


LIBRARY_LINE ="cd plugins/content-agent/scripts && python3 -c \"from contentlib import niche, store, mapio; {}\""


@pytest.mark.parametrize("code", [
    "p = niche.load_niche('quran').paths; store.write_json(p.approvals, {})",
    "p = niche.load_niche('quran').paths; mapio.save_map(p.topical_map, {})",
    "p = niche.load_niche('quran').paths; open(p.judgments('x'), 'w').write('{}')",
    "p = niche.load_niche('quran').paths; open(p.spend, 'a').write('')",
    "import shutil; shutil.rmtree(niche.load_niche('quran').paths.serp_cache)",
    "p = niche.load_niche('quran').paths; open(p.brief_current('fadl'), 'w').write('x')",
])
@pytest.mark.parametrize("agent", [None, RESEARCHER])
def test_code_cannot_reach_them_through_the_library_either(site, code, agent):
    assert bash(LIBRARY_LINE.format(code), site, agent=agent)[0] == "deny"


@pytest.mark.parametrize("command", ["echo x > quran/briefs/*.current.md", "rm quran/briefs/*.current.md",
                                     "cp /tmp/x quran/briefs/fadl.current.md"])
@pytest.mark.parametrize("agent", [None, RESEARCHER])
def test_the_live_page_text_cannot_be_written_by_a_glob_or_a_copy(site, command, agent):
    assert bash(command, site, agent=agent)[0] == "deny"


def test_code_that_skips_the_cost_question_asks_the_person(site):
    code = "from contentlib import validate, fetcher; validate.run(n, fetcher.Fetcher(n), approve_cost=True)"
    assert bash(f'python3 -c "{code}"', site)[0] == "ask"


def test_code_that_uses_the_library_for_other_things_runs(site):
    assert bash(LIBRARY_LINE.format("print(niche.load_niche('quran').name)"), site) == ("allow", "")


@pytest.mark.parametrize("command", [
    "cat quran/topical-map.json",
    "jq '.pillars[0].title' quran/topical-map.json",
    "jq . quran/topical-map.json > /tmp/copy.json",
    "head -n 5 quran/spend.jsonl | wc -l",
    "sed -n '1,20p' quran/spend.jsonl",
    "ls -la quran/serp-cache quran/runs",
    "find quran/serp-cache -name '*.json' | wc -l",
    "grep -c serp quran/spend.jsonl 2>/dev/null",
    "git add quran/topical-map.json quran/decisions/approvals.json && git commit -m 'data: map'",
    "git diff quran/topical-map.json",
    "git log --oneline -- quran/topical-map.json",
    "du -sh quran/serp-cache",
    "content-agent --niche quran map build",
    "rm -rf other/serp-cache",
    "echo done > /tmp/topical-map.json",
])
def test_reading_them_and_committing_them_is_fine(site, command):
    assert bash(command, site) == ("allow", "")


def test_a_path_the_guard_cannot_resolve_is_judged_by_its_name(site):
    assert bash('echo "{}" > "$NICHE/decisions/approvals.json"', site)[0] == "deny"
    assert bash("rm */topical-map.json", site)[0] == "deny"
    assert bash('cat "$NICHE/topical-map.json"', site) == ("allow", "")


def test_a_command_the_guard_cannot_parse_is_still_checked(site):
    assert bash("content-agent approve map --by 'Sam", site)[0] == "deny"
    assert bash("echo 'unbalanced", site) == ("allow", "")


BAD_RANGE = "[z-a]"  # Python 3.9's fnmatch refuses this range; newer versions match nothing with it
SYSTEM_PYTHON = Path("/usr/bin/python3")


def _strict_patterns(monkeypatch) -> None:
    """fnmatch the way Python 3.9 behaves: a reversed range is an error."""
    real = fnmatch.fnmatchcase

    def strict(name: str, pattern: str) -> bool:
        if BAD_RANGE in pattern:
            raise re.error("bad character range z-a")
        return real(name, pattern)

    monkeypatch.setattr(fnmatch, "fnmatchcase", strict)


@pytest.mark.parametrize("command", [
    f"touch {BAD_RANGE}; content-agent approve map --by Sara",
    f"echo x > {BAD_RANGE}; content-agent approve map --by Sara",
])
def test_a_pattern_python_cannot_read_does_not_open_the_gates(site, monkeypatch, command):
    _strict_patterns(monkeypatch)
    assert bash(command, site)[0] == "deny"


@pytest.mark.skipif(not SYSTEM_PYTHON.exists(), reason="no system python3 here")
def test_the_system_python_refuses_a_person_command_behind_a_bad_pattern(site):
    event = {"tool_name": "Bash", "tool_input": {"command": f"touch {BAD_RANGE}; content-agent approve map --by S"},
             "cwd": str(site)}
    done = subprocess.run([str(SYSTEM_PYTHON), str(GUARD_FILE)], input=json.dumps(event), capture_output=True,
                          text=True, timeout=30, check=False)
    assert done.returncode == 2, done.stderr


# ------------------------------------------------------------------ the process

def run_hook(event: object) -> subprocess.CompletedProcess:
    payload = event if isinstance(event, str) else json.dumps(event)
    return subprocess.run([sys.executable, str(GUARD_FILE)], input=payload, capture_output=True, text=True,
                          timeout=30, check=False)


def test_a_refusal_exits_2_and_explains_itself_on_stderr(site):
    done = run_hook({"tool_name": "Bash", "tool_input": {"command": "content-agent approve map --by K"},
                     "cwd": str(site)})
    assert done.returncode == 2 and "content-agent guard" in done.stderr and done.stdout == ""


def test_a_question_is_a_json_decision(site):
    done = run_hook({"tool_name": "Bash", "tool_input": {"command": "content-agent validate run --approve-cost"},
                     "cwd": str(site)})
    answer = json.loads(done.stdout)["hookSpecificOutput"]
    assert done.returncode == 0
    assert (answer["hookEventName"], answer["permissionDecision"]) == ("PreToolUse", "ask")
    assert "DataForSEO" in answer["permissionDecisionReason"]


def test_an_allowed_call_is_silent(site):
    done = run_hook({"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(site)})
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


@pytest.mark.parametrize("payload", ["", "not json", "[1, 2]", '{"tool_name": "Bash"}',
                                     '{"tool_name": "Bash", "tool_input": {"command": null}}',
                                     '{"tool_name": "Write", "tool_input": {}}'])
def test_input_it_cannot_read_never_blocks_the_session(payload):
    done = run_hook(payload)
    assert done.returncode in (0, 1) and done.stdout == ""


# ------------------------------------------------------------------ in step with the command line

def cli_paths() -> set[tuple[str, ...]]:
    found: set[tuple[str, ...]] = set()

    def walk(parser, prefix):
        subs = [a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction"]
        if not subs:
            found.add(prefix)
        for sub in subs:
            for name, child in sub.choices.items():
                walk(child, (*prefix, name))

    walk(build_parser(), ())
    return found


def test_every_guarded_command_exists_in_the_command_line():
    known = cli_paths()
    assert set(guard.HUMAN_ONLY) <= known
    assert set(guard.PAID) <= known


def test_the_guard_runs_on_the_oldest_python_a_team_machine_may_have():
    for module in (GUARD_FILE, GUARD_FILE.parent / "guard_shell.py"):
        source = module.read_text(encoding="utf-8")
        ast.parse(source, feature_version=(3, 9))  # macOS still ships Python 3.9 as python3
        assert "from __future__ import annotations" in source


# ------------------------------------------------------------------ `cd` and the working folder

@pytest.mark.parametrize("command, expected", [
    ("cd quran/decisions && echo '{}' > approvals.json", "deny"),
    ("cd quran && rm -rf serp-cache", "deny"),
    ("cd quran; python3 fix.py topical-map.json", "deny"),
    ('cd "$NICHE" && rm topical-map.json', "deny"),
    ("cd quran && cat topical-map.json", "allow"),
    ("cd quran && cd .. && echo x > topical-map.json", "allow"),
    ("cd /tmp && echo x > notes.txt", "allow"),
])
def test_the_working_folder_follows_cd(site, command, expected):
    assert bash(command, site)[0] == expected


# ------------------------------------------------------------------ main() in process

class Stream:
    def __init__(self, text: str = "") -> None:
        self.text = text

    def read(self) -> str:
        return self.text

    def write(self, text: str) -> None:
        self.text += text


def call_main(event: object) -> tuple[int, str, str]:
    out, err = Stream(), Stream()
    code = guard.main(Stream(event if isinstance(event, str) else json.dumps(event)), out, err)
    return code, out.text, err.text


def test_main_refuses_asks_and_allows(site):
    refuse = {"tool_name": "Write", "tool_input": {"file_path": str(site / "quran" / "topical-map.json")}}
    ask = {"tool_name": "Bash", "tool_input": {"command": "content-agent gap fetch --approve-cost"}}
    allow = {"tool_name": "Bash", "tool_input": {"command": "content-agent status"}}
    code, out, err = call_main({**refuse, "cwd": str(site)})
    assert (code, out) == (2, "") and err.startswith("content-agent guard:") and "topical-map.json" in err
    code, out, err = call_main({**ask, "cwd": str(site)})
    assert code == 0 and err == "" and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "ask"
    assert call_main({**allow, "cwd": str(site)}) == (0, "", "")


def test_main_lets_the_call_through_when_the_guard_itself_fails():
    code, out, err = call_main("not json")
    assert code == 1 and out == "" and "skipped" in err
    assert call_main("[1, 2]") == (0, "", "")


def test_brief_questions_is_free_and_open_to_the_main_session_and_the_researcher(site):
    command = "content-agent brief questions fadl other --json"
    assert bash(command, site / "quran") == ("allow", "")
    assert bash(command, site / "quran", agent=RESEARCHER) == ("allow", "")


@pytest.mark.parametrize("command", [
    "content-agent map from-import --replace",
    "content-agent --niche quran map from-import --json --replace",
    "content-agent map from-import --rep",
])
def test_overwriting_a_person_s_map_csv_asks_the_person(site, command):
    kind, reason = bash(command, site)
    assert kind == "ask" and "map.csv" in reason
    assert bash("content-agent map from-import --json", site) == ("allow", "")
