#!/usr/bin/env python3
"""PreToolUse guard of the content-agent plugin.

It keeps four promises of the workflow, whatever the model decides to try:

1. A person's decision is typed by that person. `approve`, `publish`, `map set-status`,
   `brief reclassify`, `brief keep` and `coverage keep` are refused when the model runs them.
2. One agent spends. The DataForSEO tools belong to the seo-researcher agent, the paid commands run
   there or in the main conversation, and a run above the niche's request limit (`--approve-cost`)
   becomes a question to the person.
3. The scripts' files are changed by the scripts: the topical map, the approvals, the spend log, the
   cache and the run state cannot be edited by hand or through the shell.
4. Nobody grades their own work: the writer writes drafts only, and each review file has one author.

Input: the hook's JSON on stdin. Output: exit 2 with the reason on stderr to refuse, a JSON `ask`
decision on stdout to ask the person, silence to let the call through. Any failure of the guard
itself lets the call through (exit 1 with a note): it must never take a session down.
Standard library only, and no syntax newer than Python 3.9.
"""
from __future__ import annotations

import fnmatch
import json
import os
import shlex
import sys

import guard_shell

ALLOW, DENY, ASK = "allow", "deny", "ask"
ALLOWED = (ALLOW, "")
DENY_EXIT, SKIPPED_EXIT = 2, 1
PREFIX = "content-agent guard: "
NICHE_FILE = "niche.md"
NICHE_OPTION = "--niche"
COST_FLAG = "--approve-cost"
RECHECK_COMMAND, RECHECK_FLAG = ("coverage", "audit"), "--recheck-serp"
RESEARCHER = "seo-researcher"
DFS_TOOLS = "mcp__plugin_content-agent_dataforseo__"
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
LAUNCHER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "content-agent")

HUMAN_ONLY = (
    ("approve",), ("publish",), ("map", "set-status"), ("brief", "reclassify"), ("brief", "keep"),
    ("coverage", "keep"),
)
PAID = (
    ("validate", "run"), ("validate", "onpage"), ("validate", "classify"), ("gap", "fetch"), ("gap", "onpage"),
    ("brief", "data"),
)

MAP_WHY = ("content-agent commands write it (map build, gap promote, review finalize, publish). To change a page, "
           "edit its row in decisions/map.csv, have a person approve the map, then run `content-agent map build`")
APPROVALS_WHY = 'an approval exists only when a person types `! content-agent approve <gate> --by "<name>"`'
SPEND_WHY = "the paid commands keep this log"
CACHE_WHY = "it holds what DataForSEO answered; pass --refresh to the command to ask again"
RUNS_WHY = "it is the state of the commands; use the command that owns it (`validate set`, `gap place`, ...)"
DATA_WHY = "`content-agent brief data <page>` writes the research"
REVIEW_WHY = "`content-agent review run` and `review finalize` write it"
OWNED = (
    ("topical-map.json", MAP_WHY), ("decisions/approvals.json", APPROVALS_WHY), ("spend.jsonl", SPEND_WHY),
    ("serp-cache", CACHE_WHY), ("serp-cache/*", CACHE_WHY), ("runs", RUNS_WHY), ("runs/*", RUNS_WHY),
    ("briefs/*.data.json", DATA_WHY), ("reviews/*.review.json", REVIEW_WHY), ("reviews/*.review.md", REVIEW_WHY),
)
RESERVED = (("reviews/*.judgments.json", "content-reviewer"), ("reviews/*.factcheck.json", "fact-checker"))
ROLE_SCOPE = {
    "content-writer": ("drafts/*.md",),
    "content-reviewer": ("reviews/*.judgments.json",),
    "fact-checker": ("reviews/*.factcheck.json",),
    RESEARCHER: (),
}
DISTINCTIVE_NAMES = ("topical-map.json", "approvals.json", "spend.jsonl")
TRIGGERS = (*guard_shell.CLI_NAMES, "topical-map", "approvals.json", "spend.jsonl", "serp-cache", "runs",
            ".data.json", ".review.", ".judgments.json", ".factcheck.json")

