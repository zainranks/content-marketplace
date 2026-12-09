"""What a validation run leaves for people (plan §4-B output, §5.4-6): the decision file a human
approves, the Arabic report, the reason behind every label, and the keyword suggestions taken
from People Also Ask, related searches and the Labs ideas of `validate ideas`.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from contentlib import decisions, gates, validate_review
from contentlib.niche import Niche
from contentlib.store import read_csv, read_json, write_csv, write_text
from contentlib.textutils import normalize_text

SUGGESTIONS_FILE = "suggestions.csv"
SUGGESTION_COLUMNS = ["keyword", "source", "search_volume", "seen_in", "from_keywords", "decision"]
IDEAS_FOLDER, IDEAS_FILE = "validation", "ideas.json"
HUMAN_COLUMNS = ("final_type", "final_format", "final_angle", "reviewer_notes")
LIST_SEPARATOR = "; "
MAX_SOURCES_LISTED = 5
EMPTY = "—"
EXCEPTIONS_TITLE = "## استثناءات تحتاج قرارك"
NO_EXCEPTIONS = "مفيش استثناءات: كل الصفحات متوافقة مع الشيت، والقرارات متعبّية باقتراح السكريبت."
EXISTING_PAGE_LABEL = " (صفحة موجودة في الخريطة)"
ALLOWED_DECISIONS = ("`keep` · `merge → <keyword>` · `separate page` · `different page type` · `not a fit` · "
                     "`drop (no volume)` · `drop (wrong intent)`")
ACTIONS = {
    "mixed_two": "نوعين مسيطرين على السيرب: اختار نوع التوب 3 (`{top3}`) أو اعملهم صفحتين لو الموقع يقدر",
    "mixed": "SERP مختلط: حدّد النوع بنفسك أو استبعد الكلمة",
    "uncertain": "الإشارات ضعيفة: شغّل `content-agent {command} onpage` أو راجِع النتايج وحدّد النوع",
    "no_serp": "مفيش نتايج أو السحب فشل: أعد التشغيل بـ `content-agent {command} {run_action}`",
}
FLAG_LEGEND = (
    "`low_volume` حجم البحث أقل من الحد · `volume_unknown` مفيش رقم لحجم البحث · "
    "`format_split` النوع واضح بس الفورمات مقسوم · `not_supported` النوع مش ضمن أنواع الموقع في `niche.md` · "
    "`fetch_error` سحب السيرب فشل"
)


@dataclass(frozen=True)
class Target:
    """One flavour of validation (the team's keywords, or the gap keywords) and its files."""

    gate: str
    title: str
    report: str
    classification_report: str
    suggestions: bool = True
    extra_columns: tuple[str, ...] = ()  # more decision-file columns, filled from record["extra"]
    editable_extra: tuple[str, ...] = ()  # the extra columns a human decides (kept on a re-run)
    review_steps: tuple[str, ...] = ()  # more things to check before approving
    after_approval: tuple[str, ...] = ()  # what to run once the file is approved
    command: str = "validate"  # the command group that works on this run...
    run_action: str = "run"  # ...and its action that produces the run


VALIDATION = Target("validation", "تقرير فحص الكلمات (Keyword Validation)", "validation.md", "classification.md")


def _text(value: object) -> str:
    return "" if value is None else str(value)


def _cell(value: object) -> str:
    return (_text(value) or EMPTY).replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list[object]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(":---" for _ in headers) + " |"]
    return lines + ["| " + " | ".join(_cell(value) for value in row) + " |" for row in rows]


def _shares(shares: dict[str, float]) -> str:
    return " · ".join(f"{name} {round(share * 100)}%" for name, share in shares.items()) or EMPTY


# ---- decisions/<gate>.csv
def default_decision(suggestion: str, needs_review: bool = False) -> str:
    """What `decision` is prefilled with: the suggestion, except where a human has to choose."""
    return "" if needs_review or suggestion == decisions.MIXED_SUGGESTION else suggestion


