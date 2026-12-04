"""reports/blind-eval.md: the blind rating outcome (Arabic, technical tokens in English)."""
from __future__ import annotations

from contentlib.covmd import number, percent, table
from contentlib.niche import Niche

CRITERIA = ("accuracy", "usefulness", "natural_language")
CRITERIA_HEADERS = ["accuracy_1_5", "usefulness_1_5", "natural_language_1_5"]


def _sources(result: dict) -> list[str]:
    rows = [[name, s["items"], s["rated"], *(number(s[c]) for c in CRITERIA), percent(s["publish_rate"])]
            for name, s in result["sources"].items()]
    headers = ["المصدر", "مقالات", "اتقيّمت", *CRITERIA_HEADERS, "would_publish (نسبة yes)"]
    return ["## النتيجة لكل مصدر", "", *table(headers, rows), ""]


def _gap(result: dict) -> list[str]:
    gap = result["gap"]
    if gap is None:
        return ["## الفرق بين الإيجنت والبشري", "",
                "مفيش مقارنة: محتاجين مقالات `agent` و `human` الاتنين متقيّمين. "
                "حط مقالات بشرية في `evals/reference/*.md` وأعد `eval blind-pack`.", ""]
    rows = [[name, f"{gap[name]:+g}"] for name in CRITERIA]
    rows.append(["would_publish", f"{gap['publish_rate'] * 100:+.0f} نقطة مئوية"])
    return ["## الفرق بين الإيجنت والبشري (agent − human)", "",
            *table(["المعيار", "الفرق"], rows), "",
            "الفرق السالب = المقالات البشرية أعلى تقييمًا. العينة صغيرة غالبًا، فاقراه كمؤشر مش كحكم.", ""]


def _items(result: dict) -> list[str]:
    rows = [[i["item"], i["source"], i["ref"], i["accuracy"], i["usefulness"], i["natural_language"],
             "yes" if i["would_publish"] else "no", i["notes"]] for i in result["items"]]
    return ["## كل مقال (بعد كشف المصدر)", "",
            *table(["item", "source", "ref", *CRITERIA_HEADERS, "would_publish", "notes"], rows), ""]


def render_report(niche: Niche, result: dict) -> str:
    lines = [f"# التقييم الأعمى — {niche.name}", "",
             f"- مقالات اتقيّمت: {result['rated']}", ""]
    if result["unrated"]:
        lines += [f"- لسه من غير تقييم: {', '.join(result['unrated'])}", ""]
    return "\n".join([*lines, *_sources(result), *_gap(result), *_items(result)])
