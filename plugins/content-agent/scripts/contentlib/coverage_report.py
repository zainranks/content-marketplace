"""reports/coverage.md: the audit as a document the team reads (Arabic, technical tokens in English)."""
from __future__ import annotations

from contentlib import taxonomy as tx
from contentlib.covmd import percent, table

MAX_LISTED = 50  # a list longer than this is cut; the full list is in runs/coverage/audit.json


def _cut(rows: list, label: str) -> list[str]:
    return [f"_({len(rows) - MAX_LISTED} {label} زيادة في `runs/coverage/audit.json`)_", ""] \
        if len(rows) > MAX_LISTED else []


def _coverage(audit: dict) -> list[str]:
    covered = audit["coverage"]
    rows = [[p["id"], p["total"], *(p["by_status"][s] for s in tx.STATUSES), percent(p["written_share"]),
             percent(p["published_share"]), f"{p['hub']['id']} ({p['hub']['status']})"]
            for p in covered["pillars"]]
    overall = covered["overall"]
    rows.append(["**الكل**", overall["total"], *(overall["by_status"][s] for s in tx.STATUSES),
                 percent(overall["written_share"]), percent(overall["published_share"]), "—"])
    headers = ["Pillar", "صفحات", *tx.STATUSES, "مكتوب (written+published)", "منشور", "الـ hub"]
    return ["## التغطية لكل Pillar", "", *table(headers, rows), ""]


def _missing(audit: dict) -> list[str]:
    pages = audit["missing_pages"]
    if not pages:
        return ["## الصفحات الناقصة", "", "مفيش صفحات ناقصة: كل الخريطة مكتوبة.", ""]
    rows = [[p["priority"], p["id"], p["main_keyword"], p["status"], p["pillar_id"], p["search_volume"]]
            for p in pages[:MAX_LISTED]]
    return ["## الصفحات الناقصة (بالأولوية)", "", *table(["#", "page", "الكيوورد", "status", "Pillar", "volume"], rows),
            "", *_cut(pages, "صفحة")]


def _links(audit: dict) -> list[str]:
    links = audit["links"]
    if links.get("enabled") is False:
        return ["## اللينكات الداخلية", "", "اللينكات الداخلية مقفولة في النيش ده (internal_links: false): "
                "فحص الـ Orphans والينكات الناقصة مقفول.", ""]
    lines = ["## اللينكات الداخلية", "", f"- مقالات اتفحصت: {links['drafts_checked']}",
             f"- مكسورة (الهدف مش في الخريطة): {len(links['broken'])}",
             f"- ناقصة (الخريطة مخططة لها لينك والدرافت مفيهوش): {len(links['missing'])}",
             f"- مستنية (الهدف لسه ما اتنشرش): {len(links['waiting'])}",
             f"- Orphans (مفيش صفحة بتلينك لها في الخطة): {len(links['orphans'])}", ""]
    for title, key in (("مكسورة", "broken"), ("ناقصة", "missing")):
        if links[key]:
            rows = [[i["page"], i["target"]] for i in links[key]]
            lines += [f"### {title}", "", *table(["page", "target"], rows), ""]
    if links["waiting"]:
        rows = [[i["page"], i["target"], i["target_status"]] for i in links["waiting"]]
        lines += ["### مستنية النشر", "", *table(["page", "target", "status الهدف"], rows), ""]
    if links["orphans"]:
        lines += ["### Orphans", "", *(f"- {page_id}" for page_id in links["orphans"]), ""]
    return lines


def _stale(audit: dict) -> list[str]:
    stale = audit["stale"]
    if not stale:
        return ["## التصنيفات القديمة", "", "كل التصنيفات في الحد المسموح.", ""]
    rows = [[s["id"], s["classified_at"], s["age_days"]] for s in stale[:MAX_LISTED]]
    return ["## التصنيفات القديمة", "", *table(["page", "classified_at", "العمر (يوم)"], rows), "",
            *_cut(stale, "صفحة")]


def _decision(section: dict, page_id: str) -> str:
    """What a person already answered for this page, as a table cell (empty while it is open)."""
    found = section.get("decided", {}).get(page_id)
    return f"تفضل زي ما هي ({found['by']}، {found['at']})" if found else "—"


