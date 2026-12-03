"""Citations for the fact check: the names table (name -> key), reference parsing and range checks."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from contentlib.errors import UserFixableError
from contentlib.factcheck_corpus import Location
from contentlib.store import read_csv
from contentlib.textutils import normalize_text

NAME_COLUMN = "name"
KEY_COLUMN = "key"
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_DASHES = str.maketrans({"–": "-", "—": "-", "−": "-"})
_REF_PART = re.compile(r"(\d+)\s*-\s*(\d+)|(\d+)")


@dataclass(frozen=True)
class NameTable:
    key_by_name: dict[str, str]  # normalized name -> key
    first_name: dict[str, str]  # key -> first name listed for it, as written in the file


def load_names(path: Path, config_key: str) -> NameTable:
    """The names CSV (header name,key), parsed once per (path, mtime)."""
    try:
        mtime = path.stat().st_mtime_ns
    except OSError as exc:
        raise UserFixableError(
            f"{config_key}: names file {path} cannot be read ({exc.strerror}); create it or fix the path"
        ) from exc
    return _load_cached(str(path), mtime, config_key)


@lru_cache(maxsize=16)
def _load_cached(path_text: str, mtime_ns: int, config_key: str) -> NameTable:  # mtime_ns is only the cache key
    path = Path(path_text)
    rows = read_csv(path)
    if not rows or NAME_COLUMN not in rows[0] or KEY_COLUMN not in rows[0]:
        raise UserFixableError(
            f"{config_key}: {path.name} needs a header row `name,key` and at least one row "
            "(several names may share one key)"
        )
    key_by_name: dict[str, str] = {}
    first_name: dict[str, str] = {}
    for row in rows:
        name, key = (row.get(NAME_COLUMN) or "").strip(), (row.get(KEY_COLUMN) or "").strip()
        if not name or not key:
            continue
        key_by_name.setdefault(normalize_text(name), key)
        first_name.setdefault(key, name)
    return NameTable(key_by_name=key_by_name, first_name=first_name)


def resolve_key(table: NameTable, name: str) -> str | None:
    """Key for a cited name: the full name first, then the name without its first word."""
    words = normalize_text(name).split()
    for candidate in (" ".join(words), " ".join(words[1:])):
        if candidate and candidate in table.key_by_name:
            return table.key_by_name[candidate]
    return None


def parse_ref(ref: str) -> list[tuple[int, int]]:
    """Unit ranges of a reference: `5`, `5-7`, `5–7` or a list `5، 7`; Arabic-Indic digits allowed."""
    text = ref.translate(_DIGITS).translate(_DASHES)
    ranges = []
    for match in _REF_PART.finditer(text):
        low, high = (match.group(1), match.group(2)) if match.group(1) else (match.group(3), match.group(3))
        ranges.append((min(int(low), int(high)), max(int(low), int(high))))
    return ranges


def _merged(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for low, high in sorted(ranges):
        if merged and low <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], high))
        else:
            merged.append((low, high))
    return merged


def is_cited(location: Location, key: str, ranges: list[tuple[int, int]]) -> bool:
    """True when the location lies inside the cited key and the union of the cited unit ranges."""
    if location.key != key:
        return False
    return any(low <= location.first and location.last <= high for low, high in _merged(ranges))


def describe(location: Location, names: NameTable) -> str:
    """`<name>: <first>` or `<name>: <first>-<last>` using the first name listed for the key."""
    name = names.first_name.get(location.key, location.key)
    span = str(location.first) if location.first == location.last else f"{location.first}-{location.last}"
    return f"{name}: {span}"
