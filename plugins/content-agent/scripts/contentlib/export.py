"""`export` and `publish`: the publish-ready file of a reviewed draft, and recording the live URL."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from contentlib import draftfmt, mapio
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.store import read_text, split_front_matter, write_text
from contentlib.textutils import host_of, registered_domain

EXPORTABLE_STATUSES = ("written", "published")
WEB_SCHEMES = ("http", "https")
_FRONT_MATTER = re.compile(r"\A(---[ \t]*\n)(.*?)(\n---[ \t]*(?:\n|\Z))(.*)\Z", re.S)
_URL_LINE = re.compile(r"^url:.*$", re.M)


def _page_or_fail(data: dict, page_id: str) -> dict:
    page = mapio.find_page(data, page_id)
    if page is None:
        raise UserFixableError(f"Page '{page_id}' is not in the topical map")
    return page


def _read_draft(niche: Niche, page_id: str) -> str:
    text = read_text(niche.paths.draft(page_id))
    if text is None:
        raise UserFixableError(f"There is no draft for '{page_id}' (expected {niche.paths.draft(page_id)})")
    return text.lstrip("﻿")


def _with_url(text: str, url: str) -> str:
    """The draft with `url:` set in its front matter (added, or replaced when already there)."""
    match = _FRONT_MATTER.match(text)
    if match is None:
        return text
    opening, front, closing, body = match.groups()
    line = f"url: {json.dumps(url, ensure_ascii=False)}"
    front = _URL_LINE.sub(line, front) if _URL_LINE.search(front) else f"{front}\n{line}"
    return f"{opening}{front}{closing}{body}"


def _published_urls(data: dict) -> dict[str, str]:
    return {p["id"]: p["url"] for _, _, p in mapio.iter_pages(data) if p["status"] == "published" and p.get("url")}


def export_page(niche: Niche, page_id: str) -> tuple[Path, list[str]]:
    """Write exports/<id>.md: no section markers, `page:` links turned into live URLs.
    Returns the file and the ids of linked pages that are not published yet."""
    data = mapio.load_map(niche.paths.topical_map)
    page = _page_or_fail(data, page_id)
    if page["status"] not in EXPORTABLE_STATUSES:
        raise UserFixableError(
            f"Page '{page_id}' is {page['status']}: the review has not passed. "
            "Run `review finalize` until the page is written, then export it."
        )
    text = _read_draft(niche, page_id)
    split_front_matter(text, f"drafts/{page_id}.md")
    clean = draftfmt.strip_section_markers(text)
    resolved, unresolved = draftfmt.resolve_page_links(clean, _published_urls(data))
    if page["status"] == "published" and page.get("url"):
        resolved = _with_url(resolved, page["url"])
    target = niche.paths.exports / f"{page_id}.md"
    write_text(target, resolved)
    return target, unresolved


def _check_url(url: str) -> str:
    cleaned = (url or "").strip()
    parts = urlsplit(cleaned)
    if parts.scheme not in WEB_SCHEMES or not parts.hostname:
        raise UserFixableError(f"'{url}' is not a valid page URL: use the full address, e.g. https://example.com/page/")
    return cleaned


def _domain_warning(niche: Niche, url: str) -> str | None:
    live, expected = registered_domain(host_of(url)), registered_domain(niche.domain)
    if live == expected:
        return None
    return f"The URL's domain ({live}) differs from the niche domain ({expected}). Check it is the right site."


def _dependants(niche: Niche, data: dict, page_id: str) -> list[str]:
    """Pages that were exported before and link to `page_id` (their export needs the new URL)."""
    found = []
    for _, _, other in mapio.iter_pages(data):
        draft = read_text(niche.paths.draft(other["id"]))
        if other["id"] == page_id or draft is None or other["status"] not in EXPORTABLE_STATUSES:
            continue
        if (niche.paths.exports / f"{other['id']}.md").exists() and any(
                target == page_id for _, target in draftfmt.page_links(draft)):
            found.append(other["id"])
    return sorted(found)


def publish(niche: Niche, page_id: str, url: str, by: str) -> dict:
    """Record the live URL (status published), then re-export this page and every exported page linking to it."""
    live_url = _check_url(url)
    data = mapio.load_map(niche.paths.topical_map)
    _page_or_fail(data, page_id)
    _read_draft(niche, page_id)
    published = mapio.set_status(data, page_id, "published", by=by, url=live_url)
    mapio.save_map(niche.paths.topical_map, published, known_types=niche.known_types)
    reexported = [page_id, *_dependants(niche, published, page_id)]
    for exported_id in reexported:
        export_page(niche, exported_id)
    return {"page_id": page_id, "url": live_url, "reexported": reexported,
            "warning": _domain_warning(niche, live_url)}
