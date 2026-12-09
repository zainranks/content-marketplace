"""`export` and `publish`: the publish-ready file of a reviewed draft, and recording the live URL."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from contentlib import currentpage, draftfmt, mapio
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.review import passed_sha
from contentlib.store import read_json, read_text, split_front_matter, write_text
from contentlib.textutils import host_of, registered_domain

EXPORTABLE_STATUSES = ("written", "published")
WEB_SCHEMES = ("http", "https")
_FRONT_MATTER = re.compile(r"\A(---[ \t]*\n)(.*?)(\n---[ \t]*(?:\n|\Z))(.*)\Z", re.S)
UPDATE_LINE = "تحديث للصفحة:"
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


def _with_update_line(text: str, url: str) -> str:
    """The draft with the line saying which live page it replaces, first in the body (under the front matter)."""
    match = _FRONT_MATTER.match(text)
    if match is None:
        return text
    opening, front, closing, body = match.groups()
    return f"{opening}{front}{closing}{UPDATE_LINE} {url}\n\n{body.lstrip()}"


def _published_urls(data: dict) -> dict[str, str]:
    return {p["id"]: p["url"] for _, _, p in mapio.iter_pages(data) if p["status"] == "published" and p.get("url")}


def _changed_since_pass(niche: Niche, page_id: str) -> bool:
    """True when the draft differs from the one the last passing review was run on."""
    passed = passed_sha(read_json(niche.paths.review_json(page_id), default=None))
    if not passed:
        return False
    raw = niche.paths.draft(page_id).read_text(encoding="utf-8")  # the exact bytes the review hashed
    return passed != hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _require_reviewed_draft(niche: Niche, page_id: str) -> None:
    """Refuse a draft that differs from the one the last passing review was run on."""
    if _changed_since_pass(niche, page_id):
        raise UserFixableError(
            f"The draft of '{page_id}' changed after its review passed. "
            f"Run the review again: content-agent review run {page_id}, then finalize it."
        )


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
    _require_reviewed_draft(niche, page_id)
    clean = draftfmt.strip_section_markers(text)
    resolved, unresolved = draftfmt.resolve_page_links(clean, _published_urls(data))
    if page["status"] == "published" and page.get("url"):
        resolved = _with_url(resolved, page["url"])
    if currentpage.is_rewrite(page) and (page.get("url") or page.get("existing_url")):
        resolved = _with_update_line(resolved, page.get("url") or page["existing_url"])
    target = niche.paths.export(page_id)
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
    if not expected or live == expected:
        return None
    return f"The URL's domain ({live}) differs from the niche domain ({expected})."


def _check_domain(niche: Niche, url: str, other_domain: bool) -> str | None:
    """The domain warning, or a refusal when the person did not say the other domain is right."""
    warning = _domain_warning(niche, url)
    if warning and not other_domain:
        raise UserFixableError(f"{warning} Nothing was saved. If that site is right, run it again with --other-domain.")
    return warning


def _record_url(data: dict, page_id: str, url: str, by: str) -> tuple[dict, str | None]:
    """The map with the page published at `url`; a page already published gets its URL corrected."""
    page = _page_or_fail(data, page_id)
    if page["status"] != "published":
        return mapio.set_status(data, page_id, "published", by=by, url=url), None
    old_url = page.get("url")
    noted = mapio.add_note(data, page_id, by=by, note=f"url corrected from {old_url}")
    return mapio.update_page(noted, page_id, {"url": url}), old_url


def _dependants(niche: Niche, data: dict, page_id: str) -> list[str]:
    """Pages that were exported before and link to `page_id` (their export needs the new URL)."""
    found = []
    for _, _, other in mapio.iter_pages(data):
        draft = read_text(niche.paths.draft(other["id"]))
        if other["id"] == page_id or draft is None or other["status"] not in EXPORTABLE_STATUSES:
            continue
        if niche.paths.export(other["id"]).exists() and any(
                target == page_id for _, target in draftfmt.page_links(draft)):
            found.append(other["id"])
    return sorted(found)


def publish(niche: Niche, page_id: str, url: str, by: str, other_domain: bool = False) -> dict:
    """Record the live URL (status published), then re-export this page and every exported page linking to it.

    Publishing a page that is already published corrects its URL. A URL on another domain than the
    niche's is refused unless `other_domain` says the person checked it.
    """
    live_url = _check_url(url)
    warning = _check_domain(niche, live_url, other_domain)
    data = mapio.load_map(niche.paths.topical_map)
    _page_or_fail(data, page_id)
    _read_draft(niche, page_id)
    _require_reviewed_draft(niche, page_id)
    published, corrected_from = _record_url(data, page_id, live_url, by)
    mapio.save_map(niche.paths.topical_map, published, known_types=niche.known_types)
    dependants = _dependants(niche, published, page_id)
    stale = [d for d in dependants if _changed_since_pass(niche, d)]  # edited after their pass: review first
    reexported = [page_id, *(d for d in dependants if d not in stale)]
    for exported_id in reexported:
        export_page(niche, exported_id)
    return {"page_id": page_id, "url": live_url, "reexported": reexported, "stale": stale,
            "warning": warning, "corrected_from": corrected_from}