def _carried(previous: dict | None, suggestion: str, needs_review: bool = False) -> dict:
    """The human's cells from the previous file; their decision only if they had changed it."""
    fresh = default_decision(suggestion, needs_review)
    if previous is None:
        return {"decision": fresh, **{column: "" for column in HUMAN_COLUMNS}}
    old_decision = (previous.get("decision") or "").strip()
    was_review = (previous.get("needs_review") or "").strip() == validate_review.YES
    edited = old_decision != default_decision((previous.get("suggested_decision") or "").strip(), was_review)
    return {"decision": old_decision if edited else fresh,
            **{column: (previous.get(column) or "").strip() for column in HUMAN_COLUMNS}}


def _extra_cells(record: dict, previous: dict | None, target: Target) -> dict:
    """The target's own columns: what the script measured, except where a human already chose."""
    measured = record.get("extra") or {}
    cells = {}
    for column in target.extra_columns:
        chosen = (previous or {}).get(column) if column in target.editable_extra else None
        cells[column] = (chosen or "").strip() or _text(measured.get(column))
    return cells


def _candidates(record: dict) -> list[str]:
    """The SERP phrases offered to replace a record's sheet keyword (the best one first)."""
    best = (record.get("main_keyword_candidate") or {}).get("candidate")
    checked = [found.get("candidate") for found in record.get("main_keyword_candidates_checked") or []]
    return [phrase.strip() for phrase in dict.fromkeys([best, *checked]) if phrase and phrase.strip()]


def _previous_row(record: dict, previous: dict[str, dict], taken: frozenset[str]) -> tuple[dict | None, str]:
    """The row a person left for this record and the keyword cell to write: the record's keyword, or the
    suggested main keyword the person wrote there to accept it (unless another record's keyword is that
    phrase, or an earlier record already took that row)."""
    old = previous.get(normalize_text(record["keyword"]))
    if old is not None:
        return old, record["keyword"]
    for phrase in _candidates(record):
        key = normalize_text(phrase)
        if key not in taken and key in previous:
            return previous[key], previous[key]["keyword"].strip()
    return None, record["keyword"]


def decision_rows(records: list[dict], previous_rows: list[dict], target: Target = VALIDATION,
                  import_pages: dict[str, dict] | None = None) -> list[dict]:
    """One row per keyword. A re-run refreshes the script's columns and keeps what a human wrote,
    including a suggested main keyword the person wrote in the `keyword` cell to accept it.

    With `import_pages` (an imported mastersheet) the rows a person must decide are marked
    `needs_review` and keep a blank `decision`; every other row is prefilled with the suggestion.
    """
    previous = {normalize_text(row.get("keyword", "")): row for row in previous_rows}
    taken = frozenset(normalize_text(record["keyword"]) for record in records)
    cells = validate_review.review_cells(records, import_pages)
    rows = []
    for record, review in zip(records, cells, strict=True):
        found = record["classification"]
        old, keyword = _previous_row(record, previous, taken)
        taken = taken | {normalize_text(keyword)}  # one previous row goes to one record only
        rows.append({
            "keyword": keyword, "input_type": record["input_type"],
            "search_volume": _text(record["search_volume"]),
            "keyword_difficulty": _text(record["keyword_difficulty"]),
            "intent": found["intent"], "content_type": found["content_type"],
            "content_format": _text(found["content_format"]), "content_angle": _text(found["content_angle"]),
            "confidence": _text(found["confidence"]), "status": found["status"],
            "group": record["group"], "shared_urls_with_head": _text(record["shared_urls_with_head"]),
            "flags": LIST_SEPARATOR.join(record["flags"]),
            "needs_review": review["needs_review"], "review_reason": review["review_reason"],
            "suggested_decision": record["suggested_decision"],
            **_carried(old, record["suggested_decision"], review["needs_review"] == validate_review.YES),
            **_extra_cells(record, old, target),
        })
    return rows


# ---- decisions/suggestions.csv
def ideas_path(niche: Niche) -> Path:
    """The keyword ideas bought from DataForSEO Labs (`validate ideas`), kept apart from the run state."""
    return niche.paths.runs / IDEAS_FOLDER / IDEAS_FILE


def stored_ideas(niche: Niche) -> dict[str, list[dict]]:
    """seed -> its ideas ({keyword, search_volume, source}) from the last `validate ideas` runs."""
    stored = read_json(ideas_path(niche))
    seeds = stored.get("seeds") if isinstance(stored, dict) else None
    return seeds if isinstance(seeds, dict) else {}


