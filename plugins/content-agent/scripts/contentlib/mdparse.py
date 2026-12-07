"""Parse a draft (`drafts/<id>.md`, DESIGN section 5.5) into a model the review checks read.

Headings inside fenced code are ignored. Section markers (`<!-- section: id -->`) are removed
from every text slice and attached to the H2 that follows them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from contentlib import draftfmt, textutils
from contentlib.store import split_front_matter

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_FENCE = re.compile(r"^[ \t]*(```|~~~)")
_BULLET = re.compile(r"^[ \t]*[-*+][ \t]+\S")
_ORDERED = re.compile(r"^[ \t]*\d+[.)][ \t]+\S")
_TABLE_SEPARATOR = re.compile(r"^[ \t]*\|?[ \t]*:?-{3,}:?[ \t]*(\|[ \t]*:?-{3,}:?[ \t]*)*\|?[ \t]*$")
_NUMBERED_HEADING = re.compile(r"^(?:\d+[.)\-:]?\s|.*\s\d+\s*$)")
_MARKER_LINE = re.compile(r"^[ \t]*<!--\s*section:\s*([a-z0-9_-]+)\s*-->[ \t]*$")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_EMPHASIS_UNDERSCORE = re.compile(r"(?<!\w)_{1,2}([^_\n]+?)_{1,2}(?!\w)")
_LIST_PREFIX = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", re.M)
_HEADING_PREFIX = re.compile(r"^[ \t]*#{1,6}[ \t]+", re.M)
_QUOTE_PREFIX = re.compile(r"^[ \t]*>[ \t]?", re.M)
_RULE_LINE = re.compile(r"^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*$", re.M)
_TABLE_SEPARATOR_LINE = re.compile(r"^[ \t]*\|?[ \t]*:?-{3,}:?[ \t]*(?:\|[ \t]*:?-{3,}:?[ \t]*)*\|?[ \t]*$", re.M)
_BLANK_RUN = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    line: int = 0


@dataclass(frozen=True)
class Block:
    kind: str  # heading | paragraph | list | ordered_list | table | code
    text: str
    line: int = 0
    level: int = 0  # heading level, 0 for the others


@dataclass(frozen=True)
class Section:
    """One H2 section: the heading, its marker id (or None), the raw body (nested H3s included)."""

    heading: Heading
    marker: str | None
    body: str
    subheadings: tuple[Heading, ...] = ()


@dataclass(frozen=True)
class Draft:
    meta: dict
    title: str
    intro: str
    headings: tuple[Heading, ...]
    sections: tuple[Section, ...]
    plain_text: str
    paragraphs: tuple[str, ...]
    internal_links: tuple[tuple[str, str], ...]
    body_text: str = ""  # plain text after the H1 (the title is not part of "the first N words")
    body: str = field(default="", repr=False)


# ---------------------------------------------------------------- plain text and counting

def plain_text(markdown: str) -> str:
    """Prose of a markdown fragment: no code, comments, link targets, emphasis or list/table syntax."""
    kept = [block.text for block in parse_blocks(markdown) if block.kind != "code"]
    text = _COMMENT.sub(" ", "\n\n".join(kept))
    text = _IMAGE.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    text = _TABLE_SEPARATOR_LINE.sub("", text)
    text = _RULE_LINE.sub("", text)
    for pattern in (_HEADING_PREFIX, _QUOTE_PREFIX, _LIST_PREFIX):
        text = pattern.sub("", text)
    text = _EMPHASIS_UNDERSCORE.sub(r"\1", text)
    text = text.replace("*", "").replace("`", "").replace("|", " ")
    return _BLANK_RUN.sub("\n\n", text).strip()


_BOLD_LABEL = re.compile(r"^(\*\*|__)[^*_\n]+(\*\*|__)[ \t]*:?$")


def is_bold_label(text: str) -> bool:
    """A paragraph that is only a bold label, like the Take Away's '**الخلاصة:**'."""
    return bool(_BOLD_LABEL.match(text.strip()))


