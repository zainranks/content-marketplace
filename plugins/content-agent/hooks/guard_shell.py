"""How the guard reads a shell command line.

`read()` gives the rules in guard.py what they need: the content-agent calls it could read word for
word, whether content-agent (or its library) is also reached in a way it could not read, the words a
command could write to, and the variables that were given a file name.

It follows the ways a command line usually reaches a program: wrappers (`sudo`, `xargs`, `uv run`),
`sh -c`, substitutions, here-documents, loops and conditions, and it drops comments where the shell
drops them. When it meets something it cannot follow (a variable holding the command, a script file,
code in another language) it says so (`unread`) instead of guessing. It is a reading aid for a guard
against shortcuts, not a shell and not a sandbox: a command built over several steps to hide what it
does gets through, and a person can run anything. It reads a text of any size in time that grows with
the size, and to a fixed depth (`MAX_DEPTH`): the hook that runs it has a time limit, and a guard that
is cut off or fails lets the call through.
Standard library only, and no syntax newer than Python 3.9 (it runs with the machine's own python3).
"""
from __future__ import annotations

import itertools
import os
import re
import shlex
from typing import NamedTuple

import guard_globs

CLI_NAMES = ("content-agent", "content.py")
WRAPPERS = {  # the plugin's scripts that run one fixed command each (skills/*/scripts)
    "classify_serp.py": ("validate", "classify"),
    "cluster_by_serp.py": ("validate", "groups"),
    "semantic_score.py": ("review", "score"),
}
NAMES = (*CLI_NAMES, *WRAPPERS)
LIBRARY = "contentlib"
MARK = ""  # wraps the number of a lifted here-document; a character nobody types
PUNCTUATION = frozenset("();<>|&`")
SEPARATORS = PUNCTUATION | {"\n"}  # a line break outside quotes ends a command, as `;` does
BLANKS = " \t\r"  # what separates the words of one command
TICK = "`"  # a backtick: it opens and closes a substitution; as a word, it stands for what that prints
PIPES = frozenset({"|", "|&"})  # what is printed before one of these is the input of the command after it
CONDITIONS = ("&&", "||")  # whether the command on either side runs depends on the other
QUOTES = "\"'`"
WORD_BREAKS = frozenset(" \t\n;&|)")  # after one of these, or at the very start, a `#` begins a comment
ANSI_QUOTE = "$'"  # a `$'...'` string: the one quoting in which a backslash hides a single quote
STAND_IN = "’"  # what that hidden quote is read as: a character that closes nothing
MAX_DEPTH = 3  # how deep `bash -c "bash -c '...'"` and `$(...)` are followed
SCOPE_IN, SCOPE_OUT = "(", ")"
SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh", "fish"})
STRING_RUNNERS = SHELLS | {"eval"}  # a spaced argument of these is a command line
FEEDERS = frozenset({"xargs", "parallel"})  # they add words from their input to the command they run
FED = "$(the words xargs adds)"  # stands for those words in the call they are added to
SOURCES = frozenset({"source", "."})
DATA_SINKS = frozenset({"tee"})  # they store what they are fed, they do not run it
MOVES = frozenset({"cd", "pushd"})
LEAVE = "popd"  # back to a folder the text does not name
BEFORE_A_COMMAND = frozenset({"if", "then", "else", "elif", "do", "while", "until", "!", "{", "time"})
NAMES_AND_VALUES = frozenset({  # shell words followed by names and values: no program to run, no file to change
    "for", "select", "case", "in", "esac", "fi", "done", "}", "export", "local", "declare", "typeset", "readonly",
    "unset", "alias", "set", "shift", "return", "exit", "break", "continue", "read", "wait", "sleep", ":",
})
LOOPS = ("for", "select")
VARIABLE_CHANGERS = frozenset({  # they set or unset variables in ways the guard does not follow
    "read", "unset", "declare", "typeset", "local", "eval", "mapfile", "readarray", "getopts", "source", ".",
})
READ_ONLY = frozenset({
    "cat", "head", "tail", "less", "more", "bat", "wc", "ls", "stat", "file", "jq", "grep", "egrep", "fgrep",
    "rg", "diff", "cmp", "comm", "shasum", "sha256sum", "md5", "md5sum", "sort", "uniq", "cut", "tr", "column",
    "nl", "echo", "printf", "test", "[", "true", "false", "pwd", "find", "sed", "awk", "tree", "du", "df",
    "basename", "dirname", "realpath", "readlink", "date", "xxd", "od", "strings",
})
GIT_READ_ONLY = frozenset({
    "diff", "log", "show", "status", "blame", "add", "commit", "ls-files", "grep", "rev-parse", "cat-file",
})
GIT_OPTIONS_WITH_VALUE = ("-C",)
GIT_CONFIG_OPTION = "-c"
WRITE_FLAGS = {
    "sed": ("-i", "--in-place"),
    "sort": ("-o", "--output"),
    "find": ("-delete", "-exec", "-ok", "-fprint", "-fls"),
}
WRITE_MARKS = {"awk": ("system", "getline", "|", ">")}  # in its program text: it runs or writes something
FIND, REMOVER, MOVER, LINKER = "find", "rm", "mv", "ln"
LISTERS = frozenset({FIND, "ls"})  # what they print is a list of files, which `xargs` can hand on
FEEDER_VALUED = frozenset({"-I", "-n", "-P", "-L", "-s", "-E", "-d", "-a", "-J", "-R", "-S", "-j"})  # take a value
FEEDER_FLAGS = frozenset({  # the long options of xargs that take no value
    "--null", "--no-run-if-empty", "--verbose", "--interactive", "--exit", "--open-tty", "--show-limits",
})
PREFIXES = frozenset({  # programs that run the command after them (with their options and values)
    "sudo", "env", "nice", "nohup", "time", "command", "stdbuf", "timeout", "ionice", "caffeinate", "doas",
})
COPIERS = frozenset({"cp", MOVER, "install", "ln", "rsync", "ditto"})  # what they put in a folder keeps its name
REACHERS = frozenset({FIND, REMOVER, *COPIERS})  # they reach files that the line does not name
RECURSIVE_OPTION = "--recursive"
ARCHIVE_OPTION = "--archive"  # `cp -a`, `rsync -a`: folders with everything in them
FOLDER_COPIERS = frozenset({"cp", "rsync"})  # they take whole folders when told to
CONTENTS_COPIER = "ditto"  # it always copies what is inside its source folders
BELOW = "**"  # in a pattern: the folders at any depth
FIND_NAMES = ("-name", "-iname")  # followed by the pattern of the names `find` keeps
FIND_NOT = ("!", "-not")
FIND_RUNS = ("-exec", "-execdir", "-ok", "-okdir")  # followed by a program `find` runs on what it finds
FIND_REMOVES = "-delete"
FOLDER_OPTIONS = ("-C", "--directory", "--cwd", "--chdir", "--work-tree")  # `-C DIR`: the program works in DIR
FOLDER_SHORT = "-C"  # also written in one word: `make -Cbuild`
MAX_FOLDERS = 8  # the folder options followed for one program; beyond that its words are judged by their names
_ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)\Z", re.S)
_CLI_WORD = re.compile(r"(?<![\w.-])(?:" + "|".join(re.escape(name) for name in NAMES) + r")(?![\w/.-])")
_LIBRARY_WORD = re.compile(r"(?<![\w/.=-])contentlib(?![\w/-])")
_DYNAMIC = re.compile(r"[$`]")
_UNKNOWN_PATH = re.compile(r"[$*?`{]")
_PLAIN = re.compile(r"[\w@%+:./~-]+\Z")
_CONTINUATION = re.compile(r"(?<!\\)((?:\\\\)*)\\\n")
_VARIABLE = re.compile(r"\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)\})")  # `$NAME` and `${NAME}`
BRACE = "{"
_QUOTING = re.compile(  # what quoting hides, read left to right, and the expansions it leaves outside
    r"\\.|\$'(?:[^'\\]|\\.)*'|'[^']*'|\"(?:[^\"\\]|\\.)*\"|\$[A-Za-z_{(0-9@*#?!$-]|`", re.S)
