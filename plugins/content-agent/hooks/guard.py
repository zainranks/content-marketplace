#!/usr/bin/env python3
"""PreToolUse guard of the content-agent plugin.

It keeps four promises of the workflow, whatever the model decides to try:

1. A person's decision is typed by that person. `approve`, `publish`, `map set-status`,
   `brief reclassify`, `brief keep` and `coverage keep` are refused when the model runs them.
2. One agent spends. The DataForSEO tools belong to the seo-researcher agent, the paid commands run
   there or in the main conversation, and a run above the niche's request limit (`--approve-cost`)
   becomes a question to the person.
3. The scripts' files are changed by the scripts: the topical map, the approvals, the spend log, the
   cache and the run state cannot be edited by hand, through the shell or from a line of code.
4. Nobody grades their own work: the writer writes drafts only, and each review file has one author.

Every shell command is read the way the shell would run it (guard_shell.py), and once more with no
comment running on into the next line. A content-agent call with a word the line fills in (a variable,
a substitution, a pattern, the input of xargs) is refused when that word decides its command, or when
the call could be one that is gated (a person's command, one that takes --approve-cost, `map
from-import`): the guard does not evaluate the shell, it asks for the call written plainly. Where a
content-agent call cannot be read word for word at all (it goes through a variable holding the
command, another program's input, a script file or code), the command line as a whole may not name a
command of rule 1. A file counts as named when
the line spells it, and also when the shell or the program would fill it in: a brace list, a pattern
(`quran/*.json`, guard_globs.py), everything below a folder handed to `rm -r`, `mv` or a `find` that
changes things, the name a copied file keeps in the folder it lands in, everything below the place a
copied folder lands (`cp -R`, `rsync -a`, `ditto`), everything below a folder `ln` links to, what a
`find` or `ls` piped into `xargs` lists, and a path counted from a folder option (`git -C DIR`) or from
a `cd` into a pattern that matches one folder. A `$'...'` string is also read decoded. The value of a
variable or a substitution is never worked out: next to a niche folder, a file word that holds one, or
that follows a `cd` the guard cannot follow, is refused.

What it is not: a sandbox. It stops the shortcut an agent takes in one step. It does not see:
- a command prepared over several steps (a script written first and run later, a copy of the launcher
  under another name), or anything a person runs themselves;
- a name that only exists once the line runs, outside a content-agent call's own words: a program name
  joined by the shell (`a=content; "$a-agent"`), names joined by code (`'app' + 'rove'`), the output of
  another command (`cd $(...)`), text that is decoded;
- what a program does to a whole folder it is handed, other than `rm -r`, `mv`, `find` and the folder
  copies above (`git checkout .`, `git clean`, `git reset --hard`, unpacking an archive);
- patterns only one shell knows, a `find` whose tests stand in escaped brackets, and a pattern over
  more files than guard_globs.py looks at: those are judged by the names written on the line.

Input: the hook's JSON on stdin. Output: exit 2 with the reason on stderr to refuse, a JSON `ask`
decision on stdout to ask the person, silence to let the call through. If reading a shell command
fails, the line is judged by the words that stand on it. Any other failure of the guard itself lets
the call through (exit 1 with a note): it must never take a session down.
Standard library only, and no syntax newer than Python 3.9.
"""
from __future__ import annotations

import fnmatch
import itertools
import json
import os
import re
import shlex
import sys
from collections import deque

import guard_globs
import guard_shell

ALLOW, DENY, ASK = "allow", "deny", "ask"
ALLOWED = (ALLOW, "")
DENY_EXIT, SKIPPED_EXIT = 2, 1
PREFIX = "content-agent guard: "
NICHE_FILE = "niche.md"
NICHE_OPTION = "--niche"
VALUE_OPTIONS = (NICHE_OPTION,)  # the options that take a value and can come before the command
COST_FLAG, COST_STEM = "--approve-cost", "--approve"
RECHECK_COMMAND, RECHECK_FLAG, RECHECK_STEM = ("coverage", "audit"), "--recheck-serp", "--recheck"
REPLACE_MAP_COMMAND, REPLACE_FLAG, REPLACE_STEM = ("map", "from-import"), "--replace", "--rep"
RESEARCHER = "seo-researcher"
DFS_TOOLS = "mcp__plugin_content-agent_dataforseo__"
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
LAUNCHER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "content-agent")

