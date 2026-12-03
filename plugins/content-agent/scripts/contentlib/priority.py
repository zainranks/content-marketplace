"""Page priority (plan 4-C): (search volume x ease of ranking) + importance of the page to its pillar."""
from __future__ import annotations

import copy
import math

from contentlib import config, mapio

NEXT_STATUSES = ("planned", "needs_rewrite")
DEFAULT_ROLE = "supporting"
MAX_KEYWORD_DIFFICULTY = 100
SCORE_DIGITS = 4


def score(search_volume: int | None, keyword_difficulty: int | None, role: str | None, max_volume: int) -> float:
    """Priority score between 0 and 1; a higher score is built earlier."""
    volume = max(search_volume or 0, 0)
    if max_volume <= 0:
        opportunity = 0.0
    else:
        ease = config.DEFAULT_EASE if keyword_difficulty is None else (
            1 - min(max(keyword_difficulty, 0), MAX_KEYWORD_DIFFICULTY) / MAX_KEYWORD_DIFFICULTY
        )
        opportunity = min(math.log1p(volume) / math.log1p(max_volume), 1.0) * ease
    importance = config.ROLE_IMPORTANCE.get(role or DEFAULT_ROLE, config.ROLE_IMPORTANCE[DEFAULT_ROLE])
    total = config.PRIORITY_OPPORTUNITY_WEIGHT * opportunity + config.PRIORITY_IMPORTANCE_WEIGHT * importance
    return round(total, SCORE_DIGITS)


def apply_priorities(data: dict) -> dict:
    """A new map in which every page has `priority_score` and `priority` (1 = build first).
    Ties go to the higher volume, then to the page id."""
    updated = copy.deepcopy(data)
    pages = [page for _, _, page in mapio.iter_pages(updated)]
    max_volume = max((page.get("search_volume") or 0 for page in pages), default=0)
    for page in pages:
        page["priority_score"] = score(
            page.get("search_volume"), page.get("keyword_difficulty"), page.get("role"), max_volume
        )
    ranked = sorted(pages, key=lambda p: (-p["priority_score"], -(p.get("search_volume") or 0), p["id"]))
    for rank, page in enumerate(ranked, start=1):
        page["priority"] = rank
    return updated


def ordered_pages(data: dict, status: str | None = None, pillar: str | None = None) -> list[dict]:
    """Copies of the pages by priority, each with its `pillar_id` and `cluster_id` added."""
    rows = [
        {**copy.deepcopy(page), "pillar_id": owner["id"], "cluster_id": group["id"]}
        for owner, group, page in mapio.iter_pages(data)
        if (status is None or page["status"] == status) and (pillar is None or owner["id"] == pillar)
    ]
    return sorted(rows, key=lambda p: (p["priority"], p["id"]))


def next_page(data: dict) -> dict | None:
    """The best-priority page that still needs a brief (planned or needs_rewrite)."""
    candidates = [page for page in ordered_pages(data) if page["status"] in NEXT_STATUSES]
    return candidates[0] if candidates else None
