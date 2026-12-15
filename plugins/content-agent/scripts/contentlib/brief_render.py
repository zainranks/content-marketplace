"""`briefs/<id>.md`: the Arabic document a person reads before approving a brief (plan §7).

The layout is `templates/brief.md`; this module fills its `{{placeholders}}` from the brief json
(and the SERP evidence in data.json). Same input, same bytes. The first line of the file carries
the sha256 of the brief json it was made from, so a stale file is detected.
"""
from __future__ import annotations

import re
from pathlib import Path

from contentlib import brief_plan
from contentlib import writing_standards as ws
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.store import content_digest

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "templates" / "brief.md"
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")
DIGEST_LINE = re.compile(r"^<!-- brief-sha256: ([0-9a-f]{64}) -->")
EMPTY = "—"
EVIDENCE_HEADINGS_LIMIT = 15
EVIDENCE_TERMS_LIMIT = 20


def digest_of(path: Path) -> str:
    return content_digest(path)


def is_current(niche: Niche, page_id: str) -> bool:
    """True when briefs/<id>.md exists and was rendered from the brief json as it is now."""
    md, source = niche.paths.brief_md(page_id), niche.paths.brief_json(page_id)
    if not md.exists() or not source.exists():
        return False
    found = DIGEST_LINE.match(md.read_text(encoding="utf-8").split("\n", 1)[0])
    return bool(found) and found.group(1) == digest_of(source)


def _one_line(value: object) -> str:
    text = " ".join(str(value).split()) if value not in (None, "") else ""
    return text or EMPTY


def _bullets(lines: list[str]) -> str:
    return "\n".join(f"- {line}" for line in lines) if lines else EMPTY


def _outline(brief: dict) -> str:
    lines = []
    for item in brief.get("outline") or []:
        indent = "  " * (int(item.get("level", 2)) - 2)
        section = f" `[{item['section']}]`" if item.get("section") else ""
        notes = f" — {_one_line(item['notes'])}" if item.get("notes") else ""
        action = f" **[{item['action']}]**" if item.get("action") else ""
        lines.append(f"{indent}- {'#' * int(item.get('level', 2))} {_one_line(item.get('text'))}{section}"
                     f"{action}{notes}")
        if item.get("answers"):
            lines.append(f"{indent}  - This section answers: {_one_line(item['answers'])}")
    return "\n".join(lines) or EMPTY


def _cover(items: list[dict], with_terms: bool) -> str:
    lines = []
    for item in items:
        label = item.get("label") or item.get("text")
        terms = f" (`{'`, `'.join(item['terms'])}`)" if with_terms and item.get("terms") else ""
        lines.append(f"`{item['id']}` {_one_line(label)}{terms}")
    return _bullets(lines)


def _fanout(items: list[dict]) -> str:
    lines = []
    for item in items:
        skipped = f" — skipped: {_one_line(item['skipped'])}" if item.get("skipped") else ""
        lines.append(f"`{item['id']}` [{item.get('type')}] {_one_line(item.get('query'))}{skipped}")
    return _bullets(lines)


def _links(brief: dict, enabled: bool = True) -> str:
    if not enabled:
        return "Internal links: off (this niche has internal_links: false). لا لينكات داخلية في المقال."
    return _bullets([f"`{i['target']}` — {_one_line(i.get('anchor_hint'))}" for i in brief.get("internal_links") or []])


def _serp_rows(rows: list[dict]) -> str:
    lines = []
    for row in rows:
        kind = "/".join(part for part in (row.get("content_type"), row.get("content_format")) if part)
        title = _one_line(row.get("title"))
        lines.append(f"{row.get('position', '?')}. {title} — {kind or EMPTY} — {row.get('url', '')}")
    return "\n".join(lines) or EMPTY


def _snippet_line(data: dict) -> str:
    snippet = (data.get("serp") or {}).get("snippet") or {}
    parts = []
    owner, shape = snippet.get("owner"), snippet.get("shape")
    if owner or shape:
        by = f" عند {owner}" if owner else ""
        parts.append(f"الـ Featured Snippet{by} ({shape or EMPTY})")
    if snippet.get("ai_overview"):
        parts.append("يظهر AI Overview في النتائج")
    return " · ".join(parts)


def _current_page_lines(current: dict | None) -> list[str]:
    """The live page being rewritten: where it stands against the competitors."""
    if not current:
        return []
    gap = current.get("median_gap")
    size = f"{current['words']} كلمة" + (f" (الفرق عن median المنافسين: {gap:+d})" if gap is not None else "")
    first = "الفقرة الأولى تجاوب مباشرة" if current.get("answer_first") else "الفقرة الأولى لا تجاوب مباشرة"
    return [f"الصفحة الحالية (تحديث على نفس الرابط) {current['url']}: {size} · {first} · "
            f"نصها في `{current['text_path']}`"]