HUMAN_ONLY = (
    ("approve",), ("publish",), ("map", "set-status"), ("brief", "reclassify"), ("brief", "keep"),
    ("coverage", "keep"),
)
PAID = (
    ("validate", "run"), ("validate", "onpage"), ("validate", "classify"), ("validate", "ideas"), ("gap", "fetch"),
    ("gap", "onpage"),
    ("brief", "data"),
)
COST_PATHS = (  # the commands that take --approve-cost
    ("validate", "run"), ("validate", "onpage"), ("validate", "ideas"), ("gap", "fetch"), ("gap", "onpage"),
    ("brief", "data"), ("coverage", "audit"),
)
GATED = (*HUMAN_ONLY, *COST_PATHS, REPLACE_MAP_COMMAND)  # one word of these calls can change the verdict
FLAG_START = "-*?["  # a pattern that begins with one of these may match a file named like an option
HEADS = frozenset(path[0] for path in (*HUMAN_ONLY, *PAID, RECHECK_COMMAND) if len(path) > 1)

MAP_WHY = ("content-agent commands write it (map build, gap promote, review finalize, publish). To change a page, "
           "edit its row in decisions/map.csv, have a person approve the map, then run `content-agent map build`")
APPROVALS_WHY = 'an approval exists only when a person types `! content-agent approve <gate> --by "<name>"`'
DECISIONS_WHY = "the folder holds the approvals; edit the decision file you mean (decisions/map.csv, ...) instead"
SPEND_WHY = "the paid commands keep this log"
CACHE_WHY = "it holds what DataForSEO answered; pass --refresh to the command to ask again"
RUNS_WHY = "it is the state of the commands; use the command that owns it (`validate set`, `gap place`, ...)"
DATA_WHY = "`content-agent brief data <page>` writes the research"
CURRENT_WHY = "`content-agent brief data <page>` writes the live page's text"
REVIEW_WHY = "`content-agent review run` and `review finalize` write it"
PACK_WHY = "`content-agent pack <page> --for <role>` writes it for the agent it is for"
OWNED = (
    ("topical-map.json", MAP_WHY), ("decisions", DECISIONS_WHY), ("decisions/approvals.json", APPROVALS_WHY),
    ("spend.jsonl", SPEND_WHY), ("serp-cache", CACHE_WHY), ("serp-cache/*", CACHE_WHY), ("runs", RUNS_WHY),
    ("runs/*", RUNS_WHY), ("briefs/*.data.json", DATA_WHY), ("briefs/*.current.md", CURRENT_WHY),
    ("reviews/*.review.json", REVIEW_WHY),
    ("reviews/*.review.md", REVIEW_WHY), ("reviews/*.reviewed.md", REVIEW_WHY),
    ("packs", PACK_WHY), ("packs/*", PACK_WHY),
)
RESERVED = (("reviews/*.judgments.json", "content-reviewer"), ("reviews/*.factcheck.json", "fact-checker"))
ROLE_SCOPE = {
    "content-writer": ("drafts/*.md",),
    "content-reviewer": ("reviews/*.judgments.json",),
    "fact-checker": ("reviews/*.factcheck.json",),
    "brief-writer": ("briefs/*.brief.json",),
    RESEARCHER: (),
}
FRAGMENTS = (  # names that mean a protected file wherever they stand in a path or in a line of code
    "topical-map.json", "approvals.json", "spend.jsonl", "serp-cache", ".data.json", ".review.json", ".review.md",
    ".judgments.json", ".factcheck.json",
    ".current.md", ".reviewed.md",
)
LIBRARY_PATHS = (  # the library's names for those files (`paths.approvals`, `paths.judgments(page)`)
    "approvals", "topical_map", "spend", "serp_cache", "runs", "brief_data", "brief_current", "review_json",
    "review_md", "judgments", "factcheck", "reviewed_draft", "packs",
)
LIBRARY_COST = "approve_cost"  # the library's form of --approve-cost
OWNED_SAMPLES = (  # one name of each kind of protected file or folder, for judging a pattern by its name
    "topical-map.json", "approvals.json", "spend.jsonl", "page.data.json", "page.current.md", "page.review.json",
    "page.review.md", "page.judgments.json", "page.factcheck.json", "decisions", "runs", "serp-cache",
    "page.reviewed.md", "packs",
)
ROOTED = ("/", "~")  # a path that starts with one of these does not depend on the working folder
MAX_CHILDREN = 256  # the entries of the working folder looked at for a niche folder inside it
_HOME_START = re.compile(r"\A(?:\$HOME|\$\{HOME\}|~)(?=/|\Z)")  # the one variable whose value the guard knows
_FILLED_IN = re.compile(r"[$`]")  # where the part of a word the line fills in begins
_HOME_SET = re.compile(r"(?<![\w${])HOME\b")  # HOME named on its own (`HOME=`, `export HOME`, `read HOME`)
BRACE = "{"
MAX_NICHE_ENTRIES = 10000  # folder entries looked at below a place before it is taken to hold a niche
LONGEST_PATH = 4096  # a longer word, or one with a line break in it, is a text and not a path
# the two folders of the scripts inside a text: `runs/...` anywhere, `.../runs` and `.../decisions` at the end of a path
_FOLDER = re.compile(r"(?<![\w.-])(?:runs|packs)/|/(?:runs|decisions|packs)(?![\w./?=&-])")
_WORD = re.compile(r"[A-Za-z]+(?:[_-][A-Za-z]+)*")
_LIBRARY_PATH = re.compile(r"\.(" + "|".join(LIBRARY_PATHS) + r")\b")