HUMAN_WHY = (
    "`content-agent {name}` records a person's decision under their name, so a person types it. Ask the person "
    "to run this themselves, in this chat with a leading `!` or in their own terminal:\n"
    "  ! {typed}\n"
    "If their shell does not find `content-agent`, the same command with its full path:\n"
    "  ! {full}\n"
    "Do not run it for them and do not record the decision in any other way."
)
PAID_WHY = (
    "`content-agent {name}` spends DataForSEO credit, and the {role} agent does not spend. Paid lookups run in the "
    "seo-researcher agent or in the main conversation: return what you need to your caller instead."
)
MCP_WHY = (
    "the DataForSEO tools belong to the seo-researcher agent (one agent spends credit). Dispatch "
    "`content-agent:seo-researcher` for this lookup, or use the commands that cache and log what they buy "
    "(`content-agent validate ...`, `gap ...`, `brief data ...`)."
)
COST_WHY = (
    "This run is above the niche's request limit and spends DataForSEO credit (--approve-cost). Approve it only "
    "if the estimate the command printed is acceptable."
)
OWNED_WHY = "{rel} is written by the scripts only: {why}."
SHELL_WHY = ("this command could change {rel}, which only the scripts (or the agent that owns it) write. To read "
             "it use the Read tool, `cat`, `jq` or `content-agent map show --json`.")
SCOPE_WHY = ("the {role} agent writes {scope} in a niche folder and nothing else (asked: {rel}). Return what you "
             "found to your caller instead.")
RESERVED_WHY = ("{rel} is written by the {owner} agent only, so that nobody grades a draft they worked on. "
                "Dispatch `content-agent:{owner}` for it.")


def _deny(reason: str) -> tuple[str, str]:
    return DENY, PREFIX + reason


def role_of(agent_type: object) -> str | None:
    """The agent a call comes from: 'seo-researcher' for 'content-agent:seo-researcher'; None in the
    main conversation."""
    name = str(agent_type or "").strip()
    return name.rsplit(":", 1)[-1] or None


def niche_path(raw: str, cwd: str) -> tuple[str, str] | None:
    """(niche folder, path inside it) for a file that lives under a folder holding niche.md."""
    full = os.path.normpath(os.path.join(cwd, os.path.expanduser(raw)))
    current = full
    while True:
        parent = os.path.dirname(current)
        if parent == current:
            return None
        if os.path.isfile(os.path.join(parent, NICHE_FILE)):
            return parent, os.path.relpath(full, parent).replace(os.sep, "/")
        current = parent


def _first_match(rel: str, table: tuple) -> str | None:
    lowered = rel.lower()
    return next((value for pattern, value in table if fnmatch.fnmatchcase(lowered, pattern)), None)


def _write_rule(raw: str, cwd: str, role: str | None) -> tuple[str, str]:
    found = niche_path(raw, cwd)
    if found is None:
        return ALLOWED
    rel = found[1]
    why = _first_match(rel, OWNED)
    if why:
        return _deny(OWNED_WHY.format(rel=rel, why=why))
    scope = ROLE_SCOPE.get(role or "")
    if scope is not None and not any(fnmatch.fnmatchcase(rel.lower(), pattern) for pattern in scope):
        return _deny(SCOPE_WHY.format(role=role, scope=" / ".join(scope) or "no files", rel=rel))
    owner = _first_match(rel, RESERVED)
    if owner and role != owner:
        return _deny(RESERVED_WHY.format(rel=rel, owner=owner))
    return ALLOWED