def _evidence(data: dict | None) -> str:
    if not data:
        return "لا توجد بيانات سيرب (شغّل `content-agent brief data` أولًا)."
    length = data.get("length") or {}
    lines = []
    if length.get("pages"):
        lines.append(f"الطول عند المنافسين ({length['pages']} صفحات): median {length['median']} · "
                     f"min {length['min']} · max {length['max']}")
    if snippet_line := _snippet_line(data):
        lines.append(snippet_line)
    lines += _current_page_lines(data.get("current_page"))
    shared = [f"{h['text']} ({h['pages']})" for h in (data.get("common_headings") or [])[:EVIDENCE_HEADINGS_LIMIT]]
    if shared:
        lines.append("عناوين مشتركة: " + " · ".join(shared))
    terms = [t["term"] for t in (data.get("terms") or [])[:EVIDENCE_TERMS_LIMIT]]
    if terms:
        lines.append("مصطلحات متكررة: " + " · ".join(terms))
    return _bullets(lines)


def _answers(brief: dict) -> str:
    return _bullets([f"**{_one_line(a.get('question'))}** {_one_line(a.get('answer'))}"
                     for a in brief.get("answers") or []])


def _length(brief: dict) -> str:
    size = brief.get("target_length") or {}
    return f"{size.get('min_words')} – {size.get('max_words')} كلمة"


def _cta(brief: dict, context: dict) -> str:
    """Under SEO Acuity the draft's button comes from conversion.cta_button; `cta` stays the reader's goal."""
    goal = _one_line(brief.get("cta"))
    if not context.get("seo_acuity"):
        return goal
    return f"{goal} (هدف القارئ فقط؛ الزرار اللي يتحط في الدرافت هو «زر الـ CTA» في الخطة تحت)"


def _values(brief: dict, data: dict | None, context: dict, digest: str) -> dict[str, str]:
    cls, cover = brief.get("classification") or {}, brief.get("must_cover") or {}
    spec = context.get("format_path") or f"formats/{brief.get('format_id')}.md"
    rows = brief.get("serp_references") or (data or {}).get("serp_references") or []
    return {
        "digest": digest, "title": _one_line(brief.get("title")),
        "page_line": f"{brief['page_id']} / {_one_line(context.get('pillar'))} / {_one_line(context.get('cluster'))}",
        "main_keyword": _one_line(brief.get("main_keyword")),
        "secondary_keywords": _one_line("، ".join(brief.get("secondary_keywords") or [])),
        "intent": _one_line(cls.get("intent")), "content_type": _one_line(cls.get("content_type")),
        "content_format": _one_line(cls.get("content_format")), "angle": _one_line(cls.get("content_angle")),
        "confidence": _one_line(cls.get("confidence")), "format_line": spec,
        "snippet": _one_line(brief.get("featured_snippet_target")), "length": _length(brief),
        "meta_title": _one_line(brief.get("meta_title")), "meta_description": _one_line(brief.get("meta_description")),
        "audience": _one_line(brief.get("audience")), "information_gain": _one_line(brief.get("information_gain")),
        "cta": _cta(brief, context), "outline": _outline(brief),
        "subtopics": _cover(cover.get("subtopics") or [], True), "entities": _cover(cover.get("entities") or [], True),
        "questions": _cover(cover.get("questions") or [], False), "fanout": _fanout(cover.get("fanout") or []),
        "internal_links": _links(brief, context.get("internal_links", True)),
        "sources": _bullets([_one_line(s) for s in brief.get("sources") or []]),
        "forbidden": _bullets([_one_line(s) for s in brief.get("forbidden") or []]),
        "serp_references": _serp_rows(rows), "evidence": _evidence(data), "answers": _answers(brief),
        "rules_line": f"plugin: {context.get('rules_file') or ws.RULES_FILES[ws.DEFAULT]}",
        "plan_section": brief_plan.render(brief) if context.get("seo_acuity") else "",
    }


def research_text(brief: dict, data: dict) -> str:
    """What the rendered brief shows from the research and the brief's JSON does not hold: the pages that
    rank (when the brief leaves `serp_references` out) and the evidence (length, snippet, shared headings,
    frequent terms). The packs carry it instead of the whole rendered brief."""
    parts = []
    if not brief.get("serp_references"):
        parts.append("Pages that rank (serp_references):\n" + _serp_rows(data.get("serp_references") or []))
    parts.append("Evidence:\n" + _evidence(data))
    return "\n\n".join(parts)


def render_text(brief: dict, data: dict | None, context: dict, digest: str) -> str:
    """The brief document. `context` holds the page's `pillar` and `cluster` titles."""
    values = _values(brief, data, context, digest)
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    unknown = sorted({name for name in PLACEHOLDER.findall(template) if name not in values})
    if unknown:
        raise UserFixableError(f"{TEMPLATE_PATH.name} uses unknown placeholder(s): {', '.join(unknown)}")
    return PLACEHOLDER.sub(lambda match: values[match.group(1)], template)
