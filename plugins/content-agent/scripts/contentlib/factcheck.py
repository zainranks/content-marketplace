"""Fact-check engine: quotes are verified against the niche corpora and trigger/require rules
are applied. Contract: docs/dev/DESIGN.md section 5.8. Filled in by the factcheck owner."""
from __future__ import annotations

from contentlib.niche import Niche


def run_factcheck(niche: Niche, draft_text: str) -> list[dict]:
    """Issues found in the draft. Empty when the niche has no fact_check config."""
    return []
