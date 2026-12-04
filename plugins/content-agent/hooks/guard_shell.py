"""How the guard reads a shell command: its simple commands, the content-agent calls inside it and
the words that name files it could change.

Deliberately approximate. This is a guard against shortcuts an agent might take, not a sandbox: a
command that is built to hide what it does will get through, and a person can always run anything.
Standard library only, and no syntax newer than Python 3.9 (it runs with the machine's own python3).
"""
from __future__ import annotations

import os
import re
import shlex

CLI_NAMES = ("content-agent", "content.py")
PUNCTUATION = frozenset("();<>|&")
QUOTES = "\"'`"
MAX_DEPTH = 2  # how deep `bash -c "bash -c '...'"` is followed
LOOSE_SPAN = 80  # characters after the command name that the loose reading looks at
SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh", "fish", "eval"})
WRAPPERS = frozenset({
    "env", "sudo", "nohup", "time", "timeout", "command", "exec", "xargs", "nice", "uv", "uvx", "npx",
    "python", "python3", "node", "ruby", "perl", "php",
})
READ_ONLY = frozenset({
    "cat", "head", "tail", "less", "more", "bat", "wc", "ls", "stat", "file", "jq", "grep", "egrep", "fgrep",
    "rg", "diff", "cmp", "comm", "shasum", "sha256sum", "md5", "md5sum", "sort", "uniq", "cut", "tr", "column",
    "nl", "echo", "printf", "test", "[", "true", "false", "pwd", "cd", "find", "sed", "awk", "tree", "du", "df",
    "basename", "dirname", "realpath", "readlink", "date", "xxd", "od", "strings",
})
GIT_READ_ONLY = frozenset({
    "diff", "log", "show", "status", "blame", "add", "commit", "ls-files", "grep", "rev-parse", "cat-file",
})
GIT_OPTIONS_WITH_VALUE = ("-C", "-c")
WRITE_FLAGS = {
    "sed": ("-i", "--in-place"),
    "sort": ("-o", "--output"),
    "find": ("-delete", "-exec", "-ok", "-fprint", "-fls"),
}
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_CLI_WORD = re.compile(r"(?<![\w.-])(?:content-agent|content\.py)(?![\w/.-])")
_LOOSE_END = re.compile(r"[;|&\n]")
_LOOSE_WORD = re.compile(r"[\w:./=-]+")
_UNKNOWN_PATH = re.compile(r"[$*?`{]")


def _is_punctuation(token: str) -> bool:
    return bool(token) and set(token) <= PUNCTUATION


def _tokens(command: str) -> list[str] | None:
    """The words and operators of a command line; None when the quoting cannot be read."""
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return None


def simple_commands(command: str) -> list[tuple[list[str], list[str]]] | None:
    """Each simple command as (its words, the files it redirects output into); None when unreadable."""
    tokens = _tokens(command)
    if tokens is None:
        return None
    found: list[tuple[list[str], list[str]]] = []
    words: list[str] = []
    targets: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if not _is_punctuation(token):
            words.append(token)
        elif ">" in token or "<" in token:
            operand = tokens[index] if index < len(tokens) and not _is_punctuation(tokens[index]) else None
            index += 1 if operand is not None else 0
            duplicated = token.endswith("&") and operand is not None and (operand.isdigit() or operand == "-")
            if ">" in token and operand is not None and not duplicated:
                targets.append(operand)
        else:
            found.append((words, targets))
            words, targets = [], []
    found.append((words, targets))
    return [(w, t) for w, t in found if w or t]


def program(words: list[str]) -> tuple[str, list[str]]:
    """The program of a simple command (leading VAR=value assignments dropped) and its arguments."""
    rest = list(words)
    while rest and _ASSIGNMENT.match(rest[0]):
        rest.pop(0)
    if not rest:
        return "", []
    return os.path.basename(rest[0].strip(QUOTES)), rest[1:]


def _is_cli(word: str) -> bool:
    return os.path.basename(word.strip(QUOTES)) in CLI_NAMES


def loose_calls(text: str) -> list[list[str]]:
    """The calls of a text that is not a readable command line (code in another language, broken
    quoting): the words that follow each standalone mention of the command."""
    calls = []
    for match in _CLI_WORD.finditer(text):
        tail = text[match.end():match.end() + LOOSE_SPAN]
        end = _LOOSE_END.search(tail)
        calls.append(_LOOSE_WORD.findall(tail[:end.start()] if end else tail))
    return calls


def _wrapped_calls(args: list[str], depth: int) -> list[list[str]]:
    """The calls a shell or a wrapper program makes: `uv run content.py ...`, `bash -c "..."`."""
    for index, arg in enumerate(args):
        if _is_cli(arg):
            return [args[index + 1:]]
    calls: list[list[str]] = []
    for arg in args:
        if depth < MAX_DEPTH and any(ch.isspace() for ch in arg) and _CLI_WORD.search(arg):
            calls.extend(cli_calls(arg, depth + 1) or loose_calls(arg))
    return calls


def cli_calls(command: str, depth: int = 0) -> list[list[str]]:
    """The arguments of every content-agent invocation in a shell command."""
    parsed = simple_commands(command)
    if parsed is None:
        return loose_calls(command)
    calls: list[list[str]] = []
    for words, _ in parsed:
        name, args = program(words)
        if name in CLI_NAMES:
            calls.append(args)
        elif name in SHELLS or name in WRAPPERS:
            calls.extend(_wrapped_calls(args, depth))
    return calls


def _git_subcommand(args: list[str]) -> str:
    rest = list(args)
    while rest:
        item = rest.pop(0)
        if item in GIT_OPTIONS_WITH_VALUE:
            rest[:1] = []
        elif not item.startswith("-"):
            return item
    return ""


def _reads_only(name: str, args: list[str]) -> bool:
    """True when this program, called this way, can do nothing but read the files it names."""
    if name in CLI_NAMES:
        return True  # the scripts are the legitimate writers
    if name == "git":
        return _git_subcommand(args) in GIT_READ_ONLY
    if name not in READ_ONLY:
        return False
    return not any(arg.startswith(flag) for flag in WRITE_FLAGS.get(name, ()) for arg in args)


def _clean(word: str) -> str:
    word = word.strip(QUOTES)
    return word.split("=", 1)[1] if word.startswith("-") and "=" in word else word


def _moved(cwd: str | None, args: list[str]) -> str | None:
    """The working folder after `cd <dir>`; None when it cannot be known."""
    if not args or cwd is None or _UNKNOWN_PATH.search(args[0]):
        return None
    return os.path.normpath(os.path.join(cwd, os.path.expanduser(args[0])))


def file_mentions(command: str, cwd: str) -> list[tuple[str, bool, str | None]]:
    """(word, could be written, working folder) for every argument and redirect target of a command.

    The working folder follows `cd`; it is None once a `cd` goes somewhere that cannot be read
    from the text. A command line that cannot be parsed counts as writing everything it names.
    """
    parsed = simple_commands(command)
    if parsed is None:
        return [(_clean(word), True, cwd) for word in command.split()]
    found: list[tuple[str, bool, str | None]] = []
    here: str | None = cwd
    for words, targets in parsed:
        name, args = program(words)
        if name == "cd":
            here = _moved(here, args)
            continue
        written = not _reads_only(name, args)
        found += [(_clean(arg), written, here) for arg in args]
        found += [(_clean(target), True, here) for target in targets]
    return found


def unknown_path(word: str) -> bool:
    """True for a word whose real path the guard cannot read (a variable, a glob, a substitution)."""
    return bool(_UNKNOWN_PATH.search(word))
