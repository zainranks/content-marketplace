"""Small mastersheet workbooks built at test time (no binary fixtures are committed)."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook

DOMAIN = "example-academy.com"
DOC = "https://docs.google.com/document/d/abc123/edit"


def write_workbook(path: Path, tabs: dict[str, list[list[object]]]) -> str:
    """One sheet per key; each value is a list of rows (None = empty cell). Returns the path as text."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, rows in tabs.items():
        sheet = workbook.create_sheet(name)
        for row in rows:
            sheet.append(row)
    workbook.save(path)
    return str(path)


def xlsx_bytes(tmp_path: Path) -> bytes:
    return Path(write_workbook(tmp_path / "remote.xlsx", {"Courses": [["Topic", "KW"], ["a", "b"]]})).read_bytes()
