"""Named thresholds and limits. Every value marked [مطلوب] in the plan can be overridden per niche
under `thresholds:` in niche.md."""
from __future__ import annotations

from dataclasses import dataclass, fields

from contentlib.errors import UserFixableError

TOP_N_RESULTS = 10
SERP_DEPTH = 20  # two result pages on mobile, so a full organic top 10 comes back
DEFAULT_DEVICE = "mobile"
DEFAULT_SKIP_TABS = ("redirection", "All old Urls", "Template", "Sheet2", "Writer")
DEFAULT_EXISTING_MARKER = ("existing", "existing page", "صفحة موجودة")
FETCH_WORKERS = 8
VOLUME_TIE_RATIO = 0.2  # volumes within 20% count as a tie when choosing a group head
ANGLE_MIN_TITLES = 3  # a content angle must appear in this many top-10 titles
SNIPPET_PARAGRAPH_MIN_WORDS = 40
SNIPPET_PARAGRAPH_MAX_WORDS = 60
INTRO_WORDS = 100  # the main keyword must appear within the first N words
ENTITY_MIN_DOC_SHARE = 0.5  # a term is a Must Cover candidate when half of the parsed pages use it
HEADING_MIN_PAGES = 2
PRIORITY_OPPORTUNITY_WEIGHT = 0.7
PRIORITY_IMPORTANCE_WEIGHT = 0.3
ROLE_IMPORTANCE = {"hub": 1.0, "core": 0.7, "supporting": 0.4}
DEFAULT_EASE = 0.5  # used when keyword difficulty is unknown
GAP_MAX_COMPETITOR_RANK = 20
GAP_LIMIT_PER_COMPETITOR = 200
GAP_MAX_PROPOSALS = 100
META_TITLE_MAX_CHARS = 60
META_DESCRIPTION_MAX_CHARS = 155
EVIDENCE_MIN_WORDS = 4  # a reviewer's quote must be at least this long (unless the judged item is shorter)
CALIBRATION_KEYWORDS = 50  # plan 5.7: the first 50 keywords are labelled by hand
CALIBRATION_TARGET = 0.90  # script/human agreement needed before the automation is trusted

MAX_APPROVAL_REQUESTS = 50  # plan §9: above this many requests a person approves the cost; a niche may only go lower
REQUEST_LIMIT_FIELD = "approval_request_threshold"

_SHARE_FIELDS = (
    "semantic_coverage", "fanout_coverage", "type_dominance_share", "two_type_mixed_share",
    "format_dominance_share", "max_unknown_share", "keyword_density_max", "lead_density_min",
)
_FLOAT_FIELDS = ("fact_density_min",)  # decimals that may exceed 1 (facts per 100 words)


@dataclass(frozen=True)
class Thresholds:
    min_search_volume: int = 10
    semantic_coverage: float = 0.85
    fanout_coverage: float = 0.8
    min_shared_urls: int = 4
    type_dominance_share: float = 0.60
    two_type_mixed_share: float = 0.80
    format_dominance_share: float = 0.50
    max_unknown_share: float = 0.40
    weight_rank_1_3: int = 3
    weight_rank_4_6: int = 2
    weight_rank_7_10: int = 1
    serp_cache_ttl_days: int = 30
    volume_cache_ttl_days: int = 90
    classification_max_age_days: int = 60
    max_review_rounds: int = 3
    keyword_density_max: float = 0.025
    approval_request_threshold: int = MAX_APPROVAL_REQUESTS
    brief_top_pages: int = 10
    onpage_top_pages: int = 5
    lead_max_words: int = 60
    lead_density_min: float = 0.8
    sentence_words_max_en: int = 20
    sentence_words_max_ar: int = 25
    fact_density_min: float = 0.5

    @classmethod
    def from_mapping(cls, overrides: dict | None) -> Thresholds:
        """Defaults plus the niche's overrides; unknown keys and impossible values fail fast."""
        overrides = overrides or {}
        if not isinstance(overrides, dict):
            raise UserFixableError("thresholds must be a mapping of name: value")
        known = [f.name for f in fields(cls)]
        unknown = sorted(set(overrides) - set(known))
        if unknown:
            raise UserFixableError(
                f"Unknown threshold(s) in niche.md: {', '.join(unknown)}. Known: {', '.join(sorted(known))}"
            )
        return cls(**{name: _cast_threshold(name, raw) for name, raw in overrides.items()})

    def position_weight(self, position: int) -> int:
        """Rank weight from plan 5.4: positions 1-3, 4-6 and 7-10."""
        if 1 <= position <= 3:
            return self.weight_rank_1_3
        if 4 <= position <= 6:
            return self.weight_rank_4_6
        if 7 <= position <= TOP_N_RESULTS:
            return self.weight_rank_7_10
        return 0


def _cast_threshold(name: str, raw: object) -> int | float:
    is_share = name in _SHARE_FIELDS
    is_float = is_share or name in _FLOAT_FIELDS
    try:
        value = float(raw) if is_float else int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise UserFixableError(f"Threshold {name} must be a number, got {raw!r}") from exc
    if is_share and not 0 < value <= 1:
        raise UserFixableError(f"Threshold {name} must be between 0 and 1, got {value}")
    if not is_share and value < 0:
        raise UserFixableError(f"Threshold {name} must not be negative, got {value}")
    if name == REQUEST_LIMIT_FIELD and value > MAX_APPROVAL_REQUESTS:
        raise UserFixableError(
            f"Threshold {name} can be lowered but not raised past {MAX_APPROVAL_REQUESTS} (plan §9: a person "
            f"approves every run above {MAX_APPROVAL_REQUESTS} requests), got {value}"
        )
    return value


# fact check
CITATION_WINDOW_CHARS = 160  # a citation must start within this many characters after its quote
FACTCHECK_SUGGESTION_MIN_SHARE = 0.5  # a "closest unit" must hold at least this share of the quote words
FACTCHECK_RULE_QUOTE_CHARS = 200  # a rule issue quotes the paragraph, trimmed to this length
