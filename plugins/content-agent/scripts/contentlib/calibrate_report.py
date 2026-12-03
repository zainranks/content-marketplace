"""The two calibration files people read: the SERPs to label from (no script answers in it)
and the agreement report."""
from __future__ import annotations

from contentlib import taxonomy as tx
from contentlib.niche import Niche

EMPTY = "—"
HUMAN_MIXED = "mixed"


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    return (text or EMPTY).replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list[object]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(":---" for _ in headers) + " |"]
    return lines + ["| " + " | ".join(_cell(value) for value in row) + " |" for row in rows]


def _percent(share: float | None) -> str:
    return EMPTY if share is None else f"{round(share * 100)}%"


def render_serps(niche: Niche, sample: list[dict]) -> str:
    """The top 10 of every sampled keyword, with nothing the script concluded about it."""
    types = sorted(niche.known_types | set(tx.OBSERVED_ONLY_TYPES))
    lines = [
        f"# المعايرة: السيرب اللي هتصنّف منه — {niche.name}",
        "",
        "لكل كلمة تحت: بُص على التوب 10 (أو افتح السيرب بنفسك) واكتب في `decisions/calibration.csv`:",
        "",
        "- `human_type`: نوع الصفحة اللي جوجل بيكافئه للكلمة دي.",
        "- `human_format`: الفورمات، لو النوع `blog_post` بس.",
        f"- لو السيرب مختلط فعلًا ومفيش نوع غالب اكتب `{HUMAN_MIXED}`.",
        "- لو فيه شخص تاني هيصنّف، يكتب في `human2_type` / `human2_format` من غير ما يشوف إجاباتك.",
        "",
        f"الأنواع المسموحة: {' · '.join(f'`{name}`' for name in types)} · `{HUMAN_MIXED}`",
        "",
        f"الفورمات المسموحة: {' · '.join(f'`{name}`' for name in tx.CONTENT_FORMATS)}",
        "",
        "مهم: ما تفتحش `reports/classification.md` قبل ما تخلص؛ التصنيف اليدوي لازم يكون مستقل عن السكريبت.",
        "",
    ]
    for number, record in enumerate(sample, start=1):
        features = ", ".join(record["classification"]["serp_features"]) or EMPTY
        rows = [[row["position"], row["title"], row["url"]] for row in record["results"]]
        lines += [f"## {number}. {record['keyword']}", "", f"- SERP features: {features}", "",
                  *_table(["#", "العنوان", "الرابط"], rows), ""]
    return "\n".join(lines)


def _summary(result: dict) -> list[str]:
    verdict = "✅ عدّت" if result["passed"] else "❌ لسه ما عدّتش"
    lines = [
        f"- النتيجة: **{verdict}** (المطلوب اتفاق ≥ {_percent(result['target'])} على كل الكلمات المختارة)",
        f"- كلمات اتصنّفت يدويًا: {result['labelled']} · لسه فاضية: {result['unlabelled']}",
        f"- السكريبت حسم: {result['settled']} من {result['labelled']} ({_percent(result['settled_share'])})، "
        "والباقي أحاله لإنسان (SERP مختلط أو إشارات ضعيفة)",
        f"- الاتفاق الكلي (نوع + فورمات) على اللي اتحسم: **{_percent(result['overall_agreement'])}**",
        f"- الاتفاق على النوع: {_percent(result['type_agreement'])} · على الفورمات: "
        f"{_percent(result['format_agreement'])}",
    ]
    if result["human_agreement"] is not None:
        lines.append(f"- اتفاق الشخصين مع بعض (سقف الدقة الممكن): {_percent(result['human_agreement'])}")
    return [*lines, ""]


def _disagreements(result: dict) -> list[str]:
    if not result["disagreements"]:
        return []
    lines = ["## الاختلافات (السكريبت × الإنسان)", ""]
    for item in result["disagreements"]:
        lines += [f"### {item['keyword']}", "", f"- السكريبت: `{item['script']}` · الإنسان: `{item['human']}`",
                  "- أسباب السكريبت:", *[f"  - {reason}" for reason in item["reasons"]], ""]
        rows = [[r["position"], r["domain"], r["label"], "; ".join(r["signals"])] for r in item["results"]]
        lines += [*_table(["#", "الدومين", "تصنيف السكريبت", "الإشارات"], rows), ""]
    return lines


def _deferred(result: dict) -> list[str]:
    if not result["deferred"]:
        return []
    rows = [[item["keyword"], f"`{item['status']}`", f"`{item['human']}`",
             " · ".join(f"{name} {_percent(share)}" for name, share in item["type_shares"].items())]
            for item in result["deferred"]]
    return ["## كلمات السكريبت أحالها لإنسان", "",
            *_table(["الكلمة", "حالة السيرب", "تصنيف الإنسان", "توزيع الأنواع"], rows), ""]


def _tuning(result: dict) -> list[str]:
    rows = [["/".join(str(w) for w in option["weights"]), option["type_dominance_share"],
             _percent(option["overall_agreement"]), _percent(option["settled_share"]),
             "الحالي" if option["current"] else ""] for option in result["tuning"]]
    return [
        "## تجربة أوزان وحدود تانية على نفس التصنيف اليدوي", "",
        *_table(["أوزان المراكز (1-3 / 4-6 / 7-10)", "حد النوع الغالب", "الاتفاق", "نسبة المحسوم", ""], rows), "",
        "لتطبيق صف: حط القيم تحت `thresholds:` في `niche.md` (`weight_rank_1_3`, `weight_rank_4_6`, "
        "`weight_rank_7_10`, `type_dominance_share`)، وبعدها `content-agent validate run` (السيرب من الكاش، "
        "من غير تكلفة) ثم `content-agent calibrate score`.",
        "",
    ]


def render_report(niche: Niche, result: dict) -> str:
    lines = [f"# تقرير المعايرة (Calibration) — {niche.name}", "", f"- تاريخ القياس: {result['scored_at'][:10]}",
             *_summary(result), *_disagreements(result), *_deferred(result), *_tuning(result)]
    if not result["passed"]:
        lines += [
            "## الخطوة الجاية", "",
            "راجِع الاختلافات: لو السكريبت غلطان عدّل القواعد أو الأوزان (أو ضيف نوع خاص بالنيتش في `niche.md`)، "
            "ولو التصنيف اليدوي هو اللي محتاج تصحيح عدّله في `decisions/calibration.csv`، وأعد القياس. "
            "لحد ما المعايرة تعدّي، كل تصنيف يتراجع يدويًا قبل الموافقة.",
            "",
        ]
    return "\n".join(lines)
