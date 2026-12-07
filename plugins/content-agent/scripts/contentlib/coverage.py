"""Coverage audit (plan stage H): how much of the map is written, what is missing, which internal
links are wrong, and which classifications are old. The Intent Shift re-check lives in
`coverage_intent`; `coverage_run` ties both together and writes the files.
"""
from __future__ import annotations

from contentlib import draftfmt, mapio, priority
from contentlib import taxonomy as tx
from contentlib.niche import Niche
from contentlib.store import days_since, read_text

WRITTEN_STATUSES = ("written", "published")
MISSING_STATUSES = ("proposed", "planned", "briefed", "needs_rewrite")
RECHECK_STATUSES = ("published", "written")
RECHECK_COMMAND = "content-agent coverage audit --recheck-serp"
SHARE_DIGITS = 2


def _share(part: int, whole: int) -> float:
    return round(part / whole, SHARE_DIGITS) if whole else 0.0


def _tally(pages: list[dict]) -> dict:
    by_status = {status: sum(1 for p in pages if p["status"] == status) for status in tx.STATUSES}
    total = len(pages)
    return {
        "total": total, "by_status": by_status,
        "written_share": _share(sum(by_status[s] for s in WRITTEN_STATUSES), total),
        "published_share": _share(by_status["published"], total),
    }


def pillar_coverage(data: dict) -> dict:
    """Pages by status and written/published shares for every pillar and for the whole map."""
    pillars = []
    for owner in data["pillars"]:
        pages = [p for c in owner["clusters"] for p in c["pages"]]
        hub = next((p for p in pages if p["id"] == owner["hub_page"]), None)
        pillars.append({
            "id": owner["id"], "title": owner["title"], **_tally(pages),
            "hub": {"id": owner["hub_page"], "status": hub["status"] if hub else None},
        })
    return {"overall": _tally([p for _, _, p in mapio.iter_pages(data)]), "pillars": pillars}


def missing_pages(data: dict) -> list[dict]:
    """Pages that are not written yet, best priority first."""
    keep = ("id", "main_keyword", "status", "priority", "pillar_id", "cluster_id", "search_volume")
    return [{key: page.get(key) for key in keep} for page in priority.ordered_pages(data)
            if page["status"] in MISSING_STATUSES]


def _draft_links(niche: Niche, page_id: str) -> list[str] | None:
    text = read_text(niche.paths.draft(page_id))
    if text is None:
        return None
    return [target for _, target in draftfmt.page_links(text)]


def _page_link_findings(page: dict, found: list[str], statuses: dict[str, str],
                        enabled: bool = True) -> dict[str, list[dict]]:
    targets = list(dict.fromkeys(found))
    return {
        "broken": [{"page": page["id"], "target": t} for t in targets if t not in statuses],
        "missing": [{"page": page["id"], "target": t} for t in page["links_to"] if enabled and t not in found],
        "waiting": [{"page": page["id"], "target": t, "target_status": statuses[t]}
                    for t in targets if t in statuses and statuses[t] != "published"],
    }


def link_audit(niche: Niche, data: dict) -> dict:
    """Broken, missing and waiting links of every drafted page, plus pages nothing links to."""
    statuses = {p["id"]: p["status"] for _, _, p in mapio.iter_pages(data)}
    enabled = niche.internal_links
    result: dict[str, list] = {"broken": [], "missing": [], "waiting": []}
    checked = 0
    linked_to: set[str] = set()
    for _, _, page in mapio.iter_pages(data):
        linked_to.update(page["links_to"])
        found = _draft_links(niche, page["id"])
        if found is None:
            continue
        checked += 1
        for kind, items in _page_link_findings(page, found, statuses, enabled).items():
            result[kind].extend(items)
    orphans = [page_id for page_id in statuses if page_id not in linked_to] if enabled else []
    return {"drafts_checked": checked, **result, "orphans": orphans, "enabled": enabled}


def stale_classifications(niche: Niche, data: dict, today: str) -> list[dict]:
    """Pages classified longer ago than the niche's `classification_max_age_days`."""
    limit = niche.thresholds.classification_max_age_days
    stale = []
    for _, _, page in mapio.iter_pages(data):
        classified_at = page["classification"].get("classified_at")
        age = days_since(classified_at, today) if classified_at else None
        if age is None or age > limit:
            stale.append({"id": page["id"], "classified_at": classified_at, "age_days": age})
    return stale


def _due(page: dict, today: str, min_age_days: int) -> bool:
    classified_at = page["classification"].get("classified_at")
    age = days_since(classified_at, today) if classified_at else None
    return age is None or age >= min_age_days


def recheck_candidates(data: dict, today: str, min_age_days: int) -> list[dict]:
    """Published pages first, then written ones, whose SERP was read `min_age_days` ago or more.

    A younger reading is still in the SERP cache's life, so fetching it again would buy the same answer.
    """
    pages = [page for _, _, page in mapio.iter_pages(data)
             if page["status"] in RECHECK_STATUSES and _due(page, today, min_age_days)]
    return sorted(pages, key=lambda p: (RECHECK_STATUSES.index(p["status"]), p["priority"], p["id"]))


def pending_intent_shift(niche: Niche, data: dict, today: str) -> dict:
    due = recheck_candidates(data, today, niche.thresholds.serp_cache_ttl_days)
    return {"checked": False, "due": len(due), "command": RECHECK_COMMAND}


def build_audit(niche: Niche, data: dict, today: str, intent_shift: dict | None = None) -> dict:
    """The whole audit as a plain dict (no files are written here)."""
    covered = pillar_coverage(data)
    links = link_audit(niche, data)
    stale = stale_classifications(niche, data, today)
    missing = missing_pages(data)
    shift = intent_shift or pending_intent_shift(niche, data, today)
    return {
        "niche": niche.name, "generated_at": today,
        "summary": {
            "pages": covered["overall"]["total"], "written_share": covered["overall"]["written_share"],
            "published_share": covered["overall"]["published_share"], "missing_pages": len(missing),
            "broken_links": len(links["broken"]), "missing_links": len(links["missing"]),
            "waiting_links": len(links["waiting"]), "orphans": len(links["orphans"]),
            "stale_classifications": len(stale),
            "intent_shifts": len(shift.get("shifted", [])),
        },
        "coverage": covered, "missing_pages": missing, "links": links, "stale": stale, "intent_shift": shift,
    }