def _shifted(section: dict) -> list[str]:
    rows = [[i["id"], i["keyword"], i["old"], i["new"], i["action"], _decision(section, i["id"])]
            for i in section["shifted"]]
    lines = ["### صفحات نوع السيرب بتاعها اتغير", "",
             *(table(["page", "الكيوورد", "كان", "بقى", "action", "القرار"], rows) if rows else ["مفيش تغيير."]),
             ""]
    if any(i["action"] == "reported" for i in section["shifted"]):
        lines += ["`reported` = اتسجّل بس والخريطة ما اتغيّرتش: الصفحة لسه مش منشورة، أو نوعها متحدد يدوي "
                  "وعمره ما اتقارن بالسيرب.", ""]
    return lines


def _how_to_decide(section: dict) -> list[str]:
    """The answers a person can give to a finding, as commands (only while something is open)."""
    decided = section.get("decided", {})
    waiting = [i["id"] for i in [*section["shifted"], *section["unsettled"]] if i["id"] not in decided]
    if not waiting:
        return []
    return [
        "### القرار (إنسان، صفحة صفحة)", "",
        "- **الصفحة تفضل زي ما هي** من غير إعادة كتابة: `content-agent coverage keep <page> --by \"<الاسم>\"` "
        "(بيسجّل القراءة فما تتبلّغش تاني، وبيرجّع الصفحة `published` لو الفحص كان نقلها).",
        "- **إعادة كتابة**: `content-agent brief data <page> --refresh`، وبعدها `brief reclassify` (النوع الجديد) "
        "أو `brief keep` (نفس النوع) وبريف جديد.",
        "- صفحة `written` لازم ترجع `briefed` الأول: `content-agent map set-status <page> briefed --by \"<الاسم>\"`.",
        "",
    ]


def _intent(audit: dict) -> list[str]:
    section = audit["intent_shift"]
    if not section["checked"]:
        return ["## Intent Shift", "",
                f"لسه ما اتفحصش: {section['due']} صفحة (منشورة ومكتوبة) محتاجة إعادة فحص للسيرب.",
                f"الأمر (مدفوع، هيطلب موافقة على التكلفة): `{section['command']}`", ""]
    lines = ["## Intent Shift", "",
             f"- آخر فحص للسيرب: {section.get('checked_at', '—')} · صفحات اتفحصت: {section['due']} · "
             f"من غير تغيير: {section['unchanged']} · سيرب عمره ما كان واضح: {section.get('unclear', 0)} · "
             f"تكلفة تقريبية: ${section['estimate']['usd']:.2f}",
             f"- لإعادة الفحص (مدفوع): `{section['command']}`", "", *_shifted(section)]
    if section["unsettled"]:
        rows = [[u["id"], u["keyword"], u["status"], _decision(section, u["id"])] for u in section["unsettled"]]
        lines += ["### سيرب كان واضح وما بقاش (ما اتغيّرش حاجة في الخريطة)", "",
                  *table(["page", "الكيوورد", "حالة السيرب", "القرار"], rows), ""]
    lines += _how_to_decide(section)
    if section["errors"]:
        lines += ["### أخطاء", "", *table(["الكيوورد", "الخطأ"], list(section["errors"].items())), ""]
    return lines


def _links_summary(audit: dict) -> str:
    if audit["links"].get("enabled") is False:
        return "اللينكات الداخلية: مقفولة في النيش ده، مش بتتفحص"
    summary = audit["summary"]
    return (f"لينكات مكسورة: {summary['broken_links']} · ناقصة: {summary['missing_links']} · "
            f"مستنية: {summary['waiting_links']} · Orphans: {summary['orphans']}")


def render_report(audit: dict) -> str:
    summary = audit["summary"]
    head = [
        f"# Coverage Audit — {audit['niche']}", "", f"التاريخ: {audit['generated_at']}", "",
        f"- الصفحات: {summary['pages']} · مكتوب: {percent(summary['written_share'])} · "
        f"منشور: {percent(summary['published_share'])}",
        f"- ناقص: {summary['missing_pages']} · {_links_summary(audit)}",
        f"- تصنيفات قديمة: {summary['stale_classifications']} · Intent Shift: {summary['intent_shifts']}", "",
    ]
    return "\n".join([*head, *_coverage(audit), *_missing(audit), *_links(audit), *_stale(audit), *_intent(audit)])