_COMMENT_START = re.compile(r"(?:^|[\s;&|()])#")  # a `#` that starts a word: a comment, outside quotes
_BACKTICKS = re.compile(r"(?<!\\)`([^`]*)(?<!\\)`")
_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(?:(['\"])([^'\"\n]+)\1|(\\?)([A-Za-z_][\w.-]*))")
_MARKED = re.compile(MARK + r"(\d+)" + MARK + r"\Z")
_SPECIAL = re.compile(r"[#'\"\\]")
_FIND_SWITCH = re.compile(r"-[HLPEXdsx]\Z")  # the switches that stand before the folders `find` starts from
_ANSI = re.compile(r"(?<!\\)\$'((?:[^'\\]|\\.)*)'", re.S)
_ESCAPE = re.compile(r"\\(?:([abeEfnrtv\\'\"?])|([0-7]{1,3})|x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})"
                     r"|U([0-9A-Fa-f]{1,8})|c(.))", re.S)
SIMPLE_ESCAPES = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t",
                  "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?"}
CONTROL_MASK = 0x1F  # `\cX` is X with only its five low bits kept
OCTAL, HEX = 8, 16


class Reading(NamedTuple):
    """What one command line does, as far as the guard's rules are concerned."""

    calls: tuple = ()  # the arguments of each content-agent call that could be read word for word
    unread: bool = False  # content-agent or its library is also reached in a way that could not be read
    written: tuple = ()  # (word, working folder or None) for every word a command could write to
    named: tuple = ()  # (variable, word, working folder or None) for every variable given a value
    claimed: frozenset = frozenset()  # the here-documents that a command reads
    splitting: tuple = ()  # the calls read from a text with an unquoted expansion: a filled-in word may split


class Command(NamedTuple):
    """One simple command: its words, the files it redirects output into and the text it is fed."""

    words: list
    targets: list
    feeds: list  # (text, True when the shell does not expand it) per here-document or here-string
    source: tuple = ()  # the words of the commands whose output a pipe feeds into this one
    conditional: bool = False  # it stands next to `&&` or `||`: whether it runs depends on another


def dynamic(word: str) -> bool:
    """True for a word the shell fills in when it runs (a variable, a substitution)."""
    return bool(_DYNAMIC.search(word))


def unknown_path(word: str) -> bool:
    """True for a word whose real path cannot be read from the text (a variable, a glob, a substitution)."""
    return bool(_UNKNOWN_PATH.search(word))


def plain(word: str) -> bool:
    """True for a word that can only be a path or a name: no spaces, quotes, brackets or operators."""
    return bool(_PLAIN.match(word))


def uses_library(text: str) -> bool:
    """True when a text names the scripts' library (`from contentlib import ...`)."""
    return bool(_LIBRARY_WORD.search(text))


def mentions(text: str) -> bool:
    """True when a text names the command line or imports its library."""
    return bool(_CLI_WORD.search(text)) or uses_library(text)


def _unescaped(match: re.Match) -> str:
    simple, octal, byte, short, long, control = match.groups()
    if simple:
        return SIMPLE_ESCAPES[simple]
    if control:
        return chr(ord(control) & CONTROL_MASK)
    try:
        return chr(int(octal, OCTAL) if octal else int(byte or short or long, HEX))
    except (ValueError, OverflowError):  # past the last character there is: bash leaves it too
        return match.group()


def ansi_decoded(text: str) -> str:
    """The text with each `$'...'` string replaced by what bash makes of it (`$'\\x61'` is `a`), quoted
    for the shell. Found by pattern, so a `$'` inside another quote is decoded too: the guard reads
    this form beside the text itself, never instead of it."""
    return _ANSI.sub(lambda match: shlex.quote(_ESCAPE.sub(_unescaped, match.group(1))), text)


def _braced(token: str) -> list[str]:
    """The words a token stands for once its brace lists are written out (`{approve,map}` is two words).
    A token with a space in it is a quoted text, which the shell leaves alone."""
    return [token] if _spaced(token) else guard_globs.forms(token)


def splits(text: str) -> bool:
    """True when a text holds a `$` expansion or a backtick outside quotes: the shell splits what it
    gives into several words, or drops it. A quote that never closes leaves the rest counted as outside."""
    return any(found.group()[0] in "$`" and not found.group().startswith(ANSI_QUOTE)
               for found in _QUOTING.finditer(text))


def _merged(readings: list) -> Reading:
    return Reading(
        calls=tuple(call for reading in readings for call in reading.calls),
        splitting=tuple(call for reading in readings for call in reading.splitting),
        unread=any(reading.unread for reading in readings),
        written=tuple(item for reading in readings for item in reading.written),
        named=tuple(item for reading in readings for item in reading.named),
        claimed=frozenset().union(*(reading.claimed for reading in readings)),
    )


def _is_punctuation(token: str) -> bool:
    return bool(token) and set(token) <= SEPARATORS


def _tokens(text: str) -> list[str] | None:
    """The words and operators of a command line; None when its quoting cannot be read. A line break
    outside quotes ends a command; inside quotes it stays in the word (a script for `sh -c` keeps its
    lines, so a comment in it ends where the shell ends it)."""
    lexer = shlex.shlex(text, posix=True, punctuation_chars="".join(sorted(SEPARATORS)))
    lexer.whitespace = BLANKS
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return None


def comments_closed(text: str) -> str:
    """The text with the backslash taken off the end of every line that holds a comment: in the shell a
    comment ends at its line, and a backslash inside it continues nothing (`echo x #\\` then a new line
    runs the next line). Found without reading quotes, so a `#` inside a string counts too: the guard
    reads this form beside the text itself, never instead of it."""
    lines = text.replace("\r\n", "\n").split("\n")
    return "\n".join(line[:-1] if _continued_comment(line) else line for line in lines)


def _continued_comment(line: str) -> bool:
    slashes = len(line) - len(line.rstrip("\\"))
    return slashes % 2 == 1 and bool(_COMMENT_START.search(line))


def _joined(command: str) -> str:
    """The command with its line continuations (a backslash that is not itself escaped, then a new line) removed."""
    return _CONTINUATION.sub(lambda match: match.group(1), command.replace("\r\n", "\n"))


def _special(text: str, at: int, quote: str, before: str) -> tuple[str, int, str]:
    """(what the quote, backslash or `#` at `at` is read as, how many characters it takes, the quote
    that is open after it)."""
    char, pair = text[at], text[at:at + 2]
    if char == "\\" and quote != "'" and len(pair) == 2:
        return (STAND_IN if quote == ANSI_QUOTE and pair == "\\'" else pair), 2, quote
    if char not in "'\"":
        return char, 1, quote  # a `#` inside a word or a quote, a backslash that escapes nothing
    if not quote:
        return char, 1, ANSI_QUOTE if char == "'" and before == "$" else char
    return char, 1, "" if char == quote[-1] else quote


def uncommented(text: str) -> str:
    """The text the way the shell reads it once its comments are gone: a `#` that starts a word outside
    every quote hides the rest of its line. A quote inside a comment therefore opens nothing, and the
    backslashed quote of a `$'...'` string is not taken for its end."""
    kept: list[str] = []
    quote, index, escaped_end = "", 0, -1
    while index < len(text):
        found = _SPECIAL.search(text, index)
        at = found.start() if found else len(text)
        kept.append(text[index:at])
        if not found:
            break
        before = "\n" if at == 0 else "" if at == escaped_end else text[at - 1]
        if text[at] == "#" and not quote and before in WORD_BREAKS:
            end = text.find("\n", at)
            index = len(text) if end < 0 else end
            continue
        piece, taken, quote = _special(text, at, quote, before)
        kept.append(piece)
        index = at + taken
        escaped_end = index if taken > 1 else escaped_end
    return "".join(kept)


def _lifted(command: str) -> tuple[str, list]:
    """The command without the bodies of its here-documents (each `<<WORD` becomes `<< <mark>`), and the
    bodies as (text, True when the delimiter is quoted: the shell then leaves the text alone).

    Found by pattern, before any quoting is read: a `<<WORD` that turns out to sit inside a string is
    never claimed by a command, and `read()` then treats its lines as the commands they really are.
    """
    lines = command.split("\n")
    kept: list[str] = []
    bodies: list = []
    index = 0
    while index < len(lines):
        line, index = lines[index], index + 1
        pieces, last = [], 0
        for match in _HEREDOC.finditer(line):
            delimiter = match.group(2) or match.group(4)
            end = next((at for at in range(index, len(lines)) if lines[at].strip() == delimiter), len(lines))
            pieces += [line[last:match.start()], f"<< {MARK}{len(bodies)}{MARK}"]
            bodies.append(("\n".join(lines[index:end]), bool(match.group(1) or match.group(3))))
            index, last = end + 1, match.end()
        kept.append("".join(pieces) + line[last:])
    return "\n".join(kept), bodies


def _closing(text: str, index: int) -> int:
    """Where the bracket opened just before `index` closes (the end of the text when it never does)."""
    depth = 1
    while index < len(text):
        depth += {"(": 1, ")": -1}.get(text[index], 0)
        if depth == 0:
            return index
        index += 1
    return index


def _substitutions(word: str) -> list[str]:
    """The command lines inside the `$(...)` and the backticks of one word. The shell runs them unless
    the word was in single quotes, which cannot be told once the quotes are gone: all are read."""
    found: list[str] = []
    start = word.find("$(")
    while start >= 0:
        end = _closing(word, start + 2)
        found.append(word[start + 2:end])
        start = word.find("$(", end)
    return found + [match.group(1) for match in _BACKTICKS.finditer(word)]


def _redirected(token: str, operand: str | None, bodies: list) -> tuple[str, object]:
    """What a redirection does: ("feed", number of a lifted here-document), ("string", a here-string),
    ("target", the file output goes into) or ("", None) for one that only reads."""
    if operand is None:
        return "", None
    marked = _MARKED.match(operand)
    if token == "<<" and marked and int(marked.group(1)) < len(bodies):
        return "feed", int(marked.group(1))
    if token == "<<<":
        return "string", operand
    duplicated = token.endswith("&") and (operand.isdigit() or operand == "-")
    return ("target", operand) if ">" in token and not duplicated else ("", None)


def _ticks(token: str, ticked: bool) -> tuple[bool, bool]:
    """(True when a backtick substitution opens in a punctuation token, whether one is open after it)."""
    opened = False
    for char in token:
        if char == TICK:
            opened, ticked = opened or not ticked, not ticked
    return opened, ticked


def _commands(tokens: list[str], bodies: list) -> tuple[list[Command], frozenset]:
    """The simple commands of a token list, with a one-word command for every `(` and `)` (a subshell
    keeps its `cd` to itself), and the numbers of the here-documents they read. A command a backtick
    substitution opens inside keeps a backtick word in its place, as `$(` keeps its `$`: what the
    substitution prints (or nothing) stands there, and the words after it are not read as its own."""
    found: list[Command] = []
    claimed: set[int] = set()
    words, targets, feeds, source, ticked, guarded = [], [], [], (), False, False
    index = 0
    while index < len(tokens):
        token, index = tokens[index], index + 1
        if not _is_punctuation(token):
            words += _braced(token)
            continue
        opened, ticked = _ticks(token, ticked)
        scopes = [char for char in token if char in (SCOPE_IN, SCOPE_OUT)]
        if scopes or opened or TICK in token or not ("<" in token or ">" in token):
            words = [*words, TICK] if opened and words else words
            joins = any(condition in token for condition in CONDITIONS)
            found += [Command(words, targets, feeds, source, guarded or joins),
                      *(Command([char], [], []) for char in scopes)]
            source = (*source, *words) if token.strip() in PIPES else ()  # the whole pipe; `|` may end its line
            words, targets, feeds, guarded = [], [], [], joins
            continue
        operand = tokens[index] if index < len(tokens) and not _is_punctuation(tokens[index]) else None
        index += operand is not None
        kind, value = _redirected(token, operand, bodies)
        claimed |= {value} if kind == "feed" else set()
        feeds += [bodies[value]] if kind == "feed" else [(value, False)] if kind == "string" else []
        targets += [value] if kind == "target" else []
    found.append(Command(words, targets, feeds, source, guarded))
    return [command for command in found if command.words or command.targets or command.feeds], frozenset(claimed)


def _name(word: str) -> str:
    return os.path.basename(word.strip(QUOTES))


def _call(word: str, args: list[str]) -> list[str] | None:
    """The arguments of the content-agent call that a word starts, None when it starts none. The word
    is the command line itself (its name or a path to it, nothing else) or one of the plugin's scripts
    that wrap a fixed command, which is then read as that command."""
    name = _name(word)
    if "=" in word or name not in NAMES:
        return None
    return [*WRAPPERS.get(name, ()), *args]


def _spaced(word: str) -> bool:
    return any(char.isspace() for char in word)


def _clean(word: str) -> str:
    word = word.strip(QUOTES)
    return word.split("=", 1)[1] if word.startswith("-") and "=" in word else word


def _leading(words: list[str]) -> tuple[list, list[str]]:
    """(the VAR=value pairs before the program, the program and its arguments). The shell words that
    only introduce a command (`then`, `do`, `!`, `{` ...) are dropped."""
    values: list = []
    rest = list(words)
    while rest:
        assignment = _ASSIGNMENT.match(rest[0])
        if assignment:
            values.append((assignment.group(1), assignment.group(2)))
        elif rest[0] not in BEFORE_A_COMMAND:
            break
        rest.pop(0)
    return values, rest


def _git_subcommand(args: list[str]) -> str:
    """The git command being run; "" when a configuration is passed on the command line (`-c`), since a
    configuration can name a program for git to run."""
    rest = list(args)
    while rest:
        item = rest.pop(0)
        if item.startswith(GIT_CONFIG_OPTION):
            return ""
        if item in GIT_OPTIONS_WITH_VALUE:
            rest[:1] = []
        elif not item.startswith("-"):
            return item
    return ""


def _spliced(tokens: list[str]) -> bool:
    """True when an unquoted `$(...)` or a pair of backticks names the command line: what it prints
    becomes words of the command around it (`$(which content-agent) ...`), and those cannot be read."""
    depth, ticked = 0, False
    for index, token in enumerate(tokens):
        if not _is_punctuation(token):
            if (depth or ticked) and mentions(token):
                return True
            continue
        if depth or (index and tokens[index - 1].endswith("$")):
            depth += token.count(SCOPE_IN)
        depth = max(0, depth - token.count(SCOPE_OUT))
        ticked = ticked != (token.count("`") % 2 == 1)
    return False


def only_text(name: str, args: list[str]) -> bool:
    """True for a program that, called this way, only prints or searches: it runs nothing it is given
    and writes to none of the files it names."""
    if name == "git":
        return _git_subcommand(args) in GIT_READ_ONLY
    if name not in READ_ONLY:
        return False
    flagged = any(arg.startswith(flag) for flag in WRITE_FLAGS.get(name, ()) for arg in args)
    marked = any(mark in arg for mark in WRITE_MARKS.get(name, ()) for arg in args)
    return not flagged and not marked


def _moved(here: str | None, args: list[str], known: dict | None = None) -> str | None:
    """The working folder after `cd <dir>`; None when it cannot be known. A variable the line gave one
    value is filled in (`d=runs; cd $d`), and a pattern that matches one folder is that folder
    (`cd ru*`): the shell does the same before `cd` runs."""
    target = next((arg for arg in args if not arg.startswith("-")), None)
    target = _given(target, known or {}) if target is not None and here is not None else None
    if target is not None and guard_globs.wild(target) and not dynamic(target) and BRACE not in target:
        target = _only_folder(target, here)
    if target is None or unknown_path(target):
        return None
    try:
        return os.path.normpath(os.path.join(here, os.path.expanduser(target)))
    except ValueError:  # a name the system cannot look up
        return None


def _given(word: str, known: dict) -> str:
    """A word with the variables the line gave a single value filled in; the others stay as they are."""
    def value(found: re.Match) -> str:
        given = known.get(found.group(1) or found.group(2))
        return given if isinstance(given, str) else found.group()
    return _VARIABLE.sub(value, word)


def _only_folder(pattern: str, here: str) -> str | None:
    """The one folder a pattern matches from `here`; None when it matches none, a file or several."""
    found = guard_globs.matches(pattern, here, guard_globs.Folders())
    return found[0] if len(found) == 1 and os.path.isdir(found[0]) else None


def _changes_variables(command: Command) -> bool:
    """True for a command that gives variables values the line does not spell as `NAME=value`
    (`read`, `printf -v`, `eval`, `declare` ...): after one, no value the line gave can be relied on."""
    _, rest = _leading(command.words)
    name = _name(rest[0]) if rest else ""
    return name in VARIABLE_CHANGERS or (name == "printf" and any(arg.startswith("-v") for arg in rest[1:]))


def _sets_only(command: Command) -> bool:
    """True for a command that only gives variables a value (`d=runs`, `export d=runs`, a loop head):
    `d=runs cd $d` gives `d` to `cd` alone, after the shell has filled in `$d`."""
    _, rest = _leading(command.words)
    return not rest or _name(rest[0]) in NAMES_AND_VALUES


def _known(known: dict, named: tuple, sure: bool) -> dict:
    """The values the line has given its variables so far. Only a plain assignment that always runs at
    the top level (`sure`) gives a value that can be relied on, and only the first one: a variable given
    a value twice, in a loop, in a subshell or after `&&` / `||` has none."""
    given: dict = {}
    for variable, value, _ in named:
        reliable = sure and variable not in known and given.get(variable, value) == value
        given[variable] = value if reliable else None
    return {**known, **given}


def _names(name: str, args: list[str], here: str | None) -> tuple:
    """The variables a shell word gives a value: the loop variable with each word of its list, or
    every NAME=value among the arguments."""
    if name in LOOPS and "in" in args:
        return tuple((args[0], _clean(word), here) for word in args[args.index("in") + 1:])
    pairs = [_ASSIGNMENT.match(arg) for arg in args]
    return tuple((pair.group(1), _clean(pair.group(2)), here) for pair in pairs if pair)


def _expanded(feeds: list, here: str | None, depth: int) -> list[Reading]:
    """The substitutions the shell runs inside here-documents whose delimiter is not quoted."""
    return [read(inner, here, depth + 1) for text, literal in feeds if not literal for inner in _substitutions(text)]


def _fed(name: str, feeds: list, here: str | None, depth: int) -> list[Reading]:
    """What here-documents and here-strings add: commands for a shell, data for a tool that stores
    them, and for any other program a text in another language (checked for the names in it)."""
    if name in SHELLS:
        return [read(text, here, depth + 1) for text, _ in feeds]
    if name in DATA_SINKS:
        return _expanded(feeds, here, depth)
    return [Reading(unread=mentions(text), written=((text, here),)) for text, _ in feeds]


def _reached(name: str, rest: list[str], scripts: list[str], here: str | None, depth: int, bodies: list) -> Reading:
    """The content-agent calls a program makes through its own words: `uv run content.py ...`,
    `find -exec content-agent ...`, `watch "content-agent ..."`, code that names it."""
    carried = next((index for index, word in enumerate(rest) if index and _call(word, []) is not None), None)
    found = []
    if carried is not None:
        fed = [FED] if name in FEEDERS else []
        found.append(Reading(calls=(_call(rest[carried], [*rest[carried + 1:], *fed]),), unread=name in FEEDERS))
    for word in rest[:carried]:
        if word in scripts or not mentions(word):
            continue
        inner = _read(word, here, depth + 1, bodies) if _spaced(word) else Reading(unread=True)
        found.append(Reading(calls=inner.calls, unread=inner.unread or not inner.calls or dynamic(word)))
    return _merged(found)


def _recursive(args: list[str]) -> bool:
    """True when `rm` is told to take folders with everything in them (`-r`, `-Rf`, `--recursive`)."""
    short = [arg for arg in args if arg.startswith("-") and not arg.startswith("--")]
    return RECURSIVE_OPTION in args or any("r" in arg.lower() for arg in short)


def _find_reach(args: list[str], handed: bool = False) -> list[str]:
    """The files a `find` reaches when it deletes them or hands them to a program that does more than
    print (`handed`: its list goes to such a program through a pipe), as patterns: each name it asks
    for (every name, when it asks for none or for all but some) at any depth below each folder it
    starts from."""
    runs = [index for index, arg in enumerate(args[:-1]) if arg in FIND_RUNS]
    quiet = all(only_text(_name(args[index + 1]), args[index + 2:]) for index in runs)
    if not handed and FIND_REMOVES not in args and quiet:
        return []
    starts = itertools.takewhile(lambda arg: arg and not arg.startswith("-") and arg not in FIND_NOT,
                                 itertools.dropwhile(_FIND_SWITCH.match, args))
    names = [args[index + 1] for index, arg in enumerate(args[:-1]) if arg in FIND_NAMES]
    if not names or any(arg in FIND_NOT for arg in args):
        names = ["*"]
    return [f"{start.rstrip('/')}/{BELOW}/{name}" for start in (list(starts) or ["."]) for name in names]


def _taken(name: str, args: list[str], given: list[str]) -> list[str]:
    """What a program takes whole, with everything below it: what `mv` moves, what `rm -r` removes, and
    what `ln` links to (a link to a folder opens every file in it under a new name)."""
    if name == MOVER:
        return given[:-1]
    if name == LINKER:
        return given[:-1] if len(given) > 1 else given
    return given if name == REMOVER and _recursive(args) else []


def _piped_reach(source: tuple, rest: list[str]) -> list[str]:
    """The files `xargs` (also behind `sudo`, `env`, `nice` ...) hands to a program that does more than
    print, as patterns: what a `find` anywhere earlier in the pipe finds, everything below the folders an
    `ls` lists. Fed by anything else, its input is unknown: every word of the pipe, and everything below
    the working folder, counts as reached."""
    at = next((index for index, word in enumerate(rest) if _name(word) in FEEDERS), None)
    if at is None or only_text(_name(rest[0]), rest[1:]):
        return []
    if not all(_prefix(word) for word in rest[:at]):  # an unknown program may run xargs on the pipe's input
        return [*source, f"./{BELOW}"] if source else []
    if all(not program or only_text(_name(program[0]), program[1:]) for program in _fed_programs(rest[at:])):
        return []
    lister = next((index for index, word in enumerate(source) if _name(word) in LISTERS), None)
    if lister is None:
        return [*source, f"./{BELOW}"]
    name, args = _name(source[lister]), list(source[lister + 1:])
    if name == FIND:
        return _find_reach(args, handed=True)
    return [f"{folder.rstrip('/')}/{BELOW}" for folder in [arg for arg in args if not arg.startswith("-")] or ["."]]


def _prefix(word: str) -> bool:
    """True for a word that may stand before the program a command runs: a wrapper, its option or value."""
    return _name(word) in PREFIXES or word.startswith("-") or "=" in word or word.isdigit()


def _fed_programs(rest: list[str]) -> list[list[str]]:
    """The programs `xargs` may run, each with its own words: what follows its options. After a long
    option it does not know, the program may be the next word or the one after (the option's value)."""
    found, index = [], 1
    while index < len(rest) and rest[index].startswith("-"):
        word = rest[index]
        unknown = word.startswith("--") and "=" not in word and word not in FEEDER_FLAGS
        if unknown:
            found.append(rest[index + 1:])
        index += 2 if unknown or word in FEEDER_VALUED else 1
    return [*found, rest[index:]]  # an empty one: xargs runs `echo`


def _reach(words: list[str]) -> list[str]:
    """The files a program reaches without naming them, as patterns: everything below what `rm -r`, `mv`
    and `ln` are handed, what a `find` that changes things finds, and the name a copied file gets in the
    folder it lands in. The program is looked for behind `sudo`, `env`, `git` and the like."""
    at = next((index for index, word in enumerate(words) if _name(word) in REACHERS), None)
    if at is None:
        return []
    name, args = _name(words[at]), words[at + 1:]
    if name == FIND:
        return _find_reach(args)
    given = [arg for arg in args if arg and not arg.startswith("-")]
    reach = [f"{arg.rstrip('/')}/{BELOW}" for arg in _taken(name, args, given)]
    if name in COPIERS and len(given) > 1:
        target = given[-1].rstrip("/") or "/"
        reach += [f"{target}/{os.path.basename(arg.rstrip('/'))}" for arg in given[:-1]]
        if _copies_folders(name, args):
            reach += [_landing(name, arg, target) for arg in given[:-1]]
    return reach


def _copies_folders(name: str, args: list[str]) -> bool:
    """True for a copy that takes folders with everything in them (`cp -R`, `cp -a`, `rsync -a`, `ditto`)."""
    short = [arg for arg in args if arg.startswith("-") and not arg.startswith("--")]
    archive = ARCHIVE_OPTION in args or any("a" in arg for arg in short)
    return name == CONTENTS_COPIER or (name in FOLDER_COPIERS and (_recursive(args) or archive))


def _landing(name: str, source: str, target: str) -> str:
    """Everything a copied folder may replace, as a pattern: below the target itself when what is inside
    the folder is copied (`ditto`, or a source that ends in `/`), below the folder's copy otherwise."""
    if name == CONTENTS_COPIER or source.endswith("/"):
        return f"{target}/{BELOW}"
    return f"{target}/{os.path.basename(source.rstrip('/'))}/{BELOW}"


def _folders(args: list[str], here: str | None) -> list:
    """The folders a program is told to work in (`git -C DIR`, `tar --directory=DIR`, `make -CDIR`), each
    counted from the one before. None stands for a folder that cannot be known, and for the ones past
    the first `MAX_FOLDERS`."""
    found: list = []
    at = here
    for index, arg in enumerate(args):
        option, joined, attached = arg.partition("=")
        if option in FOLDER_OPTIONS:
            value = attached if joined else args[index + 1] if index + 1 < len(args) else ""
        else:
            value = arg[len(FOLDER_SHORT):] if arg.startswith(FOLDER_SHORT) and not arg.startswith("--") else ""
        if not value or value.startswith("-"):
            continue
        if len(found) >= MAX_FOLDERS:
            return [*found, None]
        at = _moved(at, [value])
        found.append(at)
    return found


def _runner(name: str, rest: list[str], feeds: list, here: str | None, depth: int, bodies: list) -> Reading:
    """A program that is not content-agent and does more than print: it may run content-agent, hand a
    script to a shell, or write to the files it names or reaches, here or in a folder it is sent to."""
    scripts = [arg for arg in rest[1:] if name in STRING_RUNNERS and _spaced(arg)]
    readings = [_reached(name, rest, scripts, here, depth, bodies)]
    readings += [_read(script, here, depth + 1, bodies) for script in scripts]
    readings += _fed(name, feeds, here, depth)
    blind = name in SOURCES or (name in SHELLS and not scripts and not feeds)
    own = [word for word in rest if word not in scripts]
    places = dict.fromkeys([here, *_folders(rest[1:], here)])
    words = tuple((_clean(word), place) for place in places for word in (*own, *_reach(own)))
    return _merged([*readings, Reading(unread=blind, written=words)])


def _program(rest: list[str], feeds: list, here: str | None, depth: int, bodies: list) -> Reading:
    """What the program of a simple command adds, by the kind of program it is."""
    if not rest:
        return _merged(_expanded(feeds, here, depth))
    name, args = _name(rest[0]), rest[1:]
    call = _call(rest[0], args)
    if call is not None:
        return Reading(calls=(call,))  # the scripts are the rightful writers of their files
    if name in MOVES or name == LEAVE:
        return Reading()  # `_after` follows the working folder
    if name in NAMES_AND_VALUES:
        return Reading(unread=any(mentions(arg) for arg in args), named=_names(name, args, here))
    if only_text(name, args):
        return _merged(_expanded(feeds, here, depth))
    return _runner(name, rest, feeds, here, depth, bodies)


def _command(command: Command, here: str | None, depth: int, bodies: list) -> Reading:
    """Everything one simple command adds: its program, its redirections, the values it assigns and
    the substitutions inside its words."""
    values, rest = _leading(command.words)
    inner = [_read(text, here, depth + 1, bodies) for word in (*command.words, *command.targets)
             for text in _substitutions(word)]
    own = Reading(
        unread=any(mentions(value) for _, value in values) or any(mentions(target) for target in command.targets),
        written=tuple((_clean(word), here) for word in (*command.targets, *_piped_reach(command.source, rest))),
        named=tuple((variable, _clean(value), here) for variable, value in values),
    )
    return _merged([own, *inner, _program(rest, command.feeds, here, depth, bodies)])


def _after(command: Command, here: str | None, scopes: list, known: dict) -> tuple[str | None, list]:
    """(the working folder, the folders of the enclosing subshells) once a command has run, given the
    values the line has given its variables so far."""
    _, rest = _leading(command.words)
    name = _name(rest[0]) if rest else ""
    if command.words == [SCOPE_IN]:
        return here, [*scopes, here]
    if command.words == [SCOPE_OUT]:
        return (scopes[-1], scopes[:-1]) if scopes else (here, scopes)
    if name in MOVES:
        return _moved(here, rest[1:], known), scopes
    return (None, scopes) if name == LEAVE else (here, scopes)


def _read(text: str, cwd: str | None, depth: int, bodies: list) -> Reading:
    """A reading of a text whose here-documents were already lifted into `bodies`."""
    if depth > MAX_DEPTH:
        return Reading(unread=mentions(text), written=((text, cwd),))
    clean = uncommented(text)
    tokens = _tokens(clean)
    if tokens is None:  # the quoting cannot be read: every word counts as written, and nothing as read
        return Reading(unread=True, written=tuple((_clean(word), cwd) for word in text.split()))
    commands, claimed = _commands(tokens, bodies)
    readings = [Reading(unread=_spliced(tokens), claimed=claimed)]
    here, scopes, known = cwd, [], {}
    trusted = not any(_changes_variables(command) for command in commands)
    for command in commands:
        if command.words not in ([SCOPE_IN], [SCOPE_OUT]):
            readings.append(_command(command, here, depth, bodies))
            sure = trusted and _sets_only(command) and not scopes and not command.conditional
            known = _known(known, readings[-1].named, sure)
        here, scopes = _after(command, here, scopes, known)
    merged = _merged(readings)
    return merged._replace(splitting=merged.calls) if splits(clean) else merged


def read(command: str, cwd: str | None, depth: int = 0) -> Reading:
    """Everything the guard's rules need to know about one command line run in `cwd`."""
    if depth > MAX_DEPTH:  # too deep to follow: the text counts as one word, and as unread if it names the CLI
        return Reading(unread=mentions(command), written=((command, cwd),))
    text, bodies = _lifted(_joined(command.replace(MARK, "")))
    reading = _read(text, cwd, depth, bodies)
    unclaimed = [body for number, (body, _) in enumerate(bodies) if number not in reading.claimed]
    return _merged([reading, *(read(body, cwd, depth + 1) for body in unclaimed)])._replace(claimed=frozenset())
