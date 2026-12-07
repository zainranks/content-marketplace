"""The keyword-level verdict (plan §5.4): weigh the labelled top 10 by rank, add the SERP
features as extra votes, and say which page type and format Google is rewarding — or that the
SERP is mixed and a human has to choose.
"""
from __future__ import annotations

from collections import Counter

from contentlib import signals as sg
from contentlib import taxonomy as tx
from contentlib.classify import EVIDENCE_STRONG, ResultClass, detect_angle
from contentlib.config import Thresholds
from contentlib.serp_parse import Snapshot
from contentlib.store import today_iso

FEATURE_VOTE_WEIGHT = 3  # a SERP feature counts like one result in the top three
PAA_GUIDE_VOTE_WEIGHT = 1
MAX_ALTERNATIVES = 3
TOP_THREE = 3
SHARE_DECIMALS = 2
CLEAR, MIXED_TWO, MIXED, UNCERTAIN, NO_SERP = "clear", "mixed_two", "mixed", "uncertain", "no_serp"


def _shares(votes: Counter[str]) -> dict[str, float]:
    total = sum(votes.values())
    ranked = sorted(votes.items(), key=lambda pair: (-pair[1], pair[0]))
    return {name: round(weight / total, SHARE_DECIMALS) for name, weight in ranked} if total else {}


def _percent(share: float) -> str:
    return f"{round(share * 100)}%"


def _type_votes(classes: list[ResultClass], weights: list[int], features: tuple[str, ...],
                reasons: list[str]) -> Counter[str]:
    votes: Counter[str] = Counter()
    for found, weight in zip(classes, weights, strict=True):
        if found.content_type != tx.UNKNOWN:
            votes[found.content_type] += weight
    feature_votes = []
    if any(name in features for name in sg.LOCAL_FEATURES):
        feature_votes.append(("local_pack", "service_page"))
    if any(name in features for name in sg.SHOPPING_FEATURES):
        commerce = "product_page" if votes["product_page"] > votes["category_page"] else "category_page"
        feature_votes.append(("shopping", commerce))
    if "video_top" in features:
        feature_votes.append(("video_top", "video"))
    if "top_stories" in features:
        feature_votes.append(("top_stories", "blog_post"))
    for feature, content_type in feature_votes:
        votes[content_type] += FEATURE_VOTE_WEIGHT
        reasons.append(f"SERP feature {feature} counted as a vote for {content_type}")
    return votes


def _format_votes(classes: list[ResultClass], weights: list[int], winner: str, snapshot: Snapshot,
                  reasons: list[str]) -> Counter[str]:
    votes: Counter[str] = Counter()
    for found, weight in zip(classes, weights, strict=True):
        if found.content_type == winner and found.content_format:
            votes[found.content_format] += weight
    snippet_vote = {"paragraph": "what_is", "table": "comparison"}.get(snapshot.featured_snippet or "")
    if snapshot.featured_snippet == "list" and (votes["how_to"] or votes["listicle"]):
        snippet_vote = "how_to" if votes["how_to"] >= votes["listicle"] else "listicle"
    if snippet_vote:
        votes[snippet_vote] += FEATURE_VOTE_WEIGHT
        reasons.append(f"featured snippet ({snapshot.featured_snippet}) counted as a vote for {snippet_vote}")
    if "top_stories" in snapshot.features:
        votes["news"] += FEATURE_VOTE_WEIGHT
        reasons.append("top stories counted as a vote for news")
    if "people_also_ask" in snapshot.features and "ai_overview" in snapshot.features:
        votes[tx.DEFAULT_FORMAT] += PAA_GUIDE_VOTE_WEIGHT
    return votes


def _status(shares: dict[str, float], low_evidence: float, thresholds: Thresholds, reasons: list[str]) -> str:
    ranked = list(shares.items())
    top_type, top_share = ranked[0]
    if low_evidence > thresholds.max_unknown_share:
        reasons.append(
            f"{_percent(low_evidence)} of the weight has weak or no signals "
            f"(limit {_percent(thresholds.max_unknown_share)}): the script is not sure"
        )
        return UNCERTAIN
    if top_share >= thresholds.type_dominance_share:
        reasons.append(
            f"{top_type} holds {_percent(top_share)} of the weighted top 10 "
            f"(threshold {_percent(thresholds.type_dominance_share)})"
        )
        return CLEAR
    if len(ranked) > 1 and top_share + ranked[1][1] > thresholds.two_type_mixed_share:
        reasons.append(
            f"no type reaches {_percent(thresholds.type_dominance_share)}; {top_type} "
            f"({_percent(top_share)}) and {ranked[1][0]} ({_percent(ranked[1][1])}) share the SERP"
        )
        return MIXED_TWO
    reasons.append(f"mixed SERP: the strongest type is {top_type} with only {_percent(top_share)}")
    return MIXED


