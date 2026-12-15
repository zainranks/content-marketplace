"""`content-agent pack <page> --for <role>`: every input of one agent, in one file it reads in one turn.

An agent that reads its inputs file by file pays one turn per file, and every turn sends the whole
conversation again. A pack holds the same inputs (never the rendered copy of the brief, which repeats
the JSON), so the agent spends one turn on reading. Files the agent writes or edits are never packed:
the Write and Edit tools need them read for real.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from contentlib import brief_render, formats, mapio, packfocus, packparts, review, sheetfacts
from contentlib import writing_standards as ws
from contentlib.brief import page_format
from contentlib.checkresult import FAIL, NEEDS_JUDGMENT
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.packparts import Section, json_text
from contentlib.store import read_json, read_text, split_front_matter

ROLES = ("writer", "brief", "reviewer", "fact-checker")
BRIEF_REFERENCES = (("How to write the brief", "skills/content-brief/references/writing-the-brief.md"),
                    ("Brief JSON reference", "skills/content-brief/references/brief-json.md"))
RESEARCH_DROPPED = ("niche_sections",)  # niche.md, in the same pack, holds them
BYTES_PER_KB = 1024
BIG_SOURCE_KB = 100


def build_pack(niche: Niche, page_id: str, role: str) -> list[Path]:
    """Write `packs/<page>.<role>.md` (in parts when it is long) and return the paths, in reading order."""
    builders: dict[str, Callable[[Niche, str], list[Section]]] = {
        "writer": _writer, "brief": _brief, "reviewer": _reviewer, "fact-checker": _fact_checker,
    }
    if role not in builders:
        raise UserFixableError(f"Unknown pack role '{role}'. Use one of: {', '.join(ROLES)}.")
    sections = builders[role](niche, page_id)
    return packparts.write(niche.paths.packs, page_id, role, packparts.build(role, page_id, sections))


# ------------------------------------------------------------------ pieces

def _label(niche: Niche, path: Path) -> str:
    if path.is_relative_to(niche.root):
        return path.relative_to(niche.root).as_posix()
    if path.is_relative_to(formats.PLUGIN_ROOT):
        return "plugin: " + path.relative_to(formats.PLUGIN_ROOT).as_posix()
    return str(path)


def _file(niche: Niche, title: str, path: Path) -> Section | None:
    text = read_text(path)
    return None if text is None else Section(title, _label(niche, path), text)


def _json_file(niche: Niche, title: str, path: Path) -> Section | None:
    data = read_json(path, default=None)
    return None if data is None else Section(title, _label(niche, path), json_text(data))


def _plugin_file(niche: Niche, title: str, relative: str) -> Section:
    found = _file(niche, title, formats.PLUGIN_ROOT / relative)
    if found is None:
        raise UserFixableError(f"The plugin file {relative} is missing; reinstall the plugin.")
    return found


def _brief_json(niche: Niche, page_id: str) -> dict:
    data = read_json(niche.paths.brief_json(page_id), default=None)
    if not isinstance(data, dict):
        raise UserFixableError(f"No brief for '{page_id}' at {niche.paths.brief_json(page_id)}. "
                               "Write and approve the brief first.")
    return data


def _brief_section(niche: Niche, page_id: str, brief: dict) -> Section:
    return Section("Brief", _label(niche, niche.paths.brief_json(page_id)), json_text(brief))


def _template(niche: Niche, page_id: str, brief: dict) -> Section:
    format_id = brief.get("format_id")
    if not format_id:
        page = mapio.find_page(mapio.load_map(niche.paths.topical_map), page_id) or {}
        format_id, problems = page_format(niche, page)
        if format_id is None:
            raise UserFixableError("\n".join(problems))
    path = formats.template_path(niche, str(format_id))
    return Section("Format template", formats.template_label(niche, str(format_id)), path.read_text(encoding="utf-8"))


def _niche_file(niche: Niche) -> Section:
    return Section("niche.md", "niche.md", niche.paths.niche_file.read_text(encoding="utf-8"))


def _niche_body(niche: Niche) -> Section:
    _, body = split_front_matter(niche.paths.niche_file.read_text(encoding="utf-8"), "niche.md")
    return Section("niche.md (body)", "niche.md", body)


def _rules(niche: Niche) -> Section:
    return _plugin_file(niche, "Writing rules", ws.RULES_FILES[niche.writing_standards])


def _videos(niche: Niche) -> Section | None:
    return _file(niche, "Video library", niche.root / niche.videos) if niche.videos else None


def _live_page(niche: Niche, page_id: str) -> Section | None:
    return _file(niche, "The live page now", niche.paths.brief_current(page_id))


def _research_extras(niche: Niche, page_id: str, brief: dict) -> Section | None:
    """The part of the rendered brief that only the research holds: the pages that rank (whose sites are never
    a source) and the evidence. The rest of the rendered brief repeats the JSON, so it is not packed."""
    path = niche.paths.brief_data(page_id)
    data = read_json(path, default=None)
    if not isinstance(data, dict):
        return None
    return Section("From the research", _label(niche, path), brief_render.research_text(brief, data))


# ------------------------------------------------------------------ writer

def _to_fix(niche: Niche, page_id: str) -> Section | None:
    """The review of the current draft, when it sent the draft back or found scripted failures."""
    markdown = read_text(niche.paths.draft(page_id))
    saved = read_json(niche.paths.review_json(page_id), default=None)
    if markdown is None or not isinstance(saved, dict) or saved.get("draft_sha256") != review.draft_digest(markdown):
        return None
    note = (f"Read drafts/{page_id}.md in the same message as this pack (the Edit tool needs it read), then fix "
            "exactly what follows with Edit; keep everything else as it is.\n\n")
    if saved.get("verdict") == "revise":
        path = niche.paths.review_md(page_id)
        return Section("What to fix", _label(niche, path), note + (read_text(path) or ""))
    failures = saved.get("scripted_failures") or []
    if saved.get("verdict") != "pending" or not failures:
        return None
    lines = [f"- {f.get('id')} ({f.get('label')}): {item}" for f in failures for item in f.get("items") or ["-"]]
    return Section("What to fix", _label(niche, niche.paths.review_json(page_id)),
                   note + "The scripts' checks failed (no reviewer can pass them):\n" + "\n".join(lines))


def _writer(niche: Niche, page_id: str) -> list[Section]:
    brief = _brief_json(niche, page_id)
    found = [_brief_section(niche, page_id, brief), _research_extras(niche, page_id, brief),
             _template(niche, page_id, brief), _niche_file(niche), _rules(niche), _videos(niche),
             _live_page(niche, page_id), _to_fix(niche, page_id)]
    return [section for section in found if section]


# ------------------------------------------------------------------ brief

def _map(niche: Niche) -> dict | None:
    return mapio.load_map(niche.paths.topical_map) if niche.paths.topical_map.exists() else None


def _sheet_row(niche: Niche, page_id: str, data: dict | None) -> Section | None:
    page = mapio.find_page(data, page_id) if data else None
    row = sheetfacts.for_page(niche, page) if page else None
    return Section("Sheet row", "imports/mastersheet.json", json_text(row)) if row else None


def _map_pages(page_id: str, data: dict | None) -> Section | None:
    """The pillar the page belongs to, with its hub and every page of its clusters: the pages a brief may
    link to when the research suggests none."""
    for pillar in (data or {}).get("pillars") or []:
        clusters = pillar.get("clusters") or []
        if not any(page.get("id") == page_id for cluster in clusters for page in cluster.get("pages") or []):
            continue
        rows = [{"cluster": cluster.get("id"), "id": page.get("id"), "main_keyword": page.get("main_keyword"),
                 "status": page.get("status"), "url": page.get("url")}
                for cluster in clusters for page in cluster.get("pages") or [] if page.get("id") != page_id]
        shown = {"pillar": pillar.get("id"), "title": pillar.get("title"), "hub_page": pillar.get("hub_page"),
                 "pages": rows}
        return Section("Map pages", "topical-map.json", json_text(shown))
    return None


def _research(niche: Niche, page_id: str) -> list[Section]:
    path = niche.paths.brief_data(page_id)
    data = read_json(path, default=None)
    if not isinstance(data, dict):
        raise UserFixableError(f"No research for '{page_id}'. Run: content-agent brief data {page_id}")
    shape = data.get("format") if isinstance(data.get("format"), dict) else {}
    body = shape.get("body")
    trimmed = {key: value for key, value in data.items() if key not in RESEARCH_DROPPED}
    if body:
        trimmed["format"] = {**shape, "body": "(in the section Format template body)"}
    found = [Section("Research", _label(niche, path), "niche_sections left out: niche.md above holds them.\n\n"
                     + json_text(trimmed))]
    return found + ([Section("Format template body", _label(niche, path) + " (format.body)", body)] if body else [])


def _brief(niche: Niche, page_id: str) -> list[Section]:
    research = _research(niche, page_id)
    answers = _json_file(niche, "Interview answers", niche.paths.answers(page_id))
    if answers is None:
        raise UserFixableError(f"No interview answers for '{page_id}' (briefs/{page_id}.answers.json). Record the "
                               "person's answers first: the brief takes their words.")
    data = _map(niche)
    found = [*[_plugin_file(niche, title, rel) for title, rel in BRIEF_REFERENCES], _niche_file(niche), *research,
             answers, _json_file(niche, "Fan-out", niche.paths.fanout_json(page_id)),
             _sheet_row(niche, page_id, data), _map_pages(page_id, data), _live_page(niche, page_id)]
    return [section for section in found if section]


# ------------------------------------------------------------------ reviewer and fact-checker

def _pending_review(niche: Niche, page_id: str) -> tuple[dict, str]:
    saved = read_json(niche.paths.review_json(page_id), default=None)
    markdown = read_text(niche.paths.draft(page_id))
    if (not isinstance(saved, dict) or saved.get("verdict") != "pending" or markdown is None
            or saved.get("draft_sha256") != review.draft_digest(markdown)):
        raise UserFixableError(f"No pending review of the current draft of '{page_id}'. "
                               f"Run: content-agent review run {page_id}")
    return saved, markdown


def _round_head(niche: Niche, saved: dict) -> str:
    return (f"page: {saved['page_id']}\nround: {saved['round']} of {niche.thresholds.max_review_rounds}\n"
            f"niche language: {niche.language_code}\n"
            f"draft_sha256: {saved['draft_sha256']} (copy it into the file you write)")


def _check_lines(checks: list[dict]) -> str:
    """Every check as `id: status`; an open one (failed or waiting for you) with what the scripts found."""
    lines = []
    for check in checks:
        lines.append(f"- {check['id']}: {check['status']}")
        if check["status"] in (FAIL, NEEDS_JUDGMENT):
            lines += [f"    {item}" for item in [*(check.get("missing") or []), *(check.get("details") or [])]]
    return "\n".join(lines)


def _draft(niche: Niche, page_id: str, markdown: str) -> Section:
    return Section("Draft", _label(niche, niche.paths.draft(page_id)), markdown)


def _reviewer(niche: Niche, page_id: str) -> list[Section]:
    saved, markdown = _pending_review(niche, page_id)
    brief = _brief_json(niche, page_id)
    head = (_round_head(niche, saved) + "\n\nChecks the scripts ran (do not judge them again):\n"
            + _check_lines(saved["checks"]) + "\n\nneeds_judgment (yours):\n"
            + json_text(saved.get("needs_judgment") or []))
    found = [Section("Review round", _label(niche, niche.paths.review_json(page_id)), head)]
    if any(check["id"] == review.STANDARDS_CHECK for check in saved["checks"]):
        found.append(_rules(niche))
    found += [_niche_body(niche), _brief_section(niche, page_id, brief), _draft(niche, page_id, markdown),
              packfocus.reviewer_focus(niche, page_id, markdown, brief)]
    return [section for section in found if section]


def _sources(niche: Niche) -> Section:
    folder = niche.paths.sources
    files = sorted(path for path in folder.rglob("*") if path.is_file()) if folder.is_dir() else []
    lines = [f"- {_label(niche, path)} ({path.stat().st_size / BYTES_PER_KB:.1f} KB)" for path in files]
    advice = (f"Grep a file above {BIG_SOURCE_KB} KB for the words of a claim; Read a smaller one only when you "
              "need it.\n\n")
    return Section("Source files", "sources/", advice + ("\n".join(lines) or "- none"))


def _fact_checker(niche: Niche, page_id: str) -> list[Section]:
    saved, markdown = _pending_review(niche, page_id)
    brief = _brief_json(niche, page_id)
    fact = next((check for check in saved["checks"] if check["id"] == "fact_check"), {})
    head = _round_head(niche, saved) + "\n\nThe scripts' fact check (do not repeat it):\n" + json_text(fact)
    found = [Section("Review round", _label(niche, niche.paths.review_json(page_id)), head), _niche_file(niche),
             _brief_section(niche, page_id, brief), _research_extras(niche, page_id, brief), _sources(niche),
             _draft(niche, page_id, markdown), packfocus.factcheck_focus(niche, page_id, markdown)]
    return [section for section in found if section]
