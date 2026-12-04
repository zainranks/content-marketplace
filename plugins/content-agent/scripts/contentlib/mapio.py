"""topical-map.json: load, validate, save and move pages between statuses.

The scripts are the only writers of the map. Every save validates against
templates/topical-map.schema.json plus the cross-reference rules below, and every status
change follows taxonomy.STATUS_TRANSITIONS and is recorded in the page's history.
"""
from __future__ import annotations

import copy
import json
from collections import Counter
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

from contentlib import taxonomy as tx
from contentlib.errors import UserFixableError
from contentlib.store import today_iso, write_json

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "templates" / "topical-map.schema.json"
STATUSES_NEEDING_URL = ("published", "needs_rewrite")


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))


def empty_map(niche_name: str) -> dict:
    return {"niche": niche_name, "updated_at": today_iso(), "pillars": []}


def iter_pages(data: dict) -> Iterator[tuple[dict, dict, dict]]:
    """Yield (pillar, cluster, page) for every page, in file order."""
    for pillar in data.get("pillars", []):
        for cluster in pillar.get("clusters", []):
            for page in cluster.get("pages", []):
                yield pillar, cluster, page


def page_ids(data: dict) -> set[str]:
    return {page["id"] for _, _, page in iter_pages(data)}


def find_page(data: dict, page_id: str) -> dict | None:
    return next((page for _, _, page in iter_pages(data) if page["id"] == page_id), None)


def _duplicates(values: list[str], label: str) -> list[str]:
    return [f"Duplicate {label} id: {value}" for value, count in Counter(values).items() if count > 1]


def _reference_problems(data: dict, known_types: set[str] | None) -> list[str]:
    problems = _duplicates([p["id"] for p in data["pillars"]], "pillar")
    problems += _duplicates([c["id"] for p in data["pillars"] for c in p["clusters"]], "cluster")
    all_ids = [page["id"] for _, _, page in iter_pages(data)]
    problems += _duplicates(all_ids, "page")
    known_ids = set(all_ids)
    for pillar in data["pillars"]:
        pillar_pages = {page["id"] for cluster in pillar["clusters"] for page in cluster["pages"]}
        if pillar["hub_page"] not in pillar_pages:
            problems.append(f"Pillar {pillar['id']}: hub_page '{pillar['hub_page']}' is not a page in this pillar")
    for _, _, page in iter_pages(data):
        for target in page["links_to"]:
            if target == page["id"]:
                problems.append(f"Page {page['id']} links to itself")
            elif target not in known_ids:
                problems.append(f"Page {page['id']} links to unknown page '{target}'")
        if page["status"] in STATUSES_NEEDING_URL and not page.get("url"):
            problems.append(f"Page {page['id']} is {page['status']} but has no url")
        content_type = page["classification"]["content_type"]
        if known_types is not None and content_type not in known_types:
            problems.append(f"Page {page['id']} has unknown content_type '{content_type}'")
    return problems


def validate_map(data: dict, known_types: set[str] | None = None) -> list[str]:
    """Every problem found in the map (empty list = valid). Cross-references are only checked
    once the structure itself is valid."""
    schema_problems = [
        f"{'/'.join(str(part) for part in error.absolute_path) or 'map'}: {error.message}"
        for error in sorted(_validator().iter_errors(data), key=lambda e: list(e.absolute_path))
    ]
    return schema_problems or _reference_problems(data, known_types)


def load_map(path: Path) -> dict:
    if not path.exists():
        raise UserFixableError(f"{path.name} does not exist yet. Run the build-topical-map skill first.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UserFixableError(f"{path.name} is not valid JSON ({exc})") from exc
    problems = validate_map(data)
    if problems:
        raise UserFixableError(f"{path.name} is invalid:\n- " + "\n- ".join(problems))
    return data


def save_map(path: Path, data: dict, today: str | None = None, known_types: set[str] | None = None) -> dict:
    """Validate, stamp updated_at and write atomically. Nothing is written when the map is invalid."""
    stamped = {**data, "updated_at": today or today_iso()}
    problems = validate_map(stamped, known_types)
    if problems:
        raise UserFixableError(f"{path.name} would be invalid, nothing was saved:\n- " + "\n- ".join(problems))
    write_json(path, stamped)
    return stamped


def update_page(data: dict, page_id: str, changes: dict) -> dict:
    """A new map in which one page has `changes` applied."""
    updated = copy.deepcopy(data)
    page = find_page(updated, page_id)
    if page is None:
        raise UserFixableError(f"Page '{page_id}' is not in the topical map")
    page.update(copy.deepcopy(changes))
    return updated


def add_note(data: dict, page_id: str, by: str, note: str, today: str | None = None) -> dict:
    """A new map whose page history records a decision that leaves the status where it is."""
    current = find_page(data, page_id)
    if current is None:
        raise UserFixableError(f"Page '{page_id}' is not in the topical map")
    entry = {"at": today or today_iso(), "from": current["status"], "to": current["status"], "by": by, "note": note}
    return update_page(data, page_id, {"history": [*current.get("history", []), entry]})


def set_status(data: dict, page_id: str, new_status: str, by: str, note: str = "",
               url: str | None = None, today: str | None = None) -> dict:
    """A new map with the page moved to `new_status`, following the allowed transitions."""
    current = find_page(data, page_id)
    if current is None:
        raise UserFixableError(f"Page '{page_id}' is not in the topical map")
    allowed = tx.STATUS_TRANSITIONS.get(current["status"], ())
    if new_status not in allowed:
        raise UserFixableError(
            f"Page {page_id} cannot go from {current['status']} to {new_status}. "
            f"Allowed next: {', '.join(allowed) or 'none'}"
        )
    final_url = url or current.get("url")
    if new_status in STATUSES_NEEDING_URL and not final_url:
        raise UserFixableError(f"Page {page_id} needs a url to become {new_status} (pass --url)")
    entry = {"at": today or today_iso(), "from": current["status"], "to": new_status, "by": by, "note": note}
    return update_page(data, page_id, {
        "status": new_status, "url": final_url, "history": [*current.get("history", []), entry],
    })
