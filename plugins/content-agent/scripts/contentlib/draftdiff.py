"""What changed in a draft since the round that was judged: the parts a later review round must look at.

A part is the front matter, the title (H1), the intro, or one H2 section, named by its section marker
or, without one, by its heading (`heading #2` for the second section with the same heading).
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from contentlib import judgments, mdparse, textutils

FRONT_MATTER, TITLE, INTRO = "front matter", "title", "intro"


@dataclass(frozen=True)
class Changes:
    changed: tuple[str, ...]
    added: tuple[str, ...]
    removed: tuple[str, ...]
    unchanged: tuple[str, ...]


def _sections(draft: mdparse.Draft) -> dict[str, str]:
    """name -> heading and body of every H2 section, in the draft's order."""
    found: dict[str, str] = {}
    for section in draft.sections:
        base = section.marker or section.heading.text
        name, count = base, 1
        while name in found:
            count += 1
            name = f"{base} #{count}"
        found[name] = f"{section.heading.text}\n{section.body}"
    return found


def _parts(markdown: str) -> dict[str, str]:
    draft = mdparse.parse_draft(markdown)
    head = {FRONT_MATTER: repr(sorted(draft.meta.items())), TITLE: draft.title, INTRO: draft.intro}
    return {**head, **_sections(draft)}


def compare(old_markdown: str, new_markdown: str) -> Changes:
    """The parts of the new draft that differ from the old one, were added, removed or kept."""
    old, new = _parts(old_markdown), _parts(new_markdown)
    changed = tuple(name for name in new if name in old and new[name] != old[name])
    added = tuple(name for name in new if name not in old)
    removed = tuple(name for name in old if name not in new)
    unchanged = tuple(name for name in new if old.get(name) == new[name])
    return Changes(changed=changed, added=added, removed=removed, unchanged=unchanged)


def quote_found(markdown: str, evidence: str | Sequence[str]) -> bool:
    """True when every quote is in the draft, looked up the way `review finalize` verifies evidence."""
    quotes = [evidence] if isinstance(evidence, str) else list(evidence)
    text = judgments.DraftText(mdparse.parse_draft(markdown))
    needles = [textutils.tokens(str(quote or "")) for quote in quotes]
    return bool(needles) and all(needle and text.contains(needle) for needle in needles)
