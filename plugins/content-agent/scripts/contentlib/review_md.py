"""Render `reviews/<id>.review.md`: the Arabic report the writer and the editor read."""
from __future__ import annotations

from contentlib.checkresult import FAIL, NEEDS_JUDGMENT, PASS, WARN

STATUS_AR = {PASS: "نجح", FAIL: "فشل", WARN: "تحذير", NEEDS_JUDGMENT: "يحتاج حكم المراجِع"}
VERDICT_AR = {"pending": "قيد المراجعة", "pass": "نجح", "revise": "يحتاج تعديل", "escalate": "يحوَّل لإنسان"}
PERCENT = 100


def _percent(value: float | None) -> str:
    return "-" if value is None else f"{value * PERCENT:.1f}%"


def _table(checks: list[dict]) -> list[str]:
    lines = ["| الفحص | النتيجة | الدرجة | الحد |", "| --- | --- | --- | --- |"]
    for check in checks:
        lines.append(
            f"| {check['label']} | {STATUS_AR.get(check['status'], check['status'])} | "
            f"{_percent(check['score'])} | {_percent(check['threshold'])} |"
        )
    return lines


def _missing_section(review: dict) -> list[str]:
    lines = ["## الناقص بالتحديد", ""]
    open_checks = [c for c in review["checks"] if c["status"] in (FAIL, NEEDS_JUDGMENT)]
    for check in open_checks:
        lines.append(f"### {check['label']} (`{check['id']}`)")
        lines += [f"- {item}" for item in check["missing"] or check["details"]]
        lines.append("")
    pending = review.get("needs_judgment") or []
    if pending:
        lines.append("### عناصر تنتظر حكم المراجِع")
        lines += [f"- `{item['id']}` ({item['kind']}): {item['label']}" for item in pending]
        lines.append("")
    if not open_checks and not pending:
        lines += ["لا يوجد ناقص.", ""]
    return lines


def _notes_section(review: dict) -> list[str]:
    notes = [f"- {line}" for check in review["checks"] if check["status"] == WARN
             for line in (check["missing"] or check["details"])]
    notes += [f"- لغة: {line}" for line in review.get("warnings", [])]
    rejected = (review.get("judgments") or {}).get("rejected", [])
    notes += [f"- حكم مرفوض `{r['id']}`: {r['reason']}" for r in rejected]
    return ["## تنبيهات", "", *notes, ""] if notes else []


def _next_step(review: dict, max_rounds: int) -> str:
    verdict, page_id = review["verdict"], review["page_id"]
    if verdict == "pass":
        return "الدرافت عدّى المراجعة، وحالة الصفحة في الخريطة صارت `written`."
    if verdict == "escalate":
        return f"وصلنا للحد الأقصى ({max_rounds} لفات) من غير نجاح، فالصفحة تروح لمراجعة إنسان."
    if verdict == "revise":
        return (f"يرجع الدرافت للرايتر بالقايمة أعلاه، وبعد التعديل: `content-agent review run {page_id}` "
                f"(الجولة {review['round'] + 1} من {max_rounds}).")
    return (f"يكتب المراجِع أحكامه في `reviews/{page_id}.judgments.json` ثم: "
            f"`content-agent review finalize {page_id}`.")


def render(review: dict, max_rounds: int) -> str:
    head = [
        f"# مراجعة: {review['page_id']}", "",
        f"- الجولة: {review['round']} من {max_rounds}",
        f"- القرار: {VERDICT_AR.get(review['verdict'], review['verdict'])}", "",
    ]
    body = [*_table(review["checks"]), "", *_missing_section(review), *_notes_section(review)]
    tail = ["## الخطوة التالية", "", _next_step(review, max_rounds), ""]
    return "\n".join([*head, *body, *tail])
