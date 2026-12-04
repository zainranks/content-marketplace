"""Blind quality check, step one: pack agent drafts and the team's human-written articles into
anonymous, shuffled items that a person rates without knowing who wrote them.

The sealed key (`runs/evals/key.json`) says which item is which; `evals_score` opens it afterwards.
"""
from __future__ import annotations

import hashlib
import random
import re
from pathlib import Path

from contentlib import draftfmt, mapio, priority
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.store import read_csv, read_json, read_text, today_iso, write_csv, write_json, write_text

DEFAULT_COUNT = 10
DEFAULT_SEED = 20261204
PACKABLE_STATUSES = ("written", "published")
AGENT, HUMAN = "agent", "human"
RATING_COLUMNS = ["accuracy_1_5", "usefulness_1_5", "natural_language_1_5", "would_publish"]
SHEET_COLUMNS = ["item", *RATING_COLUMNS, "notes"]
ITEM_PREFIX = "item-"
_FRONT_MATTER = re.compile(r"\A(?:﻿)?---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", re.S)
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_BLANK_RUN = re.compile(r"\n{3,}")


def sheet_path(niche: Niche) -> Path:
    return niche.paths.decisions / "blind-eval.csv"


def key_path(niche: Niche) -> Path:
    return niche.paths.runs / "evals" / "key.json"


def blind_dir(niche: Niche) -> Path:
    return niche.paths.evals / "blind"


def reference_dir(niche: Niche) -> Path:
    return niche.paths.evals / "reference"


def strip_origin(text: str) -> str:
    """The article alone: no front matter, no comments or section markers, `page:` links as plain text."""
    body = _COMMENT.sub("", _FRONT_MATTER.sub("", text, count=1))
    plain, _ = draftfmt.resolve_page_links(body, {})
    return _BLANK_RUN.sub("\n\n", plain).strip() + "\n"


def _entry(source: str, ref: str, text: str) -> dict:
    article = strip_origin(text)
    if not article.strip():
        raise UserFixableError(f"{ref} has no text after its front matter was removed; fill it or delete it.")
    return {"source": source, "ref": ref, "text": article, "sha256": hashlib.sha256(article.encode()).hexdigest()}


def _agent_entries(niche: Niche, count: int) -> tuple[list[dict], list[str]]:
    """Up to `count` drafts of written/published pages (best priority first) and the pages lacking a draft."""
    if not niche.paths.topical_map.exists():
        return [], []
    data = mapio.load_map(niche.paths.topical_map)
    entries: list[dict] = []
    skipped: list[str] = []
    for page in priority.ordered_pages(data):
        if page["status"] not in PACKABLE_STATUSES or len(entries) >= max(count, 0):
            continue
        text = read_text(niche.paths.draft(page["id"]))
        if text is None:
            skipped.append(page["id"])
        else:
            entries.append(_entry(AGENT, page["id"], text))
    return entries, skipped


def _human_entries(niche: Niche) -> list[dict]:
    folder = reference_dir(niche)
    return [_entry(HUMAN, path.name, path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.md"))]


def _previous(niche: Niche) -> tuple[dict[str, str], dict[str, dict]]:
    key = read_json(key_path(niche), default={}) or {}
    shas = {item: info.get("sha256", "") for item, info in (key.get("items") or {}).items()}
    return shas, {row.get("item", ""): row for row in read_csv(sheet_path(niche))}


def _sheet_rows(niche: Niche, items: dict[str, dict]) -> list[dict]:
    shas, rows = _previous(niche)
    sheet = []
    for item, entry in items.items():
        kept = rows.get(item, {}) if shas.get(item) == entry["sha256"] else {}
        sheet.append({column: (kept.get(column) or "").strip() for column in SHEET_COLUMNS} | {"item": item})
    return sheet


def _write_items(niche: Niche, items: dict[str, dict]) -> None:
    folder = blind_dir(niche)
    for stale in folder.glob(f"{ITEM_PREFIX}*.md") if folder.exists() else ():
        if stale.stem not in items:
            stale.unlink()
    for item, entry in items.items():
        write_text(folder / f"{item}.md", entry["text"])


def blind_pack(niche: Niche, count: int = DEFAULT_COUNT, seed: int = DEFAULT_SEED) -> dict:
    """Write evals/blind/item-NN.md, the rating sheet and the sealed key; returns a short summary."""
    agent, skipped = _agent_entries(niche, count)
    entries = sorted([*agent, *_human_entries(niche)], key=lambda e: (e["source"], e["ref"]))
    if not entries:
        raise UserFixableError(
            "Nothing to pack: no drafts of written or published pages, and no human-written articles in "
            f"{reference_dir(niche).relative_to(niche.root)}/*.md. Add reference articles (and get drafts to "
            "`written`) first.")
    random.Random(seed).shuffle(entries)
    items = {f"{ITEM_PREFIX}{number:02d}": entry for number, entry in enumerate(entries, start=1)}
    sheet = _sheet_rows(niche, items)
    _write_items(niche, items)
    write_csv(sheet_path(niche), sheet, SHEET_COLUMNS)
    write_json(key_path(niche), {"generated_at": today_iso(), "seed": seed, "items": {
        item: {"source": e["source"], "ref": e["ref"], "sha256": e["sha256"]} for item, e in items.items()}})
    return {"items": len(items), "agent": len(agent), "human": len(entries) - len(agent), "skipped": skipped,
            "files": {"items": "evals/blind/", "sheet": "decisions/blind-eval.csv"}}