def _mentions(records: list[dict], ideas: dict[str, list[dict]]) -> Iterator[tuple[str, str, str, int | None]]:
    for record in records:
        for source in ("paa", "related"):
            for phrase in record.get(source) or []:
                yield " ".join(str(phrase).split()), source, record["keyword"], None
    for seed, rows in ideas.items():
        for row in rows:
            yield " ".join(str(row.get("keyword", "")).split()), row.get("source", ""), seed, row.get("search_volume")


def _volume(entry: dict) -> int:
    return entry["volume"] if isinstance(entry["volume"], int) else -1


def suggestion_rows(records: list[dict], known: set[str], previous_rows: list[dict],
                    ideas: dict[str, list[dict]] | None = None) -> list[dict]:
    """PAA questions, related searches and Labs ideas that are not keywords yet: most repeated first,
    then highest volume."""
    found: dict[str, dict] = {}
    for phrase, source, keyword, volume in _mentions(records, ideas or {}):
        key = normalize_text(phrase)
        if not key or key in known:
            continue
        entry = found.setdefault(key, {"keyword": phrase, "sources": [], "origins": [], "volume": None})
        if source not in entry["sources"]:
            entry["sources"].append(source)
        if keyword not in entry["origins"]:
            entry["origins"].append(keyword)
        entry["volume"] = volume if volume is not None and volume > _volume(entry) else entry["volume"]
    answered = {normalize_text(row.get("keyword", "")): (row.get("decision") or "").strip() for row in previous_rows}
    ordered = sorted(found.items(), key=lambda pair: (-len(pair[1]["origins"]), -_volume(pair[1])))
    return [{"keyword": entry["keyword"], "source": "+".join(entry["sources"]),
             "search_volume": "" if entry["volume"] is None else entry["volume"], "seen_in": len(entry["origins"]),
             "from_keywords": LIST_SEPARATOR.join(entry["origins"][:MAX_SOURCES_LISTED]),
             "decision": answered.get(key, "")} for key, entry in ordered]


def refresh_suggestions(niche: Niche, records: list[dict]) -> list[dict]:
    """Rewrites decisions/suggestions.csv from a run's records and the stored Labs ideas, keeping the
    person's answers."""
    known = {normalize_text(record["keyword"]) for record in records}
    known |= {normalize_text(row.get("keyword", "")) for row in read_csv(niche.paths.keywords_input)}
    path = niche.paths.decisions / SUGGESTIONS_FILE
    rows = suggestion_rows(records, known, read_csv(path), stored_ideas(niche))
    write_csv(path, rows, SUGGESTION_COLUMNS)
    return rows


def _write_suggestions(niche: Niche, records: list[dict]) -> int:
    return len(refresh_suggestions(niche, records))


# ---- reports/<gate>.md
def _header(niche: Niche, state: dict, target: Target) -> list[str]:
    estimate = state.get("estimate") or {}
    limits = niche.thresholds
    return [
        f"# {target.title} — {niche.name}",
        "",
        f"- تاريخ التشغيل: {state['generated_at'][:10]}",
        f"- السوق: location_code={state['location_code']} · language_code={state['language_code']} · "
        f"device={state['device']}",
        f"- عدد الكلمات: {len(state['records'])}",
        f"- طلبات DataForSEO الجديدة في آخر تشغيل: {estimate.get('requests', 0)} "
        f"(تقدير ${estimate.get('usd', 0):.2f}) — المصروف الفعلي في `spend.jsonl`",
        f"- الحدود المستخدمة: أقل حجم بحث {limits.min_search_volume} · حد التجميع {limits.min_shared_urls} "
        f"لينكات مشتركة · النوع الغالب ≥ {round(limits.type_dominance_share * 100)}% من الوزن",
        *[f"- {note}" for note in state.get("notes") or []],
        "",
    ]


def _family(suggestion: str) -> str:
    if not suggestion:
        return "(بدون اقتراح: السيرب مش متاح)"
    return "merge → <page>" if suggestion.startswith("merge") else suggestion


def _summary(records: list[dict]) -> list[str]:
    counts = Counter(_family(record["suggested_decision"]) for record in records)
    rows = [[f"`{name}`" if name[0] != "(" else name, total] for name, total in counts.most_common()]
    return ["## ملخص القرارات المقترحة", "", *_table(["القرار المقترح", "عدد الكلمات"], rows), ""]


