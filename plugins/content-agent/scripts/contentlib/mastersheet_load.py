"""Getting the cells of a keyword mastersheet: a local .xlsx or .csv, or a Google Sheet shared by link.

Everything comes back as plain text per tab (rows keep their sheet position, blanks included), so the
parser never needs to know where the data came from. A cell's text is what the sheet shows; a hyperlink
on the cell is kept apart (same position) so the parser decides per column whether the link matters.
"""
from __future__ import annotations

import csv
import http.client
import io
import re
import urllib.error
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from contentlib import inventory, safefetch
from contentlib.errors import UserFixableError

Grid = list[list[str]]
Fetch = Callable[[str], bytes]

XLSX_MAGIC = b"PK"
XLSX_SUFFIXES = (".xlsx", ".xlsm")
SHEET_URL = re.compile(r"https?://docs\.google\.com/spreadsheets/d/([\w-]+)")
SHEET_EXPORT = "https://docs.google.com/spreadsheets/d/{id}/export?format=xlsx"
NOT_SHARED = (
    "الـ Google Sheet مش متشارك بالرابط، فمش ممكن نقراه. الحل: شاركه بـ \"Anyone with the link can view\" "
    "وجرّب تاني، أو نزّله .xlsx (File → Download) وادّي مسار الملف."
)
NOT_SHARED_CODES = (401, 403)  # what Google answers for a sheet that is not shared by link


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


@dataclass(frozen=True)
class SheetTab:
    """One tab: `cells` is the text each cell shows, `links` the cell's hyperlink target ('' when none)."""
    cells: Grid
    links: Grid


def _cell_link(cell: object) -> str:
    """The web address a cell links to ('' for none or for a non-web link such as mailto:)."""
    target = _text(getattr(getattr(cell, "hyperlink", None), "target", None))
    return target if target.startswith("http") else ""


def _tab_from_sheet(sheet: object) -> SheetTab:
    rows = list(sheet.iter_rows())
    return SheetTab([[_text(c.value) for c in row] for row in rows], [[_cell_link(c) for c in row] for row in rows])


def _grids_from_xlsx(body: bytes, label: str) -> dict[str, SheetTab]:
    try:
        workbook = load_workbook(io.BytesIO(body), data_only=True)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError) as exc:
        raise UserFixableError(f"{label} is not a readable .xlsx workbook ({exc}). Re-export it and try again") from exc
    return {sheet.title: _tab_from_sheet(sheet) for sheet in workbook.worksheets}


def _grid_from_csv(body: bytes) -> SheetTab:
    text = body.decode("utf-8-sig", errors="replace")
    cells = [[_text(cell) for cell in row] for row in csv.reader(io.StringIO(text))]
    return SheetTab(cells, [["" for _ in row] for row in cells])


def _download(url: str, fetch: Fetch | None, is_sheet: bool) -> bytes:
    try:
        return (fetch or inventory.fetch_bytes)(url)
    except urllib.error.HTTPError as exc:
        if is_sheet and exc.code in NOT_SHARED_CODES:
            raise UserFixableError(NOT_SHARED) from exc
        raise UserFixableError(f"مش ممكن ننزّل {url} (HTTP {exc.code}). اتأكد من الرابط، أو نزّل الشيت .xlsx "
                               "وادّي مسار الملف.") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise UserFixableError(f"مش ممكن ننزّل {url} ({exc}). اتأكد من الاتصال، أو نزّل الشيت .xlsx وادّي "
                               "مسار الملف.") from exc


def _from_url(source: str, fetch: Fetch | None) -> dict[str, SheetTab]:
    sheet = SHEET_URL.match(source)
    url = SHEET_EXPORT.format(id=sheet.group(1)) if sheet else source
    body = _download(url, fetch, bool(sheet))
    if body[: len(XLSX_MAGIC)] != XLSX_MAGIC:
        if sheet:
            raise UserFixableError(NOT_SHARED)
        raise UserFixableError(f"{source} is not an .xlsx file. Download the sheet and pass the file path")
    return _grids_from_xlsx(body, source)


def _from_file(source: str) -> dict[str, SheetTab]:
    path = Path(source).expanduser()
    if not path.is_file():
        raise UserFixableError(f"Mastersheet file not found: {source}. Check the path (.xlsx or .csv)")
    body = path.read_bytes()
    if path.suffix.lower() == ".csv":
        return {path.stem: _grid_from_csv(body)}
    if path.suffix.lower() not in XLSX_SUFFIXES:
        raise UserFixableError(f"{source} is not supported. Pass an .xlsx, an .csv or a Google Sheet link")
    return _grids_from_xlsx(body, source)


def load_tabs(source: str, fetch: Fetch | None = None) -> dict[str, SheetTab]:
    """Tab name -> its cells (shown text) and links, for a path, a CSV (one tab named after the file) or a
    sheet link."""
    if safefetch.is_web_url(source):
        return _from_url(source.strip(), fetch)
    return _from_file(source.strip())
