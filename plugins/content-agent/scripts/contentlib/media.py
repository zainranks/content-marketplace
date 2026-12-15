"""The CTA box marker and the videos of a draft (the SEO Acuity CTA map: two boxes and two videos).

A CTA box is the marker line `[CTA box]`, which the export swaps for the client's HTML. A video is its
URL on a line of its own, after a bold label and a short description. Word caps leave both out: they
measure the writing, not the client's box or the video's caption.
"""
from __future__ import annotations

import re

from contentlib import mdparse
from contentlib import writing_standards as ws
from contentlib.mdparse import Block

VIDEO_PART_MAX_BLOCKS = 2  # a video's own bold label and its description
VIDEO_PART_MAX_WORDS = 50  # the label and a 25-45 word description; a real paragraph is longer
VIDEO_HOSTS = re.compile(r"(?:youtube\.com/(?:watch|shorts/|embed/)|youtu\.be/|vimeo\.com/)", re.I)
_YOUTUBE_ID = re.compile(
    r"(?:youtube\.com/(?:watch\?(?:[^\s#>)]*?&)?v=|shorts/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})", re.I)
_VIMEO_ID = re.compile(r"vimeo\.com/(\d+)", re.I)
_ANY_ID = re.compile(f"{_YOUTUBE_ID.pattern}|{_VIMEO_ID.pattern}", re.I)
_URL = re.compile(r"<?https?://\S+>?")
_LINK_ONLY = re.compile(r"^<?https?://\S+>?$")
_BOLD_LABEL = re.compile(r"^(\*\*|__)[^*_\n]+(\*\*|__)")  # a caption opens with the video's bold label
_BOX_LINE = re.compile(rf"^[ \t]*{re.escape(ws.CTA_BOX)}[ \t]*\r?$", re.M)


def is_box(text: str) -> bool:
    return text.strip() == ws.CTA_BOX


def count_boxes(markdown: str) -> int:
    return len(_BOX_LINE.findall(markdown))


def replace_boxes(markdown: str, html: str) -> str:
    """Every `[CTA box]` line swapped for the client's HTML box, verbatim."""
    return _BOX_LINE.sub(lambda _match: html, markdown)


def video_ids(text: str) -> list[str]:
    """Video ids in reading order: the 11-character YouTube id, or `vimeo:<number>`."""
    return [m.group(1) if m.group(1) else f"vimeo:{m.group(2)}" for m in _ANY_ID.finditer(text)]


def has_video(text: str) -> bool:
    return bool(VIDEO_HOSTS.search(text))


def _own_words(text: str) -> int:
    return mdparse.count_words(_URL.sub(" ", text))


def _labelled(text: str) -> bool:
    return bool(_BOLD_LABEL.match(text.strip()))


def _video_line_last(block: Block) -> bool:
    """The block ends with a video URL alone on its line: the form the CTA map asks for."""
    lines = block.text.strip().splitlines()
    return block.kind == "paragraph" and bool(lines) and bool(_LINK_ONLY.match(lines[-1].strip())) \
        and has_video(lines[-1])


def _caption(blocks: list[Block], link: int) -> list[int]:
    """The bold label and the description right before a link-only video line, within the caption budget.
    Plain paragraphs with no bold label first are the section's own text, not a caption."""
    candidates: list[int] = []
    words = 0
    for index in range(link - 1, max(link - 1 - VIDEO_PART_MAX_BLOCKS, -1), -1):
        block = blocks[index]
        words += mdparse.count_words(block.text)
        if block.kind != "paragraph" or is_box(block.text) or has_video(block.text) or words > VIDEO_PART_MAX_WORDS:
            break
        candidates.append(index)
    labelled = [index for index in candidates if _labelled(blocks[index].text)]
    return list(range(labelled[-1], link)) if labelled else []


def _video_parts(blocks: list[Block], index: int) -> list[int]:
    """The blocks of one video: its link line, with the label and description before or above it."""
    block = blocks[index]
    if not _video_line_last(block):
        return []
    if _own_words(block.text) == 0:
        return [index, *_caption(blocks, index)]
    within = _own_words(block.text) <= VIDEO_PART_MAX_WORDS
    return [index] if within and _labelled(block.text) else []


def media_indexes(blocks: list[Block]) -> set[int]:
    """The blocks that belong to CTA boxes and videos (each video's label, description and link)."""
    taken: set[int] = set()
    for index, block in enumerate(blocks):
        if is_box(block.text):
            taken.add(index)
        else:
            taken.update(_video_parts(blocks, index))
    return taken


def media_words(markdown: str) -> int:
    """Words that belong to CTA boxes and videos (each video's label, description and link)."""
    blocks = [block for block in mdparse.parse_blocks(markdown) if block.kind != "code"]
    return sum(mdparse.count_words(blocks[index].text) for index in media_indexes(blocks))
