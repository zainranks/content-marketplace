"""Capture the structure of an existing page as a strict format template (`formats/<name>.md`).

A money page must have the sections of a page that already works, no more and no fewer. `capture` reads
that page's HTML and writes the section list, the item counts and a word ceiling per section; a person
edits the purposes and approves the file (`approve template:<name>`) before any draft is held to it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from html.parser import HTMLParser

import yaml

from contentlib import textutils
from contentlib.errors import UserFixableError
from contentlib.htmlscan import HIDDEN_TAGS, scan
from contentlib.niche import Niche, checked_template_name
from contentlib.store import split_front_matter

TEMPLATE_WORD_MARGIN = 0.2
MIN_H2_FOR_H2_SECTIONS = 3  # fewer H2 than this: an H3 that opens a visual block starts a section too
SECTION_LEVEL, BLOCK_LEVEL, MAX_HEADING_LEVEL = 2, 3, 4
SKIPPED_TAGS = (*HIDDEN_TAGS, "nav", "footer")
MAX_SLUG_CHARS = 40


@dataclass
class _Section:
    label: str
    level: int
    text: list[str] = field(default_factory=list)
    heading_levels: list[int] = field(default_factory=list)
    list_items: int = 0


class _Outline(HTMLParser):
    """The sections of a page: where each starts, its words, its item headings and list items."""

    def __init__(self, h3_opens_sections: bool) -> None:
        super().__init__(convert_charrefs=True)
        self.sections: list[_Section] = []
        self._h3_opens = h3_opens_sections
        self._fresh_block = False  # no heading seen yet since the last <section> opened
        self._skipped = 0
        self._heading = 0
        self._buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIPPED_TAGS:
            self._skipped += 1
        elif self._skipped:
            return
        elif tag == "section":
            self._fresh_block = True
        elif tag in ("h1", "h2", "h3", "h4"):
            self._heading, self._buffer = int(tag[1]), []
        elif tag == "li" and self.sections:
            self.sections[-1].list_items += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIPPED_TAGS:
            self._skipped = max(0, self._skipped - 1)
        elif self._heading and tag == f"h{self._heading}":
            self._end_heading(self._heading, " ".join("".join(self._buffer).split()))
            self._heading = 0

    def _end_heading(self, level: int, text: str) -> None:
        opens = level == SECTION_LEVEL or (self._h3_opens and level == BLOCK_LEVEL and self._fresh_block)
        self._fresh_block = False
        if not text or level == 1:
            return
        if opens:
            self.sections.append(_Section(text, level))
        elif self.sections and level <= MAX_HEADING_LEVEL:
            self.sections[-1].heading_levels.append(level)
            self.sections[-1].text.append(text)

    def handle_data(self, data: str) -> None:
        if self._skipped:
            return
        if self._heading:
            self._buffer.append(data)
        elif self.sections:
            self.sections[-1].text.append(data)


def _outline(html: str) -> list[_Section]:
    h2_count = sum(1 for level, _ in scan(html).headings if level == SECTION_LEVEL)
    parser = _Outline(h3_opens_sections=h2_count < MIN_H2_FOR_H2_SECTIONS)
    parser.feed(html)
    parser.close()
    return parser.sections


def _item_count(section: _Section) -> int:
    if section.heading_levels:
        level = min(section.heading_levels)
        return sum(1 for found in section.heading_levels if found == level)
    return section.list_items


def _slug(label: str, taken: set[str], position: int) -> str:
    chars = "".join(c if c.isascii() and c.isalnum() else "-" for c in label.lower())
    slug = "-".join(part for part in chars.split("-") if part)[:MAX_SLUG_CHARS].strip("-") or f"section-{position}"
    unique, count = slug, 2
    while unique in taken:
        unique, count = f"{slug}-{count}", count + 1
    taken.add(unique)
    return unique


def _section_spec(section: _Section, slug: str, margin: float) -> dict:
    words = textutils.word_count(" ".join(section.text))
    checks: list[dict] = [{"type": "max_words", "value": max(1, math.ceil(words * (1 + margin)))}]
    items = _item_count(section)
    if items:
        checks += [{"type": "min_items", "value": items}, {"type": "max_items", "value": items}]
    return {"id": slug, "label": section.label, "required": True, "placement": "body", "checks": checks}


def capture(html: str, name: str, margin: float = TEMPLATE_WORD_MARGIN) -> str:
    """The Markdown of `formats/<name>.md` for the page in `html`."""
    checked_template_name(name)
    sections = _outline(html)
    if not sections:
        raise UserFixableError(
            "The page has no sections to copy (no H2, and no H3 that opens a block). Pick a page whose "
            "sections are marked with headings."
        )
    taken: set[str] = set()
    specs = [_section_spec(s, _slug(s.label, taken, n), margin) for n, s in enumerate(sections, start=1)]
    h1 = next((text for level, text in scan(html).headings if level == 1), "")
    meta = {"id": name, "label": h1 or name, "snippet_target": "none", "strict": True, "sections": specs}
    front = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, width=120)
    purposes = "\n".join(f"- `{spec['id']}` ({spec['label']}): purpose: <what this section is for>" for spec in specs)
    return (f"---\n{front}---\n# {meta['label']}\n\nEdit each purpose below, then a person approves this file "
            f"(`approve template:{name}`).\n\n{purposes}\n")


def template_names(niche: Niche) -> list[str]:
    """Names of the strict templates in the niche's formats folder, and of every file there that
    `page_templates` names (those are strict whatever their front matter says)."""
    named = set(niche.page_templates.values())
    found = []
    for path in sorted(niche.paths.formats.glob("*.md")) if niche.paths.formats.exists() else []:
        try:
            meta, _ = split_front_matter(path.read_text(encoding="utf-8"), path.name)
        except UserFixableError:
            continue
        if meta.get("strict") is True or path.stem in named:
            found.append(path.stem)
    return found
