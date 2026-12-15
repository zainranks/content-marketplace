"""The file format of a pack (`packs/<page>.<role>.md`): every input of one agent in one place.

A pack is cut into parts that one Read call returns whole (the Read tool stops at 25,000 tokens, which
Arabic text reaches sooner), and its long lines are wrapped at spaces (the Read tool cuts a line after
2,000 characters). The agent reads every part in one message, so the whole pack costs a single turn.
"""
from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from contentlib.store import write_text

PART_CHARS = 30_000  # dense Arabic or JSON stays well under the Read tool's 25,000 tokens
PART_LINES = 1_200  # and under the line count some versions of the Read tool stop at
LINE_CHARS = 1_800
INLINE_CHARS = 100  # a JSON value whose one-line form fits this stays on one line
HEADER_ROOM = 400  # the part header, counted for the largest part numbers
HEADER_LINES = 3
INTRO = ("Built by `content-agent pack`. Read every part in one message, before anything else. Each file sits "
         "inside its own <section> tag, which names it; the `#` headings inside a section are that file's own. "
         "Long lines are wrapped at spaces.")
CONTINUED = " (continued)"
CLOSE = "</section>\n"


@dataclass(frozen=True)
class Section:
    title: str
    source: str
    text: str


def _json_lines(value: object, level: int, prefix: str = "") -> list[str]:
    pad = " " * level
    one = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (dict, list)) or not value or len(pad) + len(prefix) + len(one) <= INLINE_CHARS:
        return [pad + prefix + one]
    pairs = (list(value.items()) if isinstance(value, dict)
             else [(None, item) for item in value])
    opening, closing = ("{", "}") if isinstance(value, dict) else ("[", "]")
    lines = [pad + prefix + opening]
    for index, (key, item) in enumerate(pairs):
        label = "" if key is None else json.dumps(key, ensure_ascii=False) + ": "
        inner = _json_lines(item, level + 1, label)
        if index < len(pairs) - 1:
            inner[-1] += ","
        lines += inner
    return [*lines, pad + closing]


def json_text(value: object) -> str:
    """JSON as the agent reads it: letters as they are, a small value on one line, one space per level.
    Fewer lines and less indentation than `indent=2`, so fewer tokens, and still valid JSON."""
    return "\n".join(_json_lines(value, 0))


def _wrap_line(line: str) -> list[str]:
    pieces: list[str] = []
    while len(line) > LINE_CHARS:
        cut = line.rfind(" ", 0, LINE_CHARS)
        cut = cut if cut > 0 else LINE_CHARS
        pieces.append(line[:cut])
        line = line[cut:].lstrip(" ")
    return [*pieces, line]


_TAG = re.compile(r"<(/?section)", re.IGNORECASE)


def _neutral(text: str) -> str:
    """A file's text cannot close its section or open a fake one: web text (a competitor's heading, the live
    page) could otherwise pose as the plugin's rules. `<section` becomes `&lt;section`."""
    return _TAG.sub(r"&lt;\1", text)


def wrap(text: str) -> list[str]:
    return [piece for line in _neutral(text).splitlines() for piece in _wrap_line(line)]


def _attribute(value: str) -> str:
    return value.replace('"', "'")


@dataclass(frozen=True)
class _Budget:
    chars: int
    lines: int


def _blocks(section: Section, budget: _Budget) -> list[str]:
    """The section as one or more tagged blocks, each within the budget."""
    blocks: list[str] = []
    title, lines = section.title, wrap(section.text)
    while True:
        head = f'\n<section title="{_attribute(title)}" source="{_attribute(section.source)}">\n'
        taken, size = [], len(head) + len(CLOSE)
        while lines and (not taken or (size + len(lines[0]) + 1 <= budget.chars
                                       and len(taken) + 3 <= budget.lines)):  # one line at least: no endless loop
            size += len(lines[0]) + 1
            taken.append(lines.pop(0))
        blocks.append(head + "\n".join(taken) + "\n" + CLOSE)
        if not lines:
            return blocks
        title = section.title + CONTINUED


def _header(role: str, page_id: str, index: int, total: int) -> str:
    return f"# Pack: {role} for {page_id} (part {index} of {total})\n{INTRO}\n"


def _fits(body: str, block: str, budget: _Budget) -> bool:
    return len(body) + len(block) <= budget.chars and body.count("\n") + block.count("\n") <= budget.lines


def build(role: str, page_id: str, sections: Sequence[Section], part_chars: int = PART_CHARS,
          part_lines: int = PART_LINES) -> list[str]:
    """The text of every part, in order."""
    budget = _Budget(chars=part_chars - HEADER_ROOM, lines=part_lines - HEADER_LINES)
    bodies: list[str] = [""]
    for block in (block for section in sections for block in _blocks(section, budget)):
        if bodies[-1] and not _fits(bodies[-1], block, budget):
            bodies.append("")
        bodies[-1] += block
    return [_header(role, page_id, i, len(bodies)) + body for i, body in enumerate(bodies, start=1)]


def _old_parts(folder: Path, page_id: str, role: str) -> list[Path]:
    pattern = re.compile(rf"^{re.escape(page_id)}\.{re.escape(role)}(\.\d+)?\.md$")
    return [path for path in folder.glob("*.md") if pattern.match(path.name)] if folder.is_dir() else []


def write(folder: Path, page_id: str, role: str, parts: Sequence[str]) -> list[Path]:
    """Write the parts, replacing an older pack of the same page and role. Returns their paths."""
    for path in _old_parts(folder, page_id, role):
        path.unlink()
    names = [f"{page_id}.{role}.md"] if len(parts) == 1 else [
        f"{page_id}.{role}.{i}.md" for i in range(1, len(parts) + 1)]
    paths = [folder / name for name in names]
    for path, text in zip(paths, parts, strict=True):
        write_text(path, text)
    return paths
