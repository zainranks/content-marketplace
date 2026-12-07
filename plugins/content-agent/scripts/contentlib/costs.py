"""Cost estimates and the approval guard (plan section 9: show the estimate and wait for a human
before any operation larger than 50 requests).

Unit prices are approximate list prices used only for the estimate; the real spend is read from
each API response and logged in spend.jsonl.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from contentlib.errors import ApprovalRequired

SERP_USD = 0.0035  # live advanced, mobile, depth 20
OVERVIEW_REQUEST_USD = 0.01
OVERVIEW_KEYWORD_USD = 0.0001
ADS_VOLUME_REQUEST_USD = 0.09
CONTENT_PARSING_USD = 0.0002
LABS_REQUEST_USD = 0.01
LABS_ITEM_USD = 0.0001
OVERVIEW_BATCH = 700
ADS_VOLUME_BATCH = 1000
IDEA_REQUESTS_PER_SEED = 2  # Labs related keywords + keyword suggestions


@dataclass(frozen=True)
class CostPlan:
    requests: int
    usd: float
    detail: str


def estimate_validation(new_serps: int, new_overview_keywords: int, candidate_serps: int = 0) -> CostPlan:
    """SERPs not in the cache, plus volume/difficulty for keywords not in the cache
    (one Google Ads fallback request per 1000 keywords is assumed, as the worst case).
    `candidate_serps` are the main-keyword candidate SERPs already counted in `new_serps`."""
    overview_requests = ceil(new_overview_keywords / OVERVIEW_BATCH)
    ads_requests = ceil(new_overview_keywords / ADS_VOLUME_BATCH)
    usd = (
        new_serps * SERP_USD
        + overview_requests * OVERVIEW_REQUEST_USD
        + new_overview_keywords * OVERVIEW_KEYWORD_USD
        + ads_requests * ADS_VOLUME_REQUEST_USD
    )
    detail = f"{new_serps} SERPs, {new_overview_keywords} keywords for volume and difficulty"
    if candidate_serps:
        detail += f" (including {candidate_serps} SERPs for main-keyword candidates)"
    return CostPlan(new_serps +overview_requests + ads_requests, round(usd, 4), detail)


def estimate_serps(new_serps: int) -> CostPlan:
    return CostPlan(new_serps, round(new_serps * SERP_USD, 4), f"{new_serps} SERPs")


def estimate_pages(new_pages: int) -> CostPlan:
    return CostPlan(new_pages, round(new_pages * CONTENT_PARSING_USD, 4), f"{new_pages} pages to parse")


def estimate_gap(competitors: int, limit: int) -> CostPlan:
    usd = competitors * (LABS_REQUEST_USD + limit * LABS_ITEM_USD)
    return CostPlan(competitors, round(usd, 4), f"{competitors} competitor(s), up to {limit} keywords each")


def estimate_ideas(new_seeds: int, per_seed: int, total_seeds: int | None = None) -> CostPlan:
    """Two Labs requests per seed not in the cache: related keywords and keyword suggestions."""
    requests = IDEA_REQUESTS_PER_SEED * new_seeds
    usd = requests * (LABS_REQUEST_USD + per_seed * LABS_ITEM_USD)
    count = f"{new_seeds} of {total_seeds}" if total_seeds is not None else str(new_seeds)
    detail = f"{count} seed keyword(s) not in the cache yet, up to {per_seed} ideas from each source"
    return CostPlan(requests, round(usd, 4), detail)


def ensure_approved(plan: CostPlan, approved: bool, threshold: int) -> None:
    """Stop when a run is over the request threshold and nobody approved its cost."""
    if plan.requests > threshold and not approved:
        raise ApprovalRequired(
            f"This run needs {plan.requests} requests (about ${plan.usd:.2f}): {plan.detail}. "
            f"That is over the {threshold}-request limit. Show the estimate to the user and "
            "rerun with --approve-cost only after they agree."
        )
