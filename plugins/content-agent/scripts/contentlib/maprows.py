"""decisions/map.csv: columns, cell helpers and the checks that stop the `map` gate from being approved."""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from contentlib import taxonomy as tx
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.store import read_csv
from contentlib.textutils import normalize_text

MAP_COLUMNS = [
    "page_id", "main_keyword", "secondary_keywords", "search_volume", "keyword_difficulty", "content_type",
    "content_format", "content_angle", "intent", "confidence", "pillar_id", "pillar_title", "cluster_id",
    "cluster_title", "role", "related_pages", "existing_url", "source", "notes", "decision",
    "page_role", "planned_url", "client_doc", "references",
]
LIST_SEPARATOR = " | "
KEEP, DROP = "keep", "drop"
HUB = "hub"
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_ID_CHARS = 80
MAX_KEYWORD_DIFFICULTY = 100
IMPORT_SOURCE = "import"  # a page of the imported mastersheet; with an existing_url it is a live page
SOURCES = ("input", "paa", "related", "gap", "manual", IMPORT_SOURCE)
PAGE_ROLES = ("money", "informational")


def map_csv_path(niche: Niche):
    return niche.paths.decisions / "map.csv"


def cell(row: dict, name: str) -> str:
    return (row.get(name) or "").strip()


def split_cell(text: str | None) -> list[str]:
    return [part.strip() for part in (text or "").split("|") if part.strip()]


def join_cell(values: list[str]) -> str:
    return LIST_SEPARATOR.join(values)


def decision_of(row: dict) -> str:
    return cell(row, "decision").lower()


def kept_rows(rows: list[dict]) -> list[dict]:
    return [row for row in rows if decision_of(row) == KEEP]


def number_or_none(text: str) -> int | None:
    return int(float(text)) if text else None


def _label(row: dict) -> str:
    return f"'{cell(row, 'page_id') or cell(row, 'main_keyword') or '(no id)'}'"


def is_slug(value: str) -> bool:
    return bool(SLUG.match(value)) and len(value) <= MAX_ID_CHARS


def _number_problems(row: dict) -> list[str]:
    problems = []
    for name, low, high in (("search_volume", 0, None), ("keyword_difficulty", 0, MAX_KEYWORD_DIFFICULTY),
                            ("confidence", 0, 1)):
        text = cell(row, name)
        try:
            value = float(text) if text else None
        except ValueError:
            problems.append(f"{_label(row)}: {name} '{text}' is not a number")
            continue
        if value is not None and (value < low or (high is not None and value > high)):
            problems.append(f"{_label(row)}: {name} {text} is out of range")
    return problems


def _row_problems(row: dict, niche: Niche) -> list[str]:
    label, problems = _label(row), []
    for name in ("page_id", "pillar_id", "cluster_id"):
        if not is_slug(cell(row, name)):
            problems.append(f"{label}: {name} '{cell(row, name)}' must be lowercase letters, digits and hyphens")
    if not cell(row, "main_keyword"):
        problems.append(f"{label}: main_keyword is empty")
    if cell(row, "role") not in tx.PAGE_ROLES:
        problems.append(f"{label}: role '{cell(row, 'role')}' must be one of {', '.join(tx.PAGE_ROLES)}")
    if cell(row, "content_type") not in niche.known_types:
        problems.append(f"{label}: content_type '{cell(row, 'content_type')}' is not a known page type")
    if cell(row, "source") and cell(row, "source") not in SOURCES:
        problems.append(f"{label}: source '{cell(row, 'source')}' must be one of {', '.join(SOURCES)}")
    if cell(row, "page_role") and cell(row, "page_role") not in PAGE_ROLES:
        problems.append(f"{label}: page_role '{cell(row, 'page_role')}' must be one of {', '.join(PAGE_ROLES)}")
    content_format = cell(row, "content_format")
    if content_format and content_format not in tx.CONTENT_FORMATS:
        problems.append(f"{label}: content_format '{content_format}' is not a known format")
    return problems + _number_problems(row)


def _decision_problems(rows: list[dict]) -> list[str]:
    return [
        f"{_label(row)}: decision '{cell(row, 'decision')}' must be keep or drop"
        for row in rows if decision_of(row) not in (KEEP, DROP)
    ]


def _identity_problems(kept: list[dict]) -> list[str]:
    ids = Counter(cell(row, "page_id") for row in kept)
    keywords = Counter(normalize_text(cell(row, "main_keyword")) for row in kept)
    problems = [f"Duplicate page_id '{pid}'" for pid, n in ids.items() if n > 1 and pid]
    problems += [
        f"{_label(row)}: main keyword is listed more than once"
        for row in kept if keywords[normalize_text(cell(row, "main_keyword"))] > 1 and cell(row, "main_keyword")
    ]
    return problems


def _structure_problems(kept: list[dict]) -> list[str]:
    problems, by_pillar = [], defaultdict(list)
    for row in kept:
        by_pillar[cell(row, "pillar_id")].append(row)
    for pillar_id, members in by_pillar.items():
        hubs = [r for r in members if cell(r, "role") == HUB]
        if len(hubs) != 1:
            problems.append(f"Pillar '{pillar_id}' has {len(hubs) or 'no'} hub rows; it needs exactly one (role hub)")
        if not any(cell(r, "pillar_title") for r in members):
            problems.append(f"Pillar '{pillar_id}': pillar_title is empty")
    owners = defaultdict(set)
    for row in kept:
        owners[cell(row, "cluster_id")].add(cell(row, "pillar_id"))
    problems += [
        f"Cluster '{cid}' appears under several pillars ({', '.join(sorted(p))}); a cluster belongs to one pillar"
        for cid, p in owners.items() if len(p) > 1 and cid
    ]
    return problems


def _related_problems(rows: list[dict], kept: list[dict]) -> list[str]:
    kept_ids = {cell(row, "page_id") for row in kept}
    problems = []
    for row in kept:
        for target in split_cell(row.get("related_pages")):
            if target == cell(row, "page_id"):
                problems.append(f"{_label(row)}: related_pages lists the page itself")
            elif target not in kept_ids:
                problems.append(f"{_label(row)}: related page '{target}' is not a kept row of this file")
    return problems


def check_rows(rows: list[dict], niche: Niche) -> list[str]:
    """Every problem that blocks approving map.csv, one line each. A missing format for a page type that
    takes one is not a problem (the default format is used); a format on a type that takes none is ignored."""
    kept = kept_rows(rows)
    problems = _decision_problems(rows)
    if not kept:
        return problems + ["Nothing is kept: at least one row needs decision keep"]
    for row in kept:
        problems += _row_problems(row, niche)
    return problems + _identity_problems(kept) + _structure_problems(kept) + _related_problems(rows, kept)


def precheck(niche: Niche, gate: str) -> None:
    """Refuse the `map` approval while decisions/map.csv is missing or has problems."""
    path = map_csv_path(niche)
    if not path.exists():
        raise UserFixableError(f"{path.name} does not exist yet. Run `content-agent map draft` first.")
    problems = check_rows(read_csv(path), niche)
    if problems:
        raise UserFixableError(f"{gate}: {path.name} is not ready to approve:\n  - " + "\n  - ".join(problems))
