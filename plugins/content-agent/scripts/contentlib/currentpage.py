"""A live page that is to be rewritten (plan Task 12): its text, measured against the competitors.

`briefs/<id>.current.md` holds the page as Markdown (written by `brief data`); the writer rewrites
from it on the same URL, and `brief check` reports which must-cover items it lacks.
"""
from __future__ import annotations

from contentlib import answer_first, mapbuild, mdparse, pagecontent, textutils
from contentlib.checkresult import PASS
from contentlib.fetcher import Fetcher

ACTIONS = ("keep", "rewrite", "new")
_NO_FRONT_MATTER = "---\ntitle: current\n---\n"  # mdparse reads drafts, which always carry a front matter block


def is_rewrite(page: dict) -> bool:
    """A live page to rewrite: it is `needs_rewrite`, or its history shows it was (it moved to or from that status)."""
    return page.get("status") == mapbuild.REWRITE_STATUS or any(
        isinstance(entry, dict) and mapbuild.REWRITE_STATUS in (entry.get("to"), entry.get("from"))
        for entry in page.get("history") or [])


def live_url(page: dict) -> str | None:
    return (page.get("existing_url") or page.get("url")) if is_rewrite(page) else None


def read(fetcher: Fetcher, page: dict, competitor_median: int | None) -> tuple[dict, str] | None:
    """(current_page, markdown) for the live page; None when it could not be read. One paid read, cached."""
    url = live_url(page)
    item = fetcher.fetch_page(url) if url else None
    blocks, headings = pagecontent.text_blocks(item), pagecontent.headings(item)
    if not url or not (blocks or headings):
        return None
    text = pagecontent.markdown(item)
    words = textutils.word_count(" ".join(blocks))
    draft = mdparse.parse_draft(_NO_FRONT_MATTER + text)
    passed = answer_first.check(draft, {"main_keyword": page["main_keyword"]})["status"] == PASS
    return {
        "url": url, "words": words,
        "median_gap": None if competitor_median is None else competitor_median - words,
        "answer_first": passed,
        "headings": [{"level": level, "text": heading} for level, heading in headings],
        "text_path": f"briefs/{page['id']}.current.md",
    }, text


def missing_must_cover(brief: dict, current_text: str) -> list[dict]:
    """The sub-topics and entities of the brief that none of their terms reach in the live page's text."""
    cover = brief.get("must_cover") if isinstance(brief.get("must_cover"), dict) else {}
    missing = []
    for key in ("subtopics", "entities"):
        for item in cover.get(key) or []:
            terms = [t for t in (item.get("terms") or []) if isinstance(t, str)] if isinstance(item, dict) else []
            if terms and not any(textutils.phrase_match(term, current_text) == "exact" for term in terms):
                missing.append({"id": item.get("id"), "label": item.get("label")})
    return missing
