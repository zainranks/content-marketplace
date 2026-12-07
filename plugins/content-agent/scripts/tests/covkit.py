"""Fixtures for the coverage, status and eval tests: a small two-pillar map with drafts on disk.

Pillar `mulk`: hub (published), fadl (published), tafsir (written), sleep (planned), text-page
(needs_rewrite, nothing links to it). Pillar `yasin`: both pages proposed, one stale classification.
"""
from __future__ import annotations

import copy

from mapkit import cluster, map_of, page, pillar

from contentlib import mapio
from contentlib.niche import Niche
from contentlib.store import write_text

TODAY = "2026-12-04"
OLD_DATE = "2026-01-01"
HUB_KEYWORD, FADL_KEYWORD, TAFSIR_KEYWORD = "سورة الملك", "فضل سورة الملك", "تفسير سورة الملك"
SERVICE_RESULTS = [(f"https://svc{n}.com/services/x", "خدمات سورة الملك") for n in range(10)]


def _classified(entry: dict, classified_at: str) -> dict:
    out = copy.deepcopy(entry)
    out["classification"]["classified_at"] = classified_at
    return out


def scenario_map() -> dict:
    fresh = "2026-10-20"  # younger than the 60-day classification limit, older than the 30-day SERP cache
    mulk = [
        _classified(page("mulk-hub", HUB_KEYWORD, 9000, role="hub", status="published", url="https://example.com/mulk",
                         links=["fadl", "tafsir", "sleep"], priority=1), fresh),
        _classified(page("fadl", FADL_KEYWORD, 5400, status="published", url="https://example.com/fadl",
                         links=["mulk-hub", "tafsir"], priority=2), fresh),
        _classified(page("tafsir", TAFSIR_KEYWORD, 2400, status="written", links=["mulk-hub", "fadl"],
                         priority=3), fresh),
        _classified(page("sleep", "فضل قراءة سورة الملك قبل النوم", 880, status="planned", links=["mulk-hub"],
                         priority=4), fresh),
        _classified(page("text-page", "سورة الملك مكتوبة", 9900, status="needs_rewrite",
                         url="https://example.com/text", links=["mulk-hub"], priority=5), fresh),
    ]
    yasin = [
        _classified(page("yasin-hub", "سورة يس", 7000, role="hub", status="proposed", links=["yasin-fadl"],
                         priority=6), fresh),
        _classified(page("yasin-fadl", "فضل سورة يس", 3000, status="proposed", links=["yasin-hub"],
                         priority=7), OLD_DATE),
    ]
    return map_of(
        pillar("mulk", "mulk-hub", [cluster("mulk-c1", mulk)]),
        pillar("yasin", "yasin-hub", [cluster("yasin-c1", yasin)]),
    )


def draft_text(page_id: str, links: list[str], body: str = "نص المقال هنا.") -> str:
    anchors = "\n".join(f"- [رابط {target}](page:{target})" for target in links)
    return f"---\npage_id: {page_id}\ntitle: \"عنوان {page_id}\"\n---\n# عنوان {page_id}\n\n{body}\n\n{anchors}\n"


def write_draft(niche: Niche, page_id: str, links: list[str], body: str = "نص المقال هنا.") -> None:
    write_text(niche.paths.draft(page_id), draft_text(page_id, links, body))


def write_scenario(niche: Niche, with_drafts: bool = True) -> dict:
    """Save the map; fadl's draft has a broken and a waiting link, tafsir's draft misses a planned link."""
    saved = mapio.save_map(niche.paths.topical_map, scenario_map(), known_types=niche.known_types)
    if with_drafts:
        write_draft(niche, "fadl", ["mulk-hub", "tafsir", "ghost"])
        write_draft(niche, "tafsir", ["mulk-hub"])
    return saved
