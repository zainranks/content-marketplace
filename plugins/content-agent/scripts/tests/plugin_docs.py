"""What the repo's markdown says, checked against the plugin itself: the `content-agent` commands named
in code spans and code blocks, and the plugin files the text points to.

Only code counts as a command: `content-agent status` in backticks or in a fenced block is checked,
the words "the content-agent plugin" in a sentence are not.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import yaml

from contentlib.cli.main import NICHE_OPTION, build_parser

SKIPPED_FOLDERS = frozenset({
    ".git", ".venv", ".superpowers", ".claude", "node_modules", "examples", "tests", ".pytest_cache",
    ".ruff_cache", "__pycache__", "superpowers",  # superpowers: design docs name commands yet to be built
})
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)
CODE_SPAN = re.compile(r"`([^`\n]+)`")
FENCE = re.compile(r"^\s*(```|~~~)")
MENTION = re.compile(r"(?<![\w/:.@-])content-agent(?![\w/:.@-])(?P<rest>[^\n]*)")
PLACEHOLDER = re.compile(r"^(?:<.*|\.\.\.|…|\*)$")  # <command>, ..., …, a permission's *: not literal from here
STOP_TOKENS = frozenset({"|", "||", "&&", ";", ">", ">>", "<", "2>&1"})
WRAPPING = "[]\"'(),"
ROOT_REFERENCE = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]*[\w-])")
SKILL_REFERENCE = re.compile(r"\$\{CLAUDE_SKILL_DIR\}/([\w./-]*[\w-])")
RELATIVE_LINK = re.compile(r"\]\(((?!https?:|page:|mailto:|#)[^)#\s]+)(?:#[^)]*)?\)")
SKILL_FILE = "SKILL.md"


def front_matter(path: Path) -> tuple[dict, str]:
    """(YAML front matter, body) of a skill or agent file."""
    found = FRONT_MATTER.match(path.read_text(encoding="utf-8"))
    assert found, f"{path} has no front matter"
    meta = yaml.safe_load(found.group(1))
    assert isinstance(meta, dict), f"the front matter of {path} is not a mapping"
    return meta, found.group(2)


def markdown_files(root: Path) -> list[Path]:
    """Every markdown file of the product under `root` (tool folders, examples and tests left out)."""
    found = []
    for path in sorted(root.rglob("*.md")):
        if not SKIPPED_FOLDERS & set(path.relative_to(root).parts[:-1]):
            found.append(path)
    return found


# ------------------------------------------------------------------ commands

def _code_fragments(text: str) -> list[tuple[int, str]]:
    """(line number, code) for every fenced line and every inline code span."""
    found, fenced = [], False
    for number, line in enumerate(text.splitlines(), start=1):
        if FENCE.match(line):
            fenced = not fenced
        elif fenced:
            found.append((number, line))
        else:
            found += [(number, span) for span in CODE_SPAN.findall(line)]
    return found


def _subcommands(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser] | None:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return None


def _clean(token: str) -> str:
    return token if PLACEHOLDER.match(token.strip(WRAPPING)) else token.strip(WRAPPING)


def _problem(rest: str, root: argparse.ArgumentParser) -> str | None:
    """What is wrong with the words that follow `content-agent`, or None for a real command."""
    tokens = [_clean(token) for token in rest.split()]
    node, path, options = root, [], set(root._option_string_actions)
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if token in STOP_TOKENS or PLACEHOLDER.match(token.strip(WRAPPING)):
            return None
        if token.startswith("-"):
            name = token.split("=", 1)[0]
            if name not in options:
                return f"unknown option {name} for `{' '.join(['content-agent', *path])}`"
            index += name == NICHE_OPTION and "=" not in token
            continue
        children = _subcommands(node)
        if children is None or not token:
            continue  # a leaf command: the rest are its arguments and option values
        names = token.split("|")
        unknown = [name for name in names if name not in children]
        if unknown:
            return f"unknown command `content-agent {' '.join([*path, unknown[0]])}`"
        if len(names) > 1:
            return None  # `brief reclassify|keep`: both exist; their options are not compared
        node = children[token]
        path.append(token)
        options |= set(node._option_string_actions)
    return None


def problems_in(text: str, source: str = "text") -> list[str]:
    """Every `content-agent ...` mention in the code of a markdown text that is not a real command."""
    parser = build_parser()
    found = []
    for number, code in _code_fragments(text):
        for mention in MENTION.finditer(code):
            problem = _problem(mention.group("rest"), parser)
            if problem:
                found.append(f"{source}:{number}: {problem}")
    return found


def command_problems(path: Path) -> list[str]:
    return problems_in(path.read_text(encoding="utf-8"), str(path))


# ------------------------------------------------------------------ files

def _skill_folder(path: Path) -> Path:
    """The folder of the skill a file belongs to (the file's own folder when it is not in a skill)."""
    return next((folder for folder in path.parents if (folder / SKILL_FILE).exists()), path.parent)


def path_references(path: Path, plugin: Path) -> list[tuple[str, Path]]:
    """(text as written, file it must be) for the plugin files a markdown file points to."""
    text = path.read_text(encoding="utf-8")
    found = [(match.group(0), plugin / match.group(1)) for match in ROOT_REFERENCE.finditer(text)]
    found += [(match.group(0), _skill_folder(path) / match.group(1)) for match in SKILL_REFERENCE.finditer(text)]
    found += [(match.group(1), path.parent / match.group(1)) for match in RELATIVE_LINK.finditer(text)]
    return found