def without_comments(markdown: str) -> str:
    """The text with every HTML comment blanked: a reader never sees it, so no quote may come from it."""
    return _COMMENT.sub(" ", markdown)


def count_words(markdown: str) -> int:
    return textutils.word_count(plain_text(markdown))


# ---------------------------------------------------------------- blocks

def _line_kind(line: str) -> str:
    if _HEADING.match(line):
        return "heading"
    if _ORDERED.match(line):
        return "ordered_list"
    if _BULLET.match(line):
        return "list"
    if line.strip().startswith("|"):
        return "table"
    return "paragraph"


@lru_cache(maxsize=256)
def parse_blocks(markdown: str) -> tuple[Block, ...]:
    """Headings, paragraphs, lists, tables and code blocks in order."""
    blocks: list[Block] = []
    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
        elif _FENCE.match(line):
            index = _take_code(lines, index, blocks)
        else:
            index = _take_block(lines, index, blocks)
    return tuple(blocks)


def _take_code(lines: list[str], start: int, blocks: list[Block]) -> int:
    fence = _FENCE.match(lines[start]).group(1)  # type: ignore[union-attr]
    end = start + 1
    while end < len(lines) and not lines[end].lstrip().startswith(fence):
        end += 1
    blocks.append(Block("code", "\n".join(lines[start:end + 1]), start))
    return end + 1


def _take_block(lines: list[str], start: int, blocks: list[Block]) -> int:
    kind = _line_kind(lines[start])
    if kind == "heading":
        match = _HEADING.match(lines[start])
        blocks.append(Block("heading", match.group(2).strip(), start, len(match.group(1))))  # type: ignore[union-attr]
        return start + 1
    end = start + 1
    while end < len(lines) and lines[end].strip() and not _FENCE.match(lines[end]):
        following = _line_kind(lines[end])
        if following == "heading" or (following != "paragraph" and following != kind):
            break
        if kind in ("list", "ordered_list") and following == "paragraph" and not lines[end].startswith((" ", "\t")):
            break
        end += 1
    text = "\n".join(lines[start:end])
    if kind == "table" and not (end - start >= 2 and _TABLE_SEPARATOR.match(lines[start + 1])):
        kind = "paragraph"
    blocks.append(Block(kind, text, start))
    return end


def count_ordered_items(markdown: str) -> int:
    """Markdown ordered items plus manual steps ('1- ...', see `manual_steps`)."""
    ordered = sum(len(_ORDERED_LINE_RE.findall(b.text)) for b in parse_blocks(markdown) if b.kind == "ordered_list")
    return ordered + len(manual_steps(markdown))


_ORDERED_LINE_RE = re.compile(r"^[ \t]*\d+[.)][ \t]+\S", re.M)
_MANUAL_NUMBERED_RE = re.compile(r"^[ \t]*(\d+)[ \t]*[-\u2013][ \t]+\S")
MIN_STEP_RUN = 2  # '2019 - 2024 ...' alone is prose; steps come as 1-, 2-, ...


def _numbered_lines(markdown: str) -> list[tuple[int, int, str]]:
    """(line, number, text) of every paragraph line that looks like 'N- ...'."""
    found = []
    for block in parse_blocks(markdown):
        if block.kind != "paragraph":
            continue
        for offset, line in enumerate(block.text.splitlines()):
            match = _MANUAL_NUMBERED_RE.match(line)
            if match:
                found.append((block.line + offset, int(match.group(1)), line))
    return found


def _step_runs(markdown: str) -> list[list[tuple[int, str]]]:
    """Runs of numbered lines counting up from 1, with only blank lines between them."""
    lines = markdown.splitlines()
    runs: list[list[tuple[int, str]]] = []
    previous: tuple[int, int] | None = None  # (line, number) of the last line of the open run
    for line_no, number, text in _numbered_lines(markdown):
        gap_blank = previous is not None and all(not ln.strip() for ln in lines[previous[0] + 1:line_no])
        if previous is not None and gap_blank and number == previous[1] + 1:
            runs[-1].append((line_no, text))
        elif number == 1:
            runs.append([(line_no, text)])
        else:
            previous = None
            continue
        previous = (line_no, number)
    return [run for run in runs if len(run) >= MIN_STEP_RUN]


