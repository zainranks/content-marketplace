"""A page's stored classification against a fresh SERP reading (plan 5.6, and step 1 of 4-E).

The map keeps two things apart: the kind of page the team builds (`content_type` / `content_format`,
which a person may choose against the SERP) and the kind a clear SERP showed when it was last read
(`serp_observed`). A change is always measured against the second, so a decision a person already
took is not reported again on every re-check.
"""
from __future__ import annotations

from contentlib import taxonomy as tx

SAME = "same"  # a clear SERP still shows what it showed before
CHANGED = "changed"  # a clear SERP shows another kind: a person decides
UNSETTLED = "unsettled"  # the SERP showed a kind before and shows none now (mixed, or it could not be read)
UNCLEAR = "unclear"  # the SERP showed no kind before and still shows none: nothing to compare
CLEAR_STATUS = "clear"
NO_SNIPPET = "none"
OBSERVED_KEY = "serp_observed"
READING_KEYS = ("intent", "content_type", "content_format", "content_angle", "confidence", "serp_features",
                "featured_snippet", "status")


def kind_of(classification: dict) -> str:
    return tx.page_kind(classification["content_type"], classification.get("content_format"))


def never_measured(classification: dict) -> bool:
    """True for a kind a person typed in by hand that no SERP reading has ever been set against."""
    return not classification.get("confidence") and not classification.get(OBSERVED_KEY)


def observed_before(classification: dict) -> str | None:
    """The kind the last clear reading showed. A map written before readings were stored has no
    such field: there, a measured page counts as having shown its own kind."""
    if OBSERVED_KEY in classification:
        return classification[OBSERVED_KEY]
    return kind_of(classification) if classification.get("confidence") else None


def observed_now(fresh: dict) -> str | None:
    """The kind a fresh reading shows, or None when the SERP is not clear."""
    return kind_of(fresh) if fresh.get("status") == CLEAR_STATUS else None


def compare(classification: dict, fresh: dict) -> str:
    """SAME, CHANGED, UNSETTLED or UNCLEAR for a fresh classification record of the page's keyword."""
    before, now = observed_before(classification), observed_now(fresh)
    if now is None:
        return UNSETTLED if before is not None else UNCLEAR
    return SAME if now == (before or kind_of(classification)) else CHANGED


def snapshot(fresh: dict) -> dict:
    """The part of a fresh classification record a later decision needs (kept with a finding)."""
    return {key: fresh.get(key) for key in READING_KEYS}


def stamped(classification: dict, fresh: dict, today: str) -> dict:
    """The classification with the fresh reading recorded; the page's own kind is left alone."""
    return {
        **classification, "classified_at": today, "confidence": fresh["confidence"],
        "serp_features": list(fresh.get("serp_features") or []),
        "featured_snippet": fresh.get("featured_snippet") or NO_SNIPPET,
        OBSERVED_KEY: observed_now(fresh),
    }
