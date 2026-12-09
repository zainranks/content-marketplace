"""The content-agent commands the skills, agents and references tell the model to run still pass the guard
once their placeholders are filled in: allowed, or a question for `--approve-cost`. The person's own
commands (`! content-agent approve ...`) stay refused to the model. Each one goes through the hook command
itself (`sh run-guard.sh`)."""
import re
from pathlib import Path

import pytest
from guardkit import hook, make_site

import guard

PLUGIN = Path(guard.__file__).resolve().parents[1]
DOCS = sorted(path for folder in ("skills", "agents", "references") for path in (PLUGIN / folder).rglob("*.md"))
_COMMAND = re.compile(r"`(!\s*)?(content-agent [^`]+)`")
_PLACEHOLDER = re.compile(r"<[^<>]+>")
FILLED = {  # what the model types for each placeholder of the docs
    "<page-id>": "fadl", "<id>": "fadl", "<ids>": "fadl", "<name>": "Sara", "<gate>": "map",
    "<url>": "https://example.com/fadl", "<folder>": "quran", "<keyword>": "surah al-mulk benefits",
    "<type>": "blog_post", "<format>": "guide", "<pillar-id>": "p1", "<cluster-id>": "c1",
    "<file>": "/tmp/pages.csv", "<file-or-url>": "/tmp/sheet.xlsx", "<status>": "planned",
}
FILL_ANYTHING_ELSE = "x"
MIN_COMMANDS = 60  # the docs hold about a hundred; far fewer means the pattern above stopped matching


def doc_commands() -> list[tuple[bool, str]]:
    """(typed by the person, the command with its placeholders filled in) for every command the docs give."""
    found = {}
    for path in DOCS:
        for person, command in _COMMAND.findall(path.read_text(encoding="utf-8")):
            if "..." in command or "<command>" in command:
                continue
            filled = _PLACEHOLDER.sub(lambda match: FILLED.get(match.group(), FILL_ANYTHING_ELSE), command)
            found[filled] = bool(person) or found.get(filled, False)
    return sorted((person, command) for command, person in found.items())


COMMANDS = doc_commands()


def expected(person: bool, command: str) -> str:
    words = command.split()
    human = any(tuple(words[1:1 + len(path)]) == path for path in guard.HUMAN_ONLY)
    return "deny" if person or human else "ask" if guard.COST_FLAG in words else "allow"


def test_the_docs_still_give_the_commands_this_test_reads():
    assert len(COMMANDS) >= MIN_COMMANDS


@pytest.mark.parametrize("person, command", COMMANDS, ids=[command for _, command in COMMANDS])
def test_every_command_the_docs_give_gets_the_verdict_it_should(tmp_path, person, command):
    niche = make_site(tmp_path) / "quran"
    kind, said = hook(command, niche)
    assert kind == expected(person, command), said


@pytest.mark.parametrize("command", [
    "cd drafts && ls",
    "find . -name '*.md' -newer niche.md",
    "cp drafts/fadl.md /tmp/fadl.md",
    "cat topical-map.json | jq '.pages | length'",
    "content-agent status --json | python3 -c 'import json,sys; print(json.load(sys.stdin))'",
    "grep -rn 'fadl' briefs drafts",
    "mkdir -p imports && cp /tmp/pages.csv imports/",
    "for p in fadl tafsir; do cat drafts/$p.md; done",
    '"${CLAUDE_PLUGIN_ROOT}/bin/content-agent" map show --json',
    "content-agent map show --json # the planned pages",
])
def test_ordinary_commands_around_the_workflow_stay_allowed(tmp_path, command):
    niche = make_site(tmp_path) / "quran"
    assert hook(command, niche)[0] == "allow"
