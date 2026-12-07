"""Read a DataForSEO OnPage content-parsing item: headings, text and offers.

The API returns `page_content` with `main_topic[]` / `secondary_topic[]`; each topic is one
heading (`h_title`, `level`) followed by its content blocks.
"""
from __future__ import annotations

from contentlib.textutils import word_count

TOPIC_KEYS = ("main_topic", "secondary_topic")
CONTENT_KEYS = ("primary_content", "secondary_content")
DEFAULT_LEVEL = 2  # a heading whose level the API did not give
MAX_LEVEL = 6


def _content(item: dict | None) -> dict:
    return (item or {}).get("page_content") or {}


def _topics(item: dict | None, keys: tuple[str, ...] = TOPIC_KEYS) -> list[dict]:
    content = _content(item)
    return [topic for key in keys for topic in content.get(key) or [] if isinstance(topic, dict)]


def heading_level(value: object) -> int:
    """'h2' → 2, 2 → 2, anything else → 0."""
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return int(digits) if digits else 0


def headings(item: dict | None) -> list[tuple[int, str]]:
    """(level, text) for every heading of the page, in page order."""
    found = []
    for topic in _topics(item):
        text = " ".join(str(topic.get("h_title") or "").split())
        if text:
            found.append((heading_level(topic.get("level")), text))
    return found


def text_blocks(item: dict | None, keys: tuple[str, ...] = TOPIC_KEYS) -> list[str]:
    """The page's paragraphs (main topics first), without navigation or footer text."""
    blocks = []
    for topic in _topics(item, keys):
        for key in CONTENT_KEYS:
            blocks.extend(str(block.get("text") or "").strip() for block in topic.get(key) or []
                          if isinstance(block, dict) and block.get("text"))
    return [block for block in blocks if block]


def words(item: dict | None) -> int:
    return sum(word_count(block) for block in text_blocks(item))


def markdown(item: dict | None) -> str:
    """The page as Markdown: each heading as `#`s, then its paragraphs (the shape a draft has)."""
    parts = []
    for topic in _topics(item):
        text = " ".join(str(topic.get("h_title") or "").split())
        if text:
            parts.append("#" * min(heading_level(topic.get("level")) or DEFAULT_LEVEL, MAX_LEVEL) + " " + text)
        for key in CONTENT_KEYS:
            parts.extend(str(block.get("text") or "").strip() for block in topic.get(key) or []
                         if isinstance(block, dict) and block.get("text"))
    return "\n\n".join(part for part in parts if part) + "\n"


def has_offers(item: dict | None) -> bool:
    return bool(_content(item).get("offers"))