def _attention(records: list[dict], target: Target) -> list[str]:
    rows = []
    for record in records:
        found = record["classification"]
        action = ACTIONS.get(found["status"], "").format(
            top3=found.get("top3_type") or EMPTY, command=target.command, run_action=target.run_action)
        if not action and "format_split" in record["flags"]:
            action = f"الفورمات مقسوم ({_shares(found['format_shares'])}): راجِع `content_format`"
        if action:
            rows.append([record["keyword"], f"`{found['status']}`", _shares(found["type_shares"]), action])
    if not rows:
        return []
    return ["## محتاج قرارك ✋", "",
            *_table(["الكلمة", "الحالة", "توزيع الأنواع في التوب 10", "المطلوب"], rows), ""]


def _keywords(records: list[dict], extra_columns: tuple[str, ...] = ()) -> list[str]:
    rows = []
    for record in records:
        found = record["classification"]
        extra = record.get("extra") or {}
        rows.append([
            record["keyword"], record["input_type"], record["search_volume"], record["keyword_difficulty"],
            found["content_type"], found["content_format"], found["content_angle"], found["confidence"],
            found["status"], f"`{record['suggested_decision']}`" if record["suggested_decision"] else EMPTY,
            LIST_SEPARATOR.join(record["flags"]), *(extra.get(column) for column in extra_columns),
        ])
    headers = ["الكلمة", "المدخل", "حجم البحث", "الصعوبة", "النوع", "الفورمات", "الزاوية", "الثقة", "الحالة",
               "القرار المقترح", "ملاحظات", *extra_columns]
    return ["## كل الكلمات", "", *_table(headers, rows), "", f"معاني الملاحظات: {FLAG_LEGEND}", ""]


def _groups(records: list[dict], existing_pages: set[str]) -> list[str]:
    members: dict[str, list[dict]] = {}
    for record in records:
        if record["group"] != record["keyword"]:
            members.setdefault(record["group"], []).append(record)
    if not members:
        return []
    lines = ["## المجموعات (كل مجموعة = صفحة واحدة)", ""]
    for head, joined in members.items():
        listed = "، ".join(f"{m['keyword']} ({m['shared_urls_with_head']} لينكات مشتركة)" for m in joined)
        label = f"**{head}**" + (EXISTING_PAGE_LABEL if head in existing_pages else "")
        lines.append(f"- {label} ← {listed}")
    return [*lines, ""]


ACCEPT_CANDIDATE_NOTE = ("للصفوف اللي سببها `main_keyword_changed`: لو موافق على الكلمة المقترحة اكتبها في خانة "
                         "`keyword` بدل كلمة الشيت (غير كده سيب كلمة الشيت زي ما هي).")


def _exceptions(records: list[dict], pages: dict[str, dict] | None) -> list[str]:
    """First section of an imported run's report: only the pages where the SERP disagrees with the sheet."""
    if pages is None:
        return []
    rows = validate_review.exceptions(records, validate_review.review_cells(records, pages))
    if not rows:
        return [EXCEPTIONS_TITLE, "", NO_EXCEPTIONS, ""]
    table = [EXCEPTIONS_TITLE, "", *_table(["الكلمة", "page_ref", "الأسباب", "الاقتراح"], rows), ""]
    if any(decisions.REVIEW_KEYWORD_CHANGED in str(row[2]) for row in rows):
        return [*table, ACCEPT_CANDIDATE_NOTE, ""]
    return table


def _problems(state: dict) -> list[str]:
    lines = [f"- `{keyword}`: {message}" for keyword, message in (state.get("errors") or {}).items()]
    lines += [f"- {warning}" for warning in state.get("warnings") or []]
    return ["## مشاكل في السحب", "", *lines, ""] if lines else []