def manual_steps(markdown: str) -> tuple[tuple[int, str], ...]:
    """(line, text) of every manual step: lines numbered by hand 1- 2- 3- in order."""
    return tuple(step for run in _step_runs(markdown) for step in run)


def longest_manual_run(text: str) -> int:
    """The most manual steps in one run (see `manual_steps`)."""
    return max((len(run) for run in _step_runs(text)), default=0)


def count_numbered_headings(markdown: str) -> int:
    """Sub-headings whose text starts or ends with a step number ('1. ...', 'الخطوة 2')."""
    return sum(
        1 for block in parse_blocks(markdown)
        if block.kind == "heading" and block.level >= 3
        and _NUMBERED_HEADING.match(textutils.normalize_text(block.text))
    )


def has_unordered_list(markdown: str) -> bool:
    return any(block.kind == "list" for block in parse_blocks(markdown))


def has_table(markdown: str) -> bool:
    return any(block.kind == "table" for block in parse_blocks(markdown))


# ---------------------------------------------------------------- the draft

def _split_markers(body: str) -> tuple[str, dict[int, str]]:
    """The body with marker lines blanked (line numbers kept) and the marker id by line number."""
    lines, markers, fenced, fence = [], {}, False, ""
    for number, line in enumerate(body.splitlines()):
        match = _FENCE.match(line)
        if match and (not fenced or match.group(1) == fence):
            fenced, fence = not fenced, match.group(1)
        marker = None if fenced else _MARKER_LINE.match(line)
        if marker:
            markers[number] = marker.group(1)
            line = ""
        lines.append(line)
    return "\n".join(lines), markers


def _marker_for(heading_line: int, markers: dict[int, str], lines: list[str]) -> str | None:
    cursor = heading_line - 1
    while cursor >= 0 and (cursor in markers or not lines[cursor].strip()):
        if cursor in markers:
            return markers[cursor]
        cursor -= 1
    return None


def parse_draft(markdown: str) -> Draft:
    meta, body = split_front_matter(markdown, "draft")
    clean, markers = _split_markers(body)
    lines = clean.splitlines()
    blocks = parse_blocks(clean)
    headings = tuple(Heading(b.level, b.text, b.line) for b in blocks if b.kind == "heading")
    h1 = next((h for h in headings if h.level == 1), None)
    h2s = [h for h in headings if h.level == 2]
    intro_from = h1.line + 1 if h1 else 0
    intro_to = h2s[0].line if h2s else len(lines)
    sections = tuple(_section(i, h2s, headings, lines, markers, original_lines=body.splitlines())
                     for i in range(len(h2s)))
    paragraphs = tuple(plain_text(b.text) for b in blocks if b.kind == "paragraph")
    return Draft(
        meta=meta,
        title=h1.text if h1 else str(meta.get("title") or ""),
        intro="\n".join(lines[intro_from:intro_to]).strip(),
        headings=headings,
        sections=sections,
        plain_text=plain_text(clean),
        paragraphs=paragraphs,
        internal_links=tuple(draftfmt.page_links(clean)),
        body_text=plain_text("\n".join(lines[intro_from:])),
        body=clean,
    )


def _section(index: int, h2s: list[Heading], headings: tuple[Heading, ...], lines: list[str],
             markers: dict[int, str], original_lines: list[str]) -> Section:
    start = h2s[index]
    end = h2s[index + 1].line if index + 1 < len(h2s) else len(lines)
    subs = tuple(h for h in headings if h.level >= 3 and start.line < h.line < end)
    return Section(
        heading=start,
        marker=_marker_for(start.line, markers, original_lines),
        body="\n".join(lines[start.line + 1:end]).strip(),
        subheadings=subs,
    )
