"""Internal links (plan 4-C): every page links up to its hub and sideways to close pages, and
the hub links to every page of its pillar."""
from __future__ import annotations

import copy

from contentlib import mapio

MAX_SIBLING_LINKS = 3
_NO_PRIORITY = 10**9


def _unique(ids: list[str], own_id: str, known: set[str]) -> list[str]:
    seen: set[str] = set()
    ordered = []
    for target in ids:
        if target != own_id and target in known and target not in seen:
            seen.add(target)
            ordered.append(target)
    return ordered


def _symmetric(related: dict[str, list[str]] | None, known: set[str]) -> dict[str, list[str]]:
    pairs: dict[str, list[str]] = {}
    for source, targets in (related or {}).items():
        for target in targets:
            if source in known and target in known and source != target:
                pairs.setdefault(source, []).append(target)
                pairs.setdefault(target, []).append(source)
    return pairs


def _siblings(page: dict, cluster: dict, hub_id: str) -> list[str]:
    others = [p for p in cluster["pages"] if p["id"] not in (page["id"], hub_id)]
    others.sort(key=lambda p: p.get("priority", _NO_PRIORITY))
    return [p["id"] for p in others[:MAX_SIBLING_LINKS]]


def compute_links(data: dict, related: dict[str, list[str]] | None = None) -> dict:
    """A new map with `links_to` filled in. Links are additive: an existing link survives while
    its target exists; a link to a missing page is removed."""
    updated = copy.deepcopy(data)
    known = mapio.page_ids(updated)
    extra = _symmetric(related, known)
    for pillar in updated["pillars"]:
        hub_id = pillar["hub_page"]
        pillar_ids = [p["id"] for c in pillar["clusters"] for p in c["pages"]]
        for cluster in pillar["clusters"]:
            for page in cluster["pages"]:
                if page["id"] == hub_id:
                    wanted = pillar_ids
                else:
                    wanted = [hub_id, *_siblings(page, cluster, hub_id)]
                page["links_to"] = _unique(
                    [*wanted, *extra.get(page["id"], []), *page.get("links_to", [])], page["id"], known
                )
    return updated
