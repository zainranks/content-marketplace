"""Who holds the niche's SERPs: the sites behind the top results of the validation run.

Plan 4-A lets the team name its competitors or read them from the SERP. This is the reading: no
request is made, the run is already stored.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from contentlib import validate
from contentlib.niche import Niche
from contentlib.textutils import registered_domain

DEFAULT_LIMIT = 15
SHARE_DIGITS = 3


@dataclass
class _Tally:
    keywords: int = 0
    score: int = 0
    best_position: int | None = None
    types: Counter = field(default_factory=Counter)


def _best_per_site(results: list[dict], own: str) -> dict[str, dict]:
    """Each site's highest result for one keyword (the niche's own site is not a competitor)."""
    best: dict[str, dict] = {}
    for result in sorted(results, key=lambda r: r["position"]):
        site = registered_domain(str(result.get("domain") or ""))
        if site and site != own and site not in best:
            best[site] = result
    return best


def _row(site: str, tally: _Tally, with_serp: int, listed: set[str]) -> dict:
    return {
        "domain": site, "keywords": tally.keywords, "share": round(tally.keywords / with_serp, SHARE_DIGITS),
        "score": tally.score, "best_position": tally.best_position,
        "main_type": tally.types.most_common(1)[0][0], "listed": site in listed,
    }


def serp_competitors(niche: Niche, state: dict, limit: int = DEFAULT_LIMIT) -> list[dict]:
    """The sites that rank for the most keywords of a run, strongest first.

    `score` adds the rank weight (plan 5.4) of a site's best result for every keyword; `share` is the
    part of the keywords that have a SERP where the site is in the top results.
    """
    own = registered_domain(niche.domain)
    tallies: dict[str, _Tally] = {}
    with_serp = 0
    for record in state.get("records", []):
        best = _best_per_site(record.get("results") or [], own)
        with_serp += 1 if best else 0
        for site, result in best.items():
            tally = tallies.setdefault(site, _Tally())
            tally.keywords += 1
            tally.score += niche.thresholds.position_weight(result["position"])
            tally.best_position = min(tally.best_position or result["position"], result["position"])
            tally.types[str(result.get("content_type") or "")] += 1
    listed = {registered_domain(domain) for domain in niche.competitors}
    rows = [_row(site, tally, with_serp, listed) for site, tally in tallies.items()]
    return sorted(rows, key=lambda row: (-row["score"], -row["keywords"], row["domain"]))[:limit]


def from_validation(niche: Niche, limit: int = DEFAULT_LIMIT) -> list[dict]:
    """The same reading from the niche's stored validation run."""
    return serp_competitors(niche, validate.load_state(niche), limit)
