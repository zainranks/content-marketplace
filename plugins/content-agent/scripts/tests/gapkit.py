"""A niche that already has a built topical map, and two competitors with keywords it lacks."""
from __future__ import annotations

from pathlib import Path

from support import FADL, MP3, FakeDfs, blog_results, make_serp, plan_setup

from contentlib import gap, gates, mapbuild, mapio, validate
from contentlib.fetcher import Fetcher
from contentlib.niche import Niche
from contentlib.store import read_csv, write_csv
from contentlib.textutils import slugify_ascii

TABARAK, KIDS, STORY, BRAND = "فضل سورة تبارك", "سورة الملك للاطفال", "قصة اصحاب الجنة", "rival-one تحميل"
PILLAR_ID = slugify_ascii("سورة الملك")
HUB_ID = f"{PILLAR_ID}-hub"
FADL_ID, KIDS_ID, STORY_ID = slugify_ascii(FADL), slugify_ascii(KIDS), slugify_ascii(STORY)
MAIN_CLUSTER = f"{PILLAR_ID}-main"
FADL_CLUSTER = f"{PILLAR_ID}-{slugify_ascii('فضل')}"
STORY_CLUSTER = "stories"


def gap_row(keyword: str, volume: int, rank: int) -> dict:
    return {"keyword": keyword, "search_volume": volume, "keyword_difficulty": 10, "intent": "informational",
            "rank": rank, "url": f"https://rival.example/{rank}"}


def rival_keywords() -> dict[str, list[dict]]:
    """Six different keywords: two the site already has, one brand search, three real candidates."""
    return {
        "rival-one.com": [gap_row(MP3, 12000, 4), gap_row(FADL, 5400, 1), gap_row(KIDS, 1300, 3),
                          gap_row(TABARAK, 700, 2), gap_row(BRAND, 500, 1)],
        "rival-two.com": [gap_row(KIDS, 1200, 1), gap_row(STORY, 400, 5)],
    }


def candidate_serps() -> dict[str, dict]:
    """TABARAK shows seven of the pages that rank for FADL; the other two have a SERP of their own."""
    return {
        TABARAK: make_serp(TABARAK, blog_results("site", 7) + blog_results("other", 3)),
        KIDS: make_serp(KIDS, blog_results("kids", title="سورة الملك للاطفال")),
        STORY: make_serp(STORY, blog_results("story", title="قصة اصحاب الجنة")),
    }


def built_niche(root: Path, **niche_overrides: object) -> tuple[Niche, FakeDfs, Fetcher]:
    """The plan's example taken through validation, the map draft and the map build."""
    niche, fake, fetcher = plan_setup(root, **{"brand_terms": ["Rival-One"], **niche_overrides})
    validate.run(niche, fetcher, approve_cost=True)
    gates.approve(niche.paths, "validation", by="K")
    mapbuild.write_draft(niche)
    gates.approve(niche.paths, "map", by="K")
    mapio.save_map(niche.paths.topical_map, mapbuild.build_map(niche), known_types=niche.known_types)
    fake.gaps = rival_keywords()
    fake.serps = {**fake.serps, **candidate_serps()}
    fake.calls.clear()
    return niche, fake, fetcher


def edit_gap(niche: Niche, keyword: str, **cells: str) -> None:
    """What a person does in decisions/gap.csv: change some cells of one keyword's row."""
    path = niche.paths.decisions / "gap.csv"
    rows = read_csv(path)
    write_csv(path, [{**row, **cells} if row["keyword"] == keyword else row for row in rows], list(rows[0]))


def approved_gap(root: Path) -> tuple[Niche, FakeDfs, Fetcher]:
    """The gap was fetched, a person gave STORY a place in the map, and approved the file."""
    niche, fake, fetcher = built_niche(root)
    gap.fetch(niche, fetcher, approve_cost=True)
    edit_gap(niche, STORY, pillar_id=PILLAR_ID, cluster_id=STORY_CLUSTER)
    gates.approve(niche.paths, "gap", by="Khaled")
    return niche, fake, fetcher
