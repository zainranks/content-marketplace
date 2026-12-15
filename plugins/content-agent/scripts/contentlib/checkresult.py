"""The shape of one review check (DESIGN section 5.7) and the plan's check labels."""
from __future__ import annotations

PASS, FAIL, WARN, NEEDS_JUDGMENT = "pass", "fail", "warn", "needs_judgment"

LABELS = {
    "format_structure": "هيكل الفورمات",
    "exact_sections": "أقسام القالب بالضبط",
    "semantic_coverage": "Semantic Coverage",
    "paa_questions": "أسئلة PAA المختارة",
    "featured_snippet": "استهداف الـ Featured Snippet",
    "internal_links": "اللينكات الداخلية",
    "niche_rules": "قواعد النيتش",
    "information_gain": "Information Gain موجود",
    "main_keyword_placement": "الكيوورد الأساسية في العنوان/المقدمة/H2",
    "fact_check": "صحة المعلومات",
    "over_optimization": "حشو الكيوورد",
    "length": "الطول",
    "meta": "الميتا",
    "fanout_coverage": "تغطية أسئلة الـ Fan-out",
    "answer_first": "الإجابة أولًا في المقدمة",
    "lead_density": "بداية كل H2 بإجابة قصيرة",
    "sentence_length": "طول الجمل",
    "fact_density": "كثافة المعلومات المحددة",
    "structure": "قوائم وجداول",
    "standards_structure": "هيكل معايير الكتابة",
    "standards_style": "أسلوب معايير الكتابة",
    "standards_headings": "عناوين معايير الكتابة",
    "standards_media": "خريطة الـ CTA والفيديوهات",
    "standards_judgment": "حكم المراجِع على المعايير",
    "arabic_register": "العربية الفصحى",
}
SCORE_DIGITS = 4
COUNT_CHECKS = frozenset({"length", "sentence_length"})  # their score is a count (words), not a share
PERCENT = 100
PERCENT_DECIMALS = 1


def score_text(check_id: str, value: float | None) -> str:
    """A score or threshold as people read it: 2.5%, 85%, or a plain count."""
    if value is None:
        return "-"
    if check_id in COUNT_CHECKS:
        return str(int(value))
    return f"{round(value * PERCENT, PERCENT_DECIMALS):g}%"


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


def rules_result(check_id: str, fatal: list[list[str]], soft: list[list[str]]) -> dict:
    """A check made of rules, each a list of problem messages: any fatal message fails it, a soft one warns."""
    rules = [*fatal, *soft]
    clean = sum(1 for messages in rules if not messages)
    missing = [message for messages in rules for message in messages]
    status = FAIL if any(fatal) else WARN if any(soft) else PASS
    return make_result(check_id, status, score=ratio(clean, len(rules)), threshold=1.0, missing=missing,
                       details=[f"{clean} من {len(rules)} قاعدة سليمة"])
