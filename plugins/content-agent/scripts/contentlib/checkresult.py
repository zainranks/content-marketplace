"""The shape of one review check (DESIGN section 5.7) and the plan's check labels."""
from __future__ import annotations

PASS, FAIL, WARN, NEEDS_JUDGMENT = "pass", "fail", "warn", "needs_judgment"

LABELS = {
    "format_structure": "هيكل الفورمات",
    "semantic_coverage": "Semantic Coverage",
    "paa_questions": "أسئلة PAA المختارة",
    "featured_snippet": "استهداف الـ Featured Snippet",
    "internal_links": "اللينكات الداخلية",
    "niche_rules": "قواعد النيتش",
    "information_gain": "Information Gain موجود",
    "main_keyword_placement": "الكيوورد الأساسية في العنوان/المقدمة/H2",
    "fact_check": "صحة المعلومات",
    "over_optimization": "حشو الكيوورد",
    "meta": "الميتا",
}
SCORE_DIGITS = 4


def make_result(check_id: str, status: str, *, score: float | None = None, threshold: float | None = None,
                details: list[str] | None = None, missing: list[str] | None = None) -> dict:
    return {
        "id": check_id,
        "label": LABELS[check_id],
        "status": status,
        "score": None if score is None else round(score, SCORE_DIGITS),
        "threshold": threshold,
        "details": list(details or []),
        "missing": list(missing or []),
    }


def ratio(part: int, whole: int) -> float:
    """part / whole, with an empty whole counting as complete."""
    return 1.0 if whole == 0 else part / whole
