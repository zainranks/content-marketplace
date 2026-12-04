"""Which files a shell word stands for when it does not spell their names.

The shell replaces a brace list (`quran/{a,b}.json`) and a pattern (`quran/*.json`, `reviews/fadl.*`,
`**/x.json`) by file names before the program runs, so a command can reach a file of the scripts
without writing its name. `forms()` writes out a brace list; `matches()` lists the files a pattern
reaches on this machine, nearest folders first.

Both are bounded, because the hook that runs the guard has a time limit: a brace list that would turn
into more than `MAX_FORMS` words is left as it stands, a pattern stops after `MAX_ENTRIES` folder
entries, and one command line gets `MAX_PATTERNS` patterns. Past a bound the guard judges the word by
its name, as it does for every word it cannot look up.

It follows what bash and zsh do by default: `*` and `?` do not match a leading dot, `**` goes through
folders at any depth without following links, `[!x]` and `[^x]` mean the same. What only one shell
knows (`(a|b)`, `<1-9>`, qualifiers) is not expanded.
Standard library only, and no syntax newer than Python 3.9.
"""
from __future__ import annotations

import fnmatch
import os
import re
from collections import deque

WILDCARDS = frozenset("*?[")
RECURSIVE = "**"
OPEN, CLOSE, SEPARATOR = "{", "}", ","
DEPTH_STEP = {OPEN: 1, CLOSE: -1}
MAX_FORMS = 64  # the words one brace list may turn into
MAX_BRACES = 16  # a word with more `{` than this is a text, not a list of file names
MAX_ENTRIES = 10000  # the folder entries looked at for one pattern
MAX_PATTERNS = 32  # the patterns expanded for one command line


class Folders:
    """What one command line has listed so far, and how much it may still look at."""

    def __init__(self) -> None:
        self.listed: dict = {}  # folder -> [(name, True for a folder that is not a link)]
        self.patterns = MAX_PATTERNS
        self.entries = 0


def wild(word: str) -> bool:
    """True for a word the shell would match against the files that exist."""
    return any(char in WILDCARDS for char in word)


def _closing(word: str, start: int) -> int:
    """Where the brace opened at `start` closes; -1 when it never does."""
    depth = 0
    for index in range(start, len(word)):
        depth += DEPTH_STEP.get(word[index], 0)
        if depth == 0:
            return index
    return -1


def _options(inside: str) -> list[str]:
    """The alternatives of a brace list, split at the commas that are not inside a deeper list."""
    found, depth, last = [], 0, 0
    for index, char in enumerate(inside):
        depth += DEPTH_STEP.get(char, 0)
        if char == SEPARATOR and depth == 0:
            found.append(inside[last:index])
            last = index + 1
    return [*found, inside[last:]]


def _brace_list(word: str) -> tuple[str, list[str], str] | None:
    """(what stands before, the alternatives, what stands after) for the first brace list of a word.
    `${NAME}` is a variable and `{}` or `{one}` list nothing."""
    start = word.find(OPEN)
    while start >= 0:
        end = _closing(word, start)
        options = _options(word[start + 1:end]) if end > 0 and word[start - 1:start] != "$" else []
        if len(options) > 1:
            return word[:start], options, word[end + 1:]
        start = word.find(OPEN, start + 1)
    return None


def forms(word: str) -> list[str]:
    """The words a brace list stands for (`a/{b,c}.md` is `a/b.md a/c.md`), in the shell's order. The
    word itself when it holds no list, or one too big to write out."""
    if word.count(OPEN) > MAX_BRACES:
        return [word]
    done: list[str] = []
    todo = [word]
    while todo:
        current = todo.pop()
        split = _brace_list(current)
        if split is None:
            done.append(current)
        else:
            todo += [split[0] + option + split[2] for option in reversed(split[1])]
        if len(done) + len(todo) > MAX_FORMS:
            return [word]
    return done


def _scanned(folder: str, folders: Folders) -> tuple[list, bool]:
    """(what a folder holds, True when all of it was read). Nothing for what is not a folder."""
    found = []
    try:
        with os.scandir(folder) as scan:
            for entry in scan:
                if folders.entries <= 0:
                    return found, False
                folders.entries -= 1
                found.append((entry.name, entry.is_dir(follow_symlinks=False)))
    except (OSError, ValueError):  # not a folder, not readable, or a name the system cannot look up
        return [], True
    return found, True


def _entries(folder: str, folders: Folders) -> list:
    """(name, True for a folder that is not a link) for what a folder holds, as far as the bound goes."""
    if folder in folders.listed:
        known = folders.listed[folder][:max(folders.entries, 0)]
        folders.entries -= len(known)
        return known
    found, complete = _scanned(folder, folders)
    if complete:
        folders.listed[folder] = found
    return found


def fits(name: str, pattern: str) -> bool:
    """fnmatch that never fails: a pattern Python cannot read (Python 3.9 refuses a reversed range such
    as `[z-a]`) is taken to fit every name, so the guard errs on the side of refusing."""
    try:
        return fnmatch.fnmatchcase(name, pattern)
    except re.error:
        return True


def _fits(name: str, part: str) -> bool:
    """True when a file name matches one part of a pattern, the way the shell matches it."""
    if name.startswith(".") and not part.startswith("."):
        return False
    return fits(name, part.replace("[^", "[!"))


def _below(starts: list[str], folders: Folders, files: bool) -> list[str]:
    """What `**` stands for: the folders at any depth below (with `files`, everything in them too),
    nearest first. A folder whose name starts with a dot is not entered, and neither is a link."""
    reached = list(starts)
    queue = deque(starts)
    while queue:
        folder = queue.popleft()
        for name, is_folder in _entries(folder, folders):
            if name.startswith("."):
                continue
            path = os.path.join(folder, name)
            if is_folder:
                queue.append(path)
            if is_folder or files:
                reached.append(path)
    return reached


def matches(pattern: str, cwd: str, folders: Folders) -> list[str]:
    """The paths a pattern reaches on this machine, as far as the bounds go; none once the command line
    has used up its patterns. A part without a wildcard is taken as written."""
    if folders.patterns <= 0:
        return []
    folders.patterns -= 1
    folders.entries = MAX_ENTRIES
    try:
        path = os.path.expanduser(pattern)
    except (ValueError, KeyError):  # `~name` with a character no user name can hold
        path = pattern
    parts = [part for part in path.split("/") if part not in ("", ".")]
    found = [os.sep if path.startswith("/") else cwd]
    for index, part in enumerate(parts):
        if part == RECURSIVE:
            found = _below(found, folders, files=index == len(parts) - 1)
        elif wild(part):
            found = [os.path.join(folder, name) for folder in found
                     for name, _ in _entries(folder, folders) if _fits(name, part)]
        else:
            found = [os.path.join(folder, part) for folder in found]
    return [path for path in found if os.path.lexists(path)]