HUMAN_WHY = (
    "`content-agent {name}` records a person's decision under their name, so a person types it. Ask the person "
    "to run this themselves, in this chat with a leading `!` or in their own terminal:\n"
    "  ! {typed}\n"
    "If their shell does not find `content-agent`, the same command with its full path:\n"
    "  ! {full}\n"
    "Do not run it for them and do not record the decision in any other way."
)
HIDDEN_WHY = (
    "this command line reaches content-agent in a way the guard cannot read (through a variable, another "
    "program's input, a script file or code) and it names `{name}`, a command that records a person's decision. "
    "Write every content-agent call plainly, as its own command with its words spelled out. `{name}` itself is "
    "typed by the person: ! content-agent {name} ..."
)
SUBSTITUTIONS_SHOWN = {  # how the message names the word a substitution leaves in a call (`$(` keeps its `$`)
    guard_shell.TICK: "A backtick substitution", "$": "A `$(...)` substitution",
}
UNSETTLED_WHY = (
    "{word} in this content-agent call is filled in when the line runs (a variable, a substitution, a pattern "
    "or the input of xargs), so the guard cannot read which command or options the call ends up with, and it "
    "could be one that records a person's decision, spends above the niche's limit or replaces the map. Write "
    "the call with every word spelled out, as its own command."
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
REPLACE_MAP_WHY = (
    "`map from-import --replace` overwrites decisions/map.csv although a person edited or approved it. Allow it "
    "only if the person chose to replace their map with the approved import."
)
OWNED_WHY = "{rel} is written by the scripts only: {why}."
SHELL_WHY = ("this command could change {rel}, which only the scripts (or the agent that owns it) write. To read "
             "it use the Read tool, `cat`, `jq` or a `content-agent ... --json` command, and pipe that into your "
             "own program when you need one (`cat FILE | python3 -c ...`).")
LOST_WHY = ("the guard cannot tell where `{word}` is (it holds a variable or a substitution, or it follows a `cd` "
            "into a folder the line computes), and next to a niche folder this command could change a file only the "
            "scripts write. Spell the path out, and `cd` only into a folder written out plainly.")
LIBRARY_WHY = ("this code reaches `{name}`, a file of the scripts, through their library, and only the content-agent "
               "commands write it. To read it use the Read tool, `cat`, `jq` or a `content-agent ... --json` command.")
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
    """(niche folder, path inside it) for a file that lives under a folder holding niche.md. Links are
    followed, so a link into a niche folder names the file it points to. None also for a name the
    system cannot look up."""
    try:
        full = os.path.realpath(os.path.join(cwd, os.path.expanduser(raw)))
    except (ValueError, OSError):
        return None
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


def _protected(rel: str) -> bool:
    """True for a path inside a niche folder that the scripts, or one agent alone, write."""
    return bool(_first_match(rel, OWNED) or _first_match(rel, RESERVED))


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


def _takes_value(item: str) -> bool:
    """True for an option that is followed by its value (`--niche DIR`), written in full or shortened
    the way argparse used to accept (`--nic DIR`). `--niche=DIR` is one word and takes nothing."""
    return "=" not in item and any(len(item) > 2 and option.startswith(item) for option in VALUE_OPTIONS)


def command_path(args: list[str]) -> tuple[tuple[str, ...], bool]:
    """(the command path of a content-agent call, e.g. ('map', 'set-status'); True when every word that
    decides it is written out). Options are skipped. The second word is read only where it can matter,
    and a word the shell fills in when it runs makes the path a guess."""
    rest, words, literal = list(args), [], True
    while rest and len(words) < 2:
        item = rest.pop(0)
        value = rest.pop(0) if _takes_value(item) and rest else ""
        literal = literal and not guard_shell.dynamic(item) and not guard_shell.dynamic(value)
        if item.startswith("-"):
            continue
        words.append(item)
        if literal and item not in HEADS:
            break
    return tuple(words), literal


def _flagged(args: list[str], flag: str, stem: str, text: str) -> bool:
    """True when a call carries `flag`: written out or shortened among its words, or anywhere in `text`
    (the command line, given when some of the call's words are filled in by the shell)."""
    names = [arg.split("=", 1)[0] for arg in args]
    return any(len(name) > 2 and flag.startswith(name) for name in names) or (bool(text) and stem in text)


def _gated(path: tuple[str, ...]) -> bool:
    """True for a command path whose call one word can turn into a refusal or a question."""
    return any(path[:len(known)] == known for known in GATED)


def _niche_given(item: str) -> bool:
    """True for `--niche=DIR` (also shortened, `--nic=DIR`): one word that can only name the niche."""
    name, joined, _ = item.partition("=")
    return bool(joined) and len(name) > 2 and NICHE_OPTION.startswith(name)


def _deciding(args: list[str]) -> list[str]:
    """The words of a call that can decide what it does: all but the niche given before the command."""
    rest, kept, started = list(args), [], False
    while rest:
        item = rest.pop(0)
        leading = not started and item.startswith("-")
        if leading and _takes_value(item):
            rest[:1] = []
        elif not (leading and _niche_given(item)):
            started = started or not item.startswith("-")
            kept.append(item)
    return kept


def _may_be_option(word: str) -> bool:
    """True for a word the shell may turn into an option such as --approve-cost: it holds a variable or
    a substitution, or it is a pattern that may match a file named like an option."""
    return guard_shell.dynamic(word) or (guard_globs.wild(word) and word[:1] in FLAG_START)


def _leading(args: list[str]) -> list[tuple[str, bool]]:
    """(word, True for the niche's value) for the options before the command word, with their values."""
    rest, found = list(args), []
    while rest and rest[0].startswith("-"):
        item = rest.pop(0)
        if _takes_value(item) and rest:
            found += [(item, False), (rest.pop(0), True)]
        else:
            found.append((item, _niche_given(item)))
    return found


def _unsettled(args: list[str], splits: bool = False) -> str | None:
    """The word that leaves the verdict on a call open, if one does: a word of its command path the shell
    fills in; a filled-in word before it (an unquoted one may split into a command, `splits`; only a
    quoted niche can do no harm); a filled-in word that may vanish and leave a gated command; or a word
    that may become an option of a gated command. Such a call is refused, not evaluated."""
    path = command_path(args)[0]
    loose = next((word for word in path if guard_shell.dynamic(word) or guard_globs.wild(word)), None)
    loose = loose or next((word for word, niche in _leading(args) if guard_globs.wild(word)
                           or (guard_shell.dynamic(word) and (splits or not niche))), None)
    if loose:
        return loose
    filled = [word for word in args if guard_shell.dynamic(word)]
    if filled and _gated(command_path([word for word in args if word not in filled])[0]):
        return filled[0]
    option = next((word for word in _deciding(args) if _may_be_option(word)), None)
    return option if option and _gated(path) else None


def _call_rule(args: list[str], role: str | None, command: str = "", splits: bool = False) -> tuple[str, str]:
    path, _ = command_path(args)
    human = next((known for known in HUMAN_ONLY if path[:len(known)] == known), None)
    if human:
        tail = shlex.join([arg for arg in args if arg != guard_shell.FED])
        return _deny(HUMAN_WHY.format(name=" ".join(human), typed=f"content-agent {tail}",
                                      full=f"{shlex.quote(LAUNCHER)} {tail}"))
    loose = _unsettled(args, splits)
    if loose:
        return _deny(UNSETTLED_WHY.format(word=SUBSTITUTIONS_SHOWN.get(loose, f"`{loose}`")))
    loose = command if any(guard_shell.dynamic(arg) for arg in args) else ""
    paid = path in PAID or (path == RECHECK_COMMAND and _flagged(args, RECHECK_FLAG, RECHECK_STEM, loose))
    if paid and role not in (None, RESEARCHER):
        return _deny(PAID_WHY.format(name=" ".join(path), role=role))
    if _flagged(args, COST_FLAG, COST_STEM, loose):
        return ASK, COST_WHY
    if path == REPLACE_MAP_COMMAND and _flagged(args, REPLACE_FLAG, REPLACE_STEM, loose):
        return ASK, REPLACE_MAP_WHY
    return ALLOWED


def _words(text: str) -> list[str]:
    """The words of a command line or of code, with `set_status` read as `set-status`."""
    return [word.replace("_", "-") for word in _WORD.findall(text)]


def _named(command: str, words: list[str]) -> tuple[str, ...] | None:
    """The person's command that a command line names: its own word stands on the line (and, for a
    two-word command, its first word appears somewhere, as in `brief_recheck.keep`)."""
    present = set(words)
    return next((path for path in HUMAN_ONLY
                 if path[-1] in present and all(head in command for head in path[:-1])), None)


def _adjacent(words: list[str], pair: tuple[str, ...]) -> bool:
    return any(tuple(words[index:index + len(pair)]) == pair for index in range(len(words)))


def _hidden_rule(command: str, reading: guard_shell.Reading, role: str | None) -> tuple[str, str]:
    """The rule for a command line that reaches content-agent in a way that cannot be read word for
    word: what it may not do is judged by the words that stand anywhere on the line."""
    unread = reading.unread or any(not command_path(list(args))[1] for args in reading.calls)
    if not unread or not guard_shell.mentions(command):
        return ALLOWED
    words = _words(command)
    human = _named(command, words)
    if human:
        return _deny(HIDDEN_WHY.format(name=" ".join(human)))
    paid = next((path for path in PAID if _adjacent(words, path)), None)
    paid = paid or next((path for name, path in guard_shell.WRAPPERS.items() if path in PAID and name in command),
                        None)
    if paid is None and _adjacent(words, RECHECK_COMMAND) and RECHECK_STEM in command:
        paid = RECHECK_COMMAND
    if paid and role not in (None, RESEARCHER):
        return _deny(PAID_WHY.format(name=" ".join(paid), role=role))
    return (ASK, COST_WHY) if COST_STEM in command else ALLOWED


def _library_rule(command: str) -> tuple[str, str]:
    """Code that imports the scripts' library reaches their files by the library's own names, which
    spell no file name: those names are refused, and its form of --approve-cost asks the person."""
    if not guard_shell.uses_library(command):
        return ALLOWED
    found = _LIBRARY_PATH.search(command)
    if found:
        return _deny(LIBRARY_WHY.format(name=found.group(1)))
    return (ASK, COST_WHY) if LIBRARY_COST in command else ALLOWED


def _fragment(word: str, relative: bool) -> str | None:
    """The protected name inside a word that is not a plain, known path: a line of code, a path
    through a variable or a glob, or (`relative`) a path whose folder the text does not give."""
    lowered = word.lower()
    found = next((name for name in FRAGMENTS if name in lowered), None)
    folder = None if found else _FOLDER.search(lowered)
    if folder:
        return folder.group().strip("/")
    if found is None and relative and guard_shell.plain(word) and _first_match(lowered.strip("/"), OWNED):
        return word
    return found


def _is_path(word: str) -> bool:
    """True for a word that can be looked up as one path, written out in the text."""
    return (not word.startswith("-") and not guard_shell.unknown_path(word) and "\n" not in word
            and len(word) <= LONGEST_PATH)


def _is_pattern(word: str) -> bool:
    """True for a word the shell matches against the files that exist, written out in the text."""
    return (guard_globs.wild(word) and not guard_shell.dynamic(word) and not word.startswith("-")
            and "\n" not in word and len(word) <= LONGEST_PATH)


def _real(folder: str) -> str:
    try:
        return os.path.realpath(folder)
    except (ValueError, OSError):
        return folder


def _reached(pattern: str, cwd: str, folders: guard_globs.Folders) -> str | None:
    """The first file of the scripts among the files a pattern reaches. A file is looked up only when
    its real path carries a protected name or when it is a link."""
    real: dict = {}
    for path in guard_globs.matches(pattern, cwd, folders):
        folder, name = os.path.split(path)
        if folder not in real:
            real[folder] = _real(folder)
        if not (_fragment(os.path.join(real[folder], name), relative=False) or os.path.islink(path)):
            continue
        found = niche_path(path, cwd)
        if found and _protected(found[1]):
            return found[1]
    return None


def _owned_form(word: str, cwd: str | None, folders: guard_globs.Folders) -> str | None:
    """The protected file one written-out form of a word names: looked up as a path, matched as a
    pattern against the files that exist, or judged by the names inside it."""
    readable = cwd is not None and _is_path(word)
    found = niche_path(word, cwd) if readable else None
    if found and _protected(found[1]):
        return found[1]
    if readable and guard_shell.plain(word):
        return None
    if cwd is not None and _is_pattern(word):  # the folders it spells were looked at: only its wildcards are guessed
        return _reached(word, cwd, folders) or _fragment(_wild_tail(word), relative=False)
    return _fragment(word, relative=cwd is None)


def _wild_tail(pattern: str) -> str:
    """The part of a pattern from its first wildcard on: `quran/reviews/*.json` gives `*.json`."""
    parts = pattern.split("/")
    first = next((index for index, part in enumerate(parts) if guard_globs.wild(part)), len(parts))
    return "/".join(parts[first:])


def _owned_in_shell(word: str, cwd: str | None, folders: guard_globs.Folders) -> str | None:
    """The file of the scripts (or of one agent) that a shell word names, if it names one: as it
    stands, and with its brace lists written out."""
    if not word:
        return None
    cwd = os.sep if cwd is None and word.startswith(ROOTED) else cwd  # where it stands needs no working folder
    short = "\n" not in word and len(word) <= LONGEST_PATH
    for form in dict.fromkeys([word, *(guard_globs.forms(word) if short else ())]):
        rel = _owned_form(form, cwd, folders)
        if rel:
            return rel
    return None


def _files_rule(reading: guard_shell.Reading) -> tuple[str, str]:
    """Refuses a command that could write to a protected file named in a word it writes to, as the word
    stands. A variable or a substitution in it is never filled in: see `_lost_rule`."""
    folders = guard_globs.Folders()
    for word, here in reading.written:
        rel = _owned_in_shell(word, here, folders)
        if rel:
            return _deny(SHELL_WHY.format(rel=rel))
    return ALLOWED


def _reading(command: str, cwd: str) -> guard_shell.Reading:
    """How the command line reads. If the reader itself fails, the whole line counts as a call that
    could not be read and as a word that is written to: a bug in the reader must not open the gates."""
    try:
        return guard_shell.read(command, cwd)
    except Exception:  # noqa: BLE001 - whatever went wrong, the line is judged by the words on it
        return guard_shell.Reading(unread=True, written=((command, None),))


def _by_name(reading: guard_shell.Reading) -> tuple[str, str]:
    """The files rule when looking at the disk failed: a written word is refused when it carries a
    protected name, or when its last part is a pattern a protected name fits (`*.json`, `**`)."""
    for word, _ in reading.written:
        last = word.rstrip("/").rsplit("/", 1)[-1]
        fits = guard_globs.wild(last) and any(guard_globs.fits(name, last) for name in OWNED_SAMPLES)
        if fits or _fragment(word, relative=True):
            return _deny(SHELL_WHY.format(rel=word))
    return ALLOWED


def _near_niche(cwd: str) -> bool:
    """True when a folder is a niche, lies inside one, or holds one. Past `MAX_CHILDREN` folders it is
    taken to hold one: the guard errs on the side of refusing."""
    if os.path.isfile(os.path.join(cwd, NICHE_FILE)) or niche_path(os.path.join(cwd, NICHE_FILE), cwd):
        return True
    try:
        with os.scandir(cwd) as scan:
            folders = (entry.path for entry in scan if entry.is_dir())
            looked = list(itertools.islice(folders, MAX_CHILDREN + 1))
    except (OSError, ValueError):
        return False
    return len(looked) > MAX_CHILDREN or any(os.path.isfile(os.path.join(path, NICHE_FILE)) for path in looked)


def _unplaced(word: str, here: str | None) -> bool:
    """True for a file word whose place the text does not give: written after a `cd` the guard cannot
    follow, or holding a variable or a substitution (whose value is never guessed). An option and a
    text with spaces in it (a whole line the reader gave up on) are not file words."""
    if not word or word.startswith("-") or any(char.isspace() for char in word) or len(word) > LONGEST_PATH:
        return False
    return guard_shell.dynamic(word) or (here is None and not word.startswith(ROOTED))


def _place_of(word: str, here: str | None, cwd: str, home_set: bool) -> str | None:
    """The folder the fixed start of a word leads to: `/srv/site/$f` is in /srv/site, `"$HOME"/a/$f` in
    ~/a, `$f` in the word's working folder (the line's own when that one is unknown). None when it
    cannot be placed: `$HOME` or `~` on a line that sets HOME, or a pattern in the fixed start."""
    if _HOME_START.match(word):
        if home_set:
            return None
        word = _HOME_START.sub(lambda _: os.path.expanduser("~"), word)
    cut = _FILLED_IN.search(word)
    head = word[:word.rfind("/", 0, cut.start() if cut else len(word)) + 1]
    if guard_globs.wild(head) or BRACE in head:
        return None
    try:
        return os.path.realpath(os.path.join(here or cwd, os.path.expanduser(head)))
    except (ValueError, KeyError, OSError):  # a name the system cannot look up
        return None


def _niche_below(folder: str) -> bool:
    """True when a niche may lie at some depth below a folder: one is found, a folder below cannot be
    read or is reached through a link, or the search runs past `MAX_NICHE_ENTRIES` entries."""
    queue, budget = deque([folder]), MAX_NICHE_ENTRIES
    while queue:
        try:
            with os.scandir(queue.popleft()) as scan:
                entries = list(itertools.islice(scan, budget + 1))
        except (FileNotFoundError, NotADirectoryError):  # nothing is below it
            continue
        except (OSError, ValueError):
            return True
        budget -= len(entries)
        if budget < 0 or any(entry.name == NICHE_FILE or (entry.is_symlink() and entry.is_dir())
                             for entry in entries):
            return True
        queue.extend(entry.path for entry in entries if entry.is_dir(follow_symlinks=False))
    return False


def _lost_rule(reading: guard_shell.Reading, cwd: str, command: str) -> tuple[str, str]:
    """A file word whose place the text does not give (a variable, a substitution, or a `cd` the guard
    cannot follow) is refused when the line starts next to a niche, or when its fixed start cannot be
    placed or leads into, beside or above one. The fixed start only ever adds refusals: what the line
    fills in after it may climb out of it (`..`)."""
    lost = [(word, here) for word, here in reading.written if _unplaced(word, here)]
    if not lost:
        return ALLOWED
    starts_near = _near_niche(cwd)
    home_set = bool(_HOME_SET.search(command))
    for word, here in lost:
        place = _place_of(word, here, cwd, home_set)
        if starts_near or place is None or _near_niche(place) or _niche_below(place):
            return _deny(LOST_WHY.format(word=word))
    return ALLOWED


def _files_verdict(reading: guard_shell.Reading, cwd: str, command: str = "") -> tuple[str, str]:
    """The files rule. A bug in it must not open the gates: the words are then judged by their names,
    and if that fails too the command is refused."""
    try:
        found = _files_rule(reading)
        return found if found[0] == DENY else _lost_rule(reading, cwd, command)
    except Exception:  # noqa: BLE001 - whatever went wrong, the words are judged by their names
        pass
    try:
        return _by_name(reading)
    except Exception:  # noqa: BLE001 - nothing could be judged: refuse rather than let it through
        return _deny(SHELL_WHY.format(rel="a file of the scripts"))


def _verdicts(command: str, cwd: str, role: str | None) -> list:
    reading = _reading(command, cwd)
    verdicts = [_call_rule(list(args), role, command, args in reading.splitting) for args in reading.calls]
    files = _files_verdict(reading, cwd, command)
    return [*verdicts, _hidden_rule(command, reading, role), _library_rule(command), files]


def _readings_of(command: str) -> list[str]:
    """The forms a line is judged in: as written, with its `$'...'` strings decoded, and with no comment
    running on into the next line. Each differs from the text only where the text holds those."""
    decoded = guard_shell.ansi_decoded(command)
    forms = [command, decoded, guard_shell.comments_closed(command), guard_shell.comments_closed(decoded)]
    return list(dict.fromkeys(forms))


def _bash_rule(command: str, cwd: str, role: str | None) -> tuple[str, str]:
    """The line is judged in each of its readings; the strictest verdict wins."""
    verdicts = [verdict for text in _readings_of(command) for verdict in _verdicts(text, cwd, role)]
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
