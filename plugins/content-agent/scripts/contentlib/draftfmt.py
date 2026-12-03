"""Conventions every draft follows, kept in one place so the writer, the reviewer and the
exporter agree.

- An internal link to a page of the topical map is written `[anchor](page:<page-id>)`.
- A body section of the format template is announced by `<!-- section: <id> -->` on the line
  before its heading.
"""
from __future__ import annotations

import re

PAGE_LINK = re.compile(r"\[([^\]]+)\]\(page:([a-z0-9]+(?:-[a-z0-9]+)*)\)")
SECTION_MARKER = re.compile(r"<!--\s*section:\s*([a-z0-9_-]+)\s*-->")
_MARKER_LINE = re.compile(r"^[ \t]*<!--\s*section:\s*[a-z0-9_-]+\s*-->[ \t]*\n?", re.M)
_BLANK_RUN = re.compile(r"\n{3,}")


def section_marker(section_id: str) -> str:
    return f"<!-- section: {section_id} -->"


def page_links(text: str) -> list[tuple[str, str]]:
    """(anchor, page id) for every internal link, in reading order."""
    return [(m.group(1), m.group(2)) for m in PAGE_LINK.finditer(text)]


def section_ids(text: str) -> list[str]:
    return SECTION_MARKER.findall(text)


def strip_section_markers(text: str) -> str:
    return _BLANK_RUN.sub("\n\n", _MARKER_LINE.sub("", text))


def resolve_page_links(text: str, urls: dict[str, str]) -> tuple[str, list[str]]:
    """Swap `page:` links for live URLs. A target without a URL keeps its anchor text only and
    is returned in the unresolved list (each id once, in reading order)."""
    unresolved: list[str] = []

    def swap(match: re.Match) -> str:
        anchor, page_id = match.group(1), match.group(2)
        url = urls.get(page_id)
        if url:
            return f"[{anchor}]({url})"
        if page_id not in unresolved:
            unresolved.append(page_id)
        return anchor

    return PAGE_LINK.sub(swap, text), unresolved