def _top3_type(snapshot: Snapshot, classes: list[ResultClass], weights: list[int]) -> str:
    votes: Counter[str] = Counter()
    first = ""
    for result, found, weight in zip(snapshot.organic, classes, weights, strict=True):
        if result.position <= TOP_THREE and found.content_type != tx.UNKNOWN:
            votes[found.content_type] += weight
            first = first or found.content_type
    if not votes:
        return ""
    best = max(votes.values())
    leaders = [name for name, weight in votes.items() if weight == best]
    return first if first in leaders else leaders[0]


def _empty(status: str, snapshot: Snapshot, today: str | None) -> dict:
    return {
        "intent": "", "content_type": tx.UNKNOWN, "content_format": None, "content_angle": None,
        "confidence": 0, "status": status, "type_shares": {}, "format_shares": {}, "format_split": False,
        "alternatives": [], "top3_type": "", "low_evidence_share": 1.0,
        "serp_features": list(snapshot.features), "featured_snippet": snapshot.featured_snippet,
        "classified_at": today or today_iso(), "source": "script",
        "reasons": ["Google returned no organic results" if status == NO_SERP else "no result could be labelled"],
    }


def _format_verdict(classes: list[ResultClass], weights: list[int], winner: str, snapshot: Snapshot,
                    thresholds: Thresholds, reasons: list[str]) -> tuple[str | None, dict[str, float], bool]:
    if winner not in tx.TYPES_WITH_FORMATS:
        return None, {}, False
    shares = _shares(_format_votes(classes, weights, winner, snapshot, reasons))
    if not shares:
        return tx.DEFAULT_FORMAT, {}, False
    top_format, top_share = next(iter(shares.items()))
    tied = list(shares.values()).count(top_share) > 1  # a tie is broken by name only, so a person picks
    split = tied or top_share < thresholds.format_dominance_share
    reasons.append(
        f"format {top_format} holds {_percent(top_share)} of the {winner} results"
        + (" — the format is split, check it" if split else "")
    )
    return top_format, shares, split


def decide(snapshot: Snapshot, classes: list[ResultClass], thresholds: Thresholds,
           custom_intents: dict[str, str] | None = None, today: str | None = None) -> dict:
    """Classification of one keyword from its labelled top 10 (`classes` follows `snapshot.organic`)."""
    if not snapshot.organic:
        return _empty(NO_SERP, snapshot, today)
    weights = [thresholds.position_weight(result.position) for result in snapshot.organic]
    reasons: list[str] = []
    type_shares = _shares(_type_votes(classes, weights, snapshot.features, reasons))
    if not type_shares:
        return _empty(UNCERTAIN, snapshot, today)
    weak = sum(w for found, w in zip(classes, weights, strict=True) if found.evidence != EVIDENCE_STRONG)
    low_evidence = round(weak / sum(weights), SHARE_DECIMALS) if sum(weights) else 1.0
    status = _status(type_shares, low_evidence, thresholds, reasons)
    winner, confidence = next(iter(type_shares.items()))
    content_format, format_shares, split = _format_verdict(classes, weights, winner, snapshot, thresholds, reasons)
    wanted = 2 if status == MIXED_TWO else MAX_ALTERNATIVES if status == MIXED else 0
    return {
        "intent": tx.intent_for(winner, content_format or "", custom_intents),
        "content_type": winner,
        "content_format": content_format,
        "content_angle": detect_angle([r.title for r in snapshot.organic], snapshot.keyword,
                                      int((today or today_iso())[:4])),
        "confidence": confidence,
        "status": status,
        "type_shares": type_shares,
        "format_shares": format_shares,
        "format_split": split,
        "alternatives": list(type_shares)[:wanted],
        "top3_type": _top3_type(snapshot, classes, weights),
        "low_evidence_share": low_evidence,
        "serp_features": list(snapshot.features),
        "featured_snippet": snapshot.featured_snippet,
        "classified_at": today or today_iso(),
        "source": "script",
        "reasons": reasons,
    }