def _next_steps(target: Target, suggestions: int) -> list[str]:
    steps = [
        f"افتح `decisions/{target.gate}.csv` وراجِع عمود `decision` لكل كلمة: متعبّي باقتراح السكريبت، "
        "والكلمات المختلطة فاضية ومستنية قرارك.",
        "لو مش موافق على النوع أو الفورمات، اكتب اختيارك في `final_type` / `final_format` / `final_angle` "
        "واكتب السبب في `reviewer_notes`.",
        *target.review_steps,
        f"القيم المسموحة في `decision`: {ALLOWED_DECISIONS}",
        f"لما تخلص، اكتب بنفسك في Claude Code: `! content-agent approve {target.gate} --by \"اسمك\"`",
        *target.after_approval,
    ]
    if suggestions:
        steps.append(
            f"فيه {suggestions} اقتراح كلمات جديدة (PAA / related) في `decisions/{SUGGESTIONS_FILE}`: اكتب `new` "
            "قدام اللي عايزه، وبعدها `content-agent validate promote-suggestions` وأعد التشغيل."
        )
    numbered = [f"{number}. {step}" for number, step in enumerate(steps, start=1)]
    return ["## الخطوة الجاية ✋ (موافقة بشرية)", "", *numbered, ""]


def render_report(niche: Niche, state: dict, target: Target, suggestions: int = 0) -> str:
    records = state["records"]
    existing_pages = {anchor["keyword"] for anchor in state.get("anchors") or []}
    pages = validate_review.import_pages(niche) if target.gate == "validation" else None
    parts = [
        *_header(niche, state, target), *_exceptions(records, pages), *_summary(records),
        *_attention(records, target), *_groups(records, existing_pages),
        *_keywords(records, target.extra_columns), *_problems(state), *_next_steps(target, suggestions),
    ]
    return "\n".join(parts)


# ---- reports/classification.md
def _keyword_section(record: dict) -> list[str]:
    found = record["classification"]
    kind = found["content_type"] + (f" / {found['content_format']}" if found["content_format"] else "")
    lines = [
        f"## {record['keyword']}",
        "",
        f"- الحكم: `{kind}` · الثقة {found['confidence']} · الحالة `{found['status']}` · المصدر `{found['source']}` · "
        f"تاريخ السيرب {found['classified_at']}",
        f"- النية: {found['intent'] or EMPTY} · الزاوية: {found['content_angle'] or EMPTY}",
        f"- توزيع الأنواع: {_shares(found['type_shares'])}",
        f"- توزيع الفورمات: {_shares(found['format_shares'])}",
        f"- SERP features: {', '.join(found['serp_features']) or EMPTY}",
        "- الأسباب:",
        *[f"  - {reason}" for reason in found["reasons"]],
    ]
    near = record.get("nearest")
    if near:
        lines.append(f"- أقرب كلمة في السيرب: {near['keyword']} ({near['shared_urls']} لينكات مشتركة)")
    rows = [[r["position"], r["domain"], r["title"], r["content_type"], r["content_format"], r["evidence"],
             LIST_SEPARATOR.join(r["signals"])] for r in record["results"]]
    headers = ["#", "الدومين", "العنوان", "النوع", "الفورمات", "قوة الدليل", "الإشارات"]
    return [*lines, "", *(_table(headers, rows) if rows else []), ""]


def render_classification(niche: Niche, state: dict) -> str:
    """Why every result and every keyword got its label, so a person can check the script."""
    parts = [
        f"# أسباب التصنيف (Classification) — {niche.name}",
        "",
        "لكل كلمة: الحكم، أسبابه، وتصنيف كل نتيجة في التوب 10 مع الإشارات اللي اتبنى عليها "
        "(الوزن: المراكز 1-3 ثم 4-6 ثم 7-10).",
        "",
    ]
    for record in state["records"]:
        parts.extend(_keyword_section(record))
    return "\n".join(parts)


def write_outputs(niche: Niche, state: dict, target: Target) -> None:
    """Refresh the decision file, the suggestions and both reports from a run's state."""
    records = state["records"]
    path = gates.gate_file(niche.paths, target.gate)
    columns = [*decisions.VALIDATION_COLUMNS, *target.extra_columns]
    pages = validate_review.import_pages(niche) if target.gate == "validation" else None
    write_csv(path, decision_rows(records, read_csv(path), target, pages), columns)
    suggestions = _write_suggestions(niche, records) if target.suggestions else 0
    write_text(niche.paths.reports / target.report, render_report(niche, state, target, suggestions))
    write_text(niche.paths.reports / target.classification_report, render_classification(niche, state))
