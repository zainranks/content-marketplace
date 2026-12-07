"""Keyword ideas around the niche's main keywords (plan §9: DataForSEO Labs Related Keywords and
Keyword Suggestions; plan §4-B.6: new keywords are suggestions a person accepts).

Each main keyword of keywords-input.csv is a seed. The ideas under the niche's minimum volume, and
those that are already keywords, are left out; the rest join decisions/suggestions.csv beside the
PAA questions and related searches, where a person writes `new` to take one in. Bought once per cache
window, logged in spend.jsonl, and a run above the request limit waits for the person's approval.
"""
from __future__ import annotations

from contentlib import costs, validate
from contentlib.costs import CostPlan
from contentlib.errors import UserFixableError
from contentlib.fetcher import Fetcher
from contentlib.niche import Niche
from contentlib.store import read_csv, read_json, write_json
from contentlib.validate_report import SUGGESTIONS_FILE, ideas_path, refresh_suggestions, stored_ideas

DEFAULT_PER_SEED = 40  # ideas asked from each source per seed
SEED_TYPE = "main"
LABS_SOURCE_MARK = "labs_"


def seeds(niche: Niche, limit: int | None = None) -> list[str]:
    """The main keywords of keywords-input.csv, in their order (the first `limit` of them)."""
    found = [row["keyword"].strip() for row in read_csv(niche.paths.keywords_input)
             if (row.get("type") or "").strip() == SEED_TYPE and (row.get("keyword") or "").strip()]
    if not found:
        raise UserFixableError("keywords-input.csv has no `main` keyword to grow ideas from.")
    return found[:limit] if limit else found


def estimate(niche: Niche, fetcher: Fetcher, chosen: list[str], per_seed: int = DEFAULT_PER_SEED,
             refresh: bool = False) -> CostPlan:
    missing = fetcher.missing_ideas(chosen, per_seed, refresh)
    return costs.estimate_ideas(len(missing), per_seed, total_seeds=len(chosen))


def _worth_keeping(row: dict, floor: int) -> bool:
    volume = row.get("search_volume")
    return isinstance(volume, int) and volume >= floor


def _records(niche: Niche) -> list[dict]:
    state = read_json(validate.state_path(niche))
    return state.get("records") or [] if isinstance(state, dict) else []


def run(niche: Niche, fetcher: Fetcher, approve_cost: bool = False, refresh: bool = False,
        limit: int | None = None, per_seed: int = DEFAULT_PER_SEED) -> dict:
    """Buys the ideas of each seed, keeps them in runs/validation/ideas.json and rewrites the suggestions."""
    chosen = seeds(niche, limit)
    plan = estimate(niche, fetcher, chosen, per_seed, refresh)
    costs.ensure_approved(plan, approve_cost, niche.thresholds.approval_request_threshold)
    floor = niche.thresholds.min_search_volume
    collected = {seed: [row for row in fetcher.keyword_ideas(seed, per_seed, refresh) if _worth_keeping(row, floor)]
                 for seed in chosen}
    write_json(ideas_path(niche), {"seeds": {**stored_ideas(niche), **collected}})
    rows = refresh_suggestions(niche, _records(niche))
    labs = [row for row in rows if LABS_SOURCE_MARK in row["source"]]
    return {"seeds": len(chosen), "ideas": len(labs), "file": f"decisions/{SUGGESTIONS_FILE}"}
