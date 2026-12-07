"""The SEO Acuity part of the rendered brief: plan, conversion map and terms (standards §5)."""
from __future__ import annotations

EMPTY = "—"


def _line(value: object) -> str:
    text = " ".join(str(value).split()) if value not in (None, "") else ""
    return text or EMPTY


def _bullets(values: object) -> str:
    items = [_line(v) for v in values] if isinstance(values, list) else []
    return "\n".join(f"- {v}" for v in items) if items else EMPTY


def _terms(values: object) -> str:
    items = [str(v) for v in values] if isinstance(values, list) else []
    return "، ".join(items) if items else EMPTY


def _objections(values: object) -> str:
    rows = [v for v in values if isinstance(v, dict)] if isinstance(values, list) else []
    return _bullets([f"{_line(r.get('objection'))} → {_line(r.get('answered_in'))}" for r in rows])


def _conversion(conversion: dict) -> list[str]:
    return ["## خريطة التحويل", f"- العرض (Offer): {_line(conversion.get('offer'))}",
            f"- عنوان الـ Hard CTA: {_line(conversion.get('hard_cta_heading'))}",
            f"- زر الـ CTA: {_line(conversion.get('cta_button') or '[CTA button placeholder]')}",
            "### أماكن الـ Soft CTA", _bullets(conversion.get("soft_cta_spots")),
            "### الاعتراضات (objection → answered_in)", _objections(conversion.get("objections"))]


def render(brief: dict) -> str:
    """The plan, conversion and terms sections as markdown (empty fields show a dash)."""
    conversion = brief.get("conversion") if isinstance(brief.get("conversion"), dict) else {}
    sources = "نعم" if brief.get("sources_section") else "لا"
    lines = ["", "## خطة ما قبل الكتابة (SEO Acuity)",
             f"- نوع المقال: {_line(brief.get('article_type'))} | النبرة: {_line(brief.get('tone'))}",
             f"- Search intent: {_line(brief.get('search_intent_statement'))}",
             f"- Originality signal: {_line(brief.get('originality_signal'))}",
             f"- قسم المصادر: {sources}",
             "### Information Gain items", _bullets(brief.get("information_gain_items")),
             "### Topic terms", _terms(brief.get("topic_terms")),
             "### Audience terms", _terms(brief.get("audience_terms")),
             "### محتوى العميل (source_content)", _bullets(brief.get("source_content")),
             *_conversion(conversion), ""]
    return "\n".join(lines)