def subcommand(args: list[str]) -> tuple[str, ...]:
    """The command path of a content-agent call, e.g. ('map', 'set-status'); options are skipped."""
    rest = list(args)
    words: list[str] = []
    while rest and len(words) < 2:
        item = rest.pop(0)
        if item == NICHE_OPTION:
            rest[:1] = []
        elif not item.startswith("-"):
            words.append(item)
    return tuple(words)


def _call_rule(args: list[str], role: str | None) -> tuple[str, str]:
    path = subcommand(args)
    human = next((known for known in HUMAN_ONLY if path[:len(known)] == known), None)
    if human:
        tail = shlex.join(args)
        return _deny(HUMAN_WHY.format(name=" ".join(human), typed=f"content-agent {tail}",
                                      full=f"{shlex.quote(LAUNCHER)} {tail}"))
    paid = path in PAID or (path == RECHECK_COMMAND and RECHECK_FLAG in args)
    if paid and role not in (None, RESEARCHER):
        return _deny(PAID_WHY.format(name=" ".join(path), role=role))
    if COST_FLAG in args:
        return ASK, COST_WHY
    return ALLOWED


def _owned_in_shell(word: str, cwd: str | None) -> str | None:
    """The niche file a shell word names when only the scripts (or one agent) may write it."""
    if not word or word.startswith("-"):
        return None
    if cwd is None or guard_shell.unknown_path(word):
        name = word.rsplit("/", 1)[-1]
        return name if name in DISTINCTIVE_NAMES else None
    found = niche_path(word, cwd)
    if found is None:
        return None
    return found[1] if _first_match(found[1], OWNED) or _first_match(found[1], RESERVED) else None


def _shell_write(command: str, cwd: str) -> str | None:
    for word, written, here in guard_shell.file_mentions(command, cwd):
        rel = _owned_in_shell(word, here) if written else None
        if rel:
            return rel
    return None


def _bash_rule(command: str, cwd: str, role: str | None) -> tuple[str, str]:
    if not any(marker in command for marker in TRIGGERS):
        return ALLOWED
    verdicts = [_call_rule(args, role) for args in guard_shell.cli_calls(command)]
    rel = _shell_write(command, cwd)
    if rel:
        verdicts.append(_deny(SHELL_WHY.format(rel=rel)))
    for kind in (DENY, ASK):
        found = next((verdict for verdict in verdicts if verdict[0] == kind), None)
        if found:
            return found
    return ALLOWED


def decide(event: dict) -> tuple[str, str]:
    """(allow | deny | ask, reason) for one PreToolUse event."""
    tool = str(event.get("tool_name") or "")
    tool_input = event.get("tool_input")
    tool_input = tool_input if isinstance(tool_input, dict) else {}
    cwd = str(event.get("cwd") or os.getcwd())
    role = role_of(event.get("agent_type"))
    if tool.startswith(DFS_TOOLS):
        return ALLOWED if role == RESEARCHER else _deny(MCP_WHY)
    if tool == "Bash":
        return _bash_rule(str(tool_input.get("command") or ""), cwd, role)
    if tool in WRITE_TOOLS:
        path = tool_input.get("file_path") or tool_input.get("notebook_path")
        return _write_rule(str(path), cwd, role) if path else ALLOWED
    return ALLOWED


def main(stdin: object = None, stdout: object = None, stderr: object = None) -> int:
    source, out, err = stdin or sys.stdin, stdout or sys.stdout, stderr or sys.stderr
    try:
        event = json.load(source)
        kind, reason = decide(event) if isinstance(event, dict) else ALLOWED
    except Exception as exc:  # noqa: BLE001 - a broken guard must let the session go on, and say so
        err.write(f"{PREFIX}skipped ({type(exc).__name__}: {exc})\n")
        return SKIPPED_EXIT
    if kind == DENY:
        err.write(reason + "\n")
        return DENY_EXIT
    if kind == ASK:
        decision = {"hookEventName": "PreToolUse", "permissionDecision": ASK, "permissionDecisionReason": reason}
        out.write(json.dumps({"hookSpecificOutput": decision}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
