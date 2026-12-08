"""Getting the cells of a keyword mastersheet: a local .xlsx or .csv, or a Google Sheet shared by link.

Everything comes back as plain text per tab (rows keep their sheet position, blanks included), so the
parser never needs to know where the data came from.
"""
from __future__ import annotations

import csv
import http.client
import io
import re
import urllib.error
import zipfile
from collections.abc import Callable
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


def _cell_text(cell: object) -> str:
    """The cell's text; when it is a labelled link, the link target (that is what the sheet is used for)."""
    text = _text(cell.value)
    link = getattr(getattr(cell, "hyperlink", None), "target", None)
    return _text(link) if link and "http" not in text and _text(link).startswith("http") else text


def _grids_from_xlsx(body: bytes, label: str) -> dict[str, Grid]:
    try:
        workbook = load_workbook(io.BytesIO(body), data_only=True)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError) as exc:
        raise UserFixableError(f"{label} is not a readable .xlsx workbook ({exc}). Re-export it and try again") from exc
    return {sheet.title: [[_cell_text(c) for c in row] for row in sheet.iter_rows()] for sheet in workbook.worksheets}


def _grid_from_csv(body: bytes) -> Grid:
    text = body.decode("utf-8-sig", errors="replace")
    return [[_text(cell) for cell in row] for row in csv.reader(io.StringIO(text))]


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


def _from_url(source: str, fetch: Fetch | None) -> dict[str, Grid]:
    sheet = SHEET_URL.match(source)
    url = SHEET_EXPORT.format(id=sheet.group(1)) if sheet else source
    body = _download(url, fetch, bool(sheet))
    if body[: len(XLSX_MAGIC)] != XLSX_MAGIC:
        if sheet:
            raise UserFixableError(NOT_SHARED)
        raise UserFixableError(f"{source} is not an .xlsx file. Download the sheet and pass the file path")
    return _grids_from_xlsx(body, source)


def _from_file(source: str) -> dict[str, Grid]:
    path = Path(source).expanduser()
    if not path.is_file():
        raise UserFixableError(f"Mastersheet file not found: {source}. Check the path (.xlsx or .csv)")
    body = path.read_bytes()
    if path.suffix.lower() == ".csv":
        return {path.stem: _grid_from_csv(body)}
    if path.suffix.lower() not in XLSX_SUFFIXES:
        raise UserFixableError(f"{source} is not supported. Pass an .xlsx, an .csv or a Google Sheet link")
    return _grids_from_xlsx(body, source)


def load_tabs(source: str, fetch: Fetch | None = None) -> dict[str, Grid]:
    """Tab name -> rows of text for a path, a CSV (one tab named after the file) or a sheet link."""
    if safefetch.is_web_url(source):
        return _from_url(source.strip(), fetch)
    return _from_file(source.strip())
