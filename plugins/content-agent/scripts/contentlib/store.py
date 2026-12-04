"""Small file helpers: atomic JSON, Excel-friendly CSV, JSON lines, front matter and date maths."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

from contentlib.errors import UserFixableError

_FRONT_MATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)(.*)\Z", re.S)
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")  # what makes Excel / Sheets treat a cell as a formula
FORMULA_GUARD = "'"
GUARDED_STARTS = (*FORMULA_STARTS, FORMULA_GUARD)
_PLAIN_NUMBER = re.compile(r"[+-]?\d+(?:[.,]\d+)?\Z")
UTF8_BOM = b"\xef\xbb\xbf"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today_iso() -> str:
    return date.today().isoformat()


def content_digest(path: Path) -> str:
    """sha256 of a text file's content: the same on every machine, whatever line endings git or an
    editor gave it (CRLF on a Windows checkout) and with or without a BOM."""
    data = path.read_bytes()
    if data.startswith(UTF8_BOM):
        data = data[len(UTF8_BOM):]
    return hashlib.sha256(data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")).hexdigest()


def days_since(iso_value: str, today: str | None = None) -> int:
    """Whole days between an ISO date/datetime and today (date part only)."""
    then = date.fromisoformat(iso_value[:10])
    now = date.fromisoformat((today or today_iso())[:10])
    return (now - then).days


def read_text(path: Path, default: str | None = None) -> str | None:
    return path.read_text(encoding="utf-8") if path.exists() else default


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def read_json(path: Path, default: object = None) -> object:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write_json(path: Path, data: object) -> None:
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _guarded(value: object) -> object:
    """A cell as it is written: text a spreadsheet would run as a formula gets a leading apostrophe.

    Keywords, titles and questions come from search data, so a cell may start with `=`, `+`, `-` or
    `@`; opened in Excel or Sheets that is a formula. Plain numbers are left alone. Text that already
    starts with an apostrophe gets one more, so `_unguarded` gives back exactly what was written.
    """
    if not isinstance(value, str) or not value or _PLAIN_NUMBER.match(value):
        return value
    return FORMULA_GUARD + value if value[0] in FORMULA_STARTS or value[0] == FORMULA_GUARD else value


def _unguarded(value: object) -> object:
    if isinstance(value, str) and value[:1] == FORMULA_GUARD and value[1:2] in GUARDED_STARTS:
        return value[1:]
    return value


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [{name: _unguarded(value) for name, value in row.items()} for row in csv.DictReader(handle)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    """UTF-8 with BOM so Excel shows Arabic correctly when the file is double-clicked."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows({name: _guarded(value) for name, value in row.items()} for row in rows)
    tmp.replace(path)


def append_jsonl(path: Path, entry: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def split_front_matter(text: str, source: str = "file") -> tuple[dict, str]:
    """Split a markdown file into its YAML front matter (as a dict) and its body."""
    match = _FRONT_MATTER.match(text.lstrip("﻿"))
    if not match:
        raise UserFixableError(f"{source} has no YAML front matter (it must start with a '---' block)")
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        raise UserFixableError(f"{source}: front matter is not valid YAML ({exc})") from exc
    if not isinstance(meta, dict):
        raise UserFixableError(f"{source}: front matter must be a mapping of key: value")
    return meta, match.group(2)
