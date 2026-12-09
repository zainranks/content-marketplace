"""The agency keyword mastersheet as rows: one tab per cluster group, a main keyword plus secondaries
per planned (or existing) page. Pure parsing; `import mastersheet` builds the pipeline on top of it.

Tabs differ in header names and sometimes keep a URL under the wrong header, so the URL, the Google
Doc and the existing-page marker are found by what a cell holds, not by its column. Keyword cells are
always read as the text they show: a hyperlink on one is the page or doc it points to, never the keyword.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace

from contentlib import safefetch
from contentlib.config import DEFAULT_EXISTING_MARKER, DEFAULT_SKIP_TABS
from contentlib.errors import UserFixableError
from contentlib.mastersheet_load import SheetTab, load_tabs
from contentlib.textutils import host_of, normalize_text

MAIN_HEADERS = (
    "topic", "page", "main keyword", "main kw", "primary keyword", "focus keyword", "emq",
    "الكلمة المفتاحية", "الكلمة المفتاحية الرئيسية", "الكلمة الرئيسية", "الكلمة المفتاحية الأساسية",
    "الكلمة الأساسية",
)
CLUSTER_HEADERS = ("main", "parent", "main topic")
SECONDARY_HEADERS = (
    "kw", "kws", "keywords", "secondary keywords", "الكلمات المفتاحية", "الكلمات الثانوية",
    "الكلمات المفتاحية الثانوية", "كلمات ثانوية",
)
REFERENCE_PREFIX = "reference"
MIN_HEADER_CELLS = 2
HEADER_NOTE = re.compile(r"\([^)]*\)")  # "Main Keyword (EMQ)" is read as "Main Keyword"
# A host followed by a path, typed without http(s):// ("site.com/courses/", "www.site.com/x").
SCHEMELESS_URL = re.compile(r"^(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?/\S*$", re.IGNORECASE)
DOC_LINK = re.compile(r"https?://docs\.google\.com/document/\S+")
LIST_SPLIT = re.compile(r"[|,،;\n\r]+")
REF_SPLIT = re.compile(r"[\s|,،;]+")


@dataclass(frozen=True)
class SheetRow:
    tab: str
    row: int
    main_keyword: str
    secondary: tuple[str, ...]
    cluster: str
    url: str
    client_doc: str
    references: tuple[str, ...]
    marked_existing: bool
    notes: dict[str, str]


@dataclass(frozen=True)
class _Columns:
    main: int
    cluster: int | None
    secondary: int | None
    reference: int | None
    headers: tuple[str, ...]


def _split(value: str, pattern: re.Pattern, exclude: str = "") -> tuple[str, ...]:
    seen = {normalize_text(exclude)} if exclude else set()
    items: list[str] = []
    for part in pattern.split(value):
        part = part.strip()
        key = normalize_text(part)
        if part and key not in seen:
            seen.add(key)
            items.append(part)
    return tuple(items)


def _merge(first: tuple[str, ...], second: tuple[str, ...]) -> tuple[str, ...]:
    return _split("|".join([*first, *second]), re.compile(r"\|"))


def _header_key(text: str) -> str:
    """A header as compared: no "(...)" note, case, Arabic letter forms and punctuation ignored."""
    return normalize_text(HEADER_NOTE.sub(" ", text))


def _find(headers: list[str], names: tuple[str, ...]) -> int | None:
    wanted = {_header_key(name) for name in names}
    return next((i for i, h in enumerate(headers) if h in wanted), None)


def _columns(grid: list[list[str]]) -> tuple[int, _Columns | None]:
    """Index of the header row (first with >= 2 filled cells) and its column map (None: no keyword column)."""
    for index, row in enumerate(grid):
        if sum(1 for cell in row if cell) < MIN_HEADER_CELLS:
            continue
        headers = [_header_key(cell) for cell in row]
        main = _find(headers, MAIN_HEADERS)
        if main is None:
            return index, None
        reference = next((i for i, h in enumerate(headers) if h.startswith(REFERENCE_PREFIX)), None)
        return index, _Columns(main, _find(headers, CLUSTER_HEADERS), _find(headers, SECONDARY_HEADERS), reference,
                               tuple(row))
    return len(grid), None


def _cell(row: list[str], index: int | None) -> str:
    return row[index] if index is not None and index < len(row) else ""


def web_address(text: str) -> str:
    """The text as an http(s) URL: as written when it has the scheme, with https:// added when it is a host
    followed by a path ("site.com/x/"); "" when it is not a single web address (a bare "site.com" is not)."""
    value = (text or "").strip()
    if not value or any(char.isspace() for char in value):
        return ""
    if safefetch.is_web_url(value):
        return value
    return f"https://{value}" if SCHEMELESS_URL.match(value) else ""


def _own_url(cell: str, domain: str) -> str:
    """The cell as a URL of the site itself (www. and any subdomain count), else ""."""
    url = web_address(cell)
    host, own = host_of(url), host_of(domain)
    return url if url and own and (host == own or host.endswith(f".{own}")) else ""


def _linked(text: str, link: str) -> str:
    """A label cell linked to a web address stands for that address (a URL written out wins)."""
    return link if link and "http" not in text else text


def _cells_to_classify(row: list[str], links: list[str], cols: _Columns) -> list[tuple[int, str]]:
    """(column, value) of every cell that may hold the URL, doc, marker or a note: the cells outside the
    keyword columns (a linked label as its target) and the link on the main keyword cell."""
    keyword_columns = {cols.main, cols.cluster, cols.secondary, cols.reference}
    main_link = _cell(links, cols.main)
    found = [(cols.main, main_link)] if main_link else []
    return found + [(index, _linked(cell, _cell(links, index))) for index, cell in enumerate(row)
                    if cell and index not in keyword_columns]


def _classify(row: list[str], links: list[str], cols: _Columns, domain: str, marker: tuple[str, ...]) -> dict:
    """Url, doc, existing flag and notes: whatever the columns, decided by cell content."""
    found: dict = {"url": "", "doc": "", "existing": False, "notes": {}}
    for index, cell in _cells_to_classify(row, links, cols):
        doc = DOC_LINK.search(cell)
        own_url = _own_url(cell, domain)
        if doc and not found["doc"]:
            found["doc"] = doc.group(0)
        elif own_url and not found["url"]:
            found["url"] = own_url
        elif cell.lower() in marker:
            found["existing"] = True
        else:
            name = cols.headers[index] if index < len(cols.headers) and cols.headers[index] else f"col{index + 1}"
            if name in found["notes"]:
                name = f"{name} (col{index + 1})"
            found["notes"][name] = cell
    return found


def _build(tab: str, number: int, cells: tuple[list[str], list[str]], cols: _Columns, cluster: str, domain: str,
           marker: tuple[str, ...]) -> SheetRow:
    row, links = cells
    main = _cell(row, cols.main)
    found = _classify(row, links, cols, domain, marker)
    references = _linked(_cell(row, cols.reference), _cell(links, cols.reference))
    return SheetRow(
        tab=tab, row=number, main_keyword=main, secondary=_split(_cell(row, cols.secondary), LIST_SPLIT, main),
        cluster=cluster, url=found["url"], client_doc=found["doc"],
        references=_split(references, REF_SPLIT), marked_existing=found["existing"],
        notes=found["notes"],
    )


def _merge_rows(first: SheetRow, later: SheetRow) -> tuple[SheetRow, bool]:
    """First row wins; blanks are filled from the later one. True when the later url differs and went to references."""
    clash = bool(first.url and later.url and first.url != later.url)
    references = _merge(first.references, (later.url,) if clash else ())
    merged = replace(
        first, secondary=_merge(first.secondary, later.secondary),
        references=_merge(references, later.references), url=first.url or later.url,
        client_doc=first.client_doc or later.client_doc,
        marked_existing=first.marked_existing or later.marked_existing)
    return merged, clash


def _has_page_content(row: list[str], links: list[str], cols: _Columns, domain: str,
                      marker: tuple[str, ...]) -> bool:
    """A keyword-less row only matters when it carries page data (not just stray checkboxes or notes)."""
    found = _classify(row, links, cols, domain, marker)
    return bool(_cell(row, cols.secondary) or found["url"] or found["doc"])


def _skip_reason(row: list[str], links: list[str], cols: _Columns, domain: str, marker: tuple[str, ...]) -> str:
    """Why a filled row gives no page; "" when it gives one or is not worth a report line (stray notes)."""
    main = _cell(row, cols.main)
    if web_address(main):
        return f"الكلمة المفتاحية الرئيسية رابط ({main}) وليست كلمة بحث، تم تخطي الصف"
    if not main and _has_page_content(row, links, cols, domain, marker):
        return "صف بلا كلمة مفتاحية رئيسية، تم تخطيه"
    return ""


def _parse_tab(tab: str, sheet: SheetTab, domain: str, marker: tuple[str, ...]) -> tuple[list[SheetRow], list[str]]:
    start, cols = _columns(sheet.cells)
    if cols is None:
        return [], [f"تبويب «{tab}»: لا يوجد عمود للكلمة المفتاحية الرئيسية (Topic / Page)، تم تخطي التبويب"]
    rows: list[SheetRow] = []
    report: list[str] = []
    cluster = ""
    for index in range(start + 1, len(sheet.cells)):
        row, offset = sheet.cells[index], index + 1
        links = sheet.links[index] if index < len(sheet.links) else []
        cluster = _cell(row, cols.cluster) or cluster
        if not any(row):
            continue
        main = _cell(row, cols.main)
        if not main or web_address(main):
            reason = _skip_reason(row, links, cols, domain, marker)
            report += [f"{tab}#{offset}: {reason}"] if reason else []
            continue
        rows.append(_build(tab, offset, (row, links), cols, cluster, domain, marker))
    return rows, report


def _dedupe(rows: list[SheetRow]) -> tuple[list[SheetRow], list[str]]:
    kept: dict[str, SheetRow] = {}
    report: list[str] = []
    for row in rows:
        key = normalize_text(row.main_keyword)
        first = kept.get(key)
        if first is None:
            kept[key] = row
            continue
        kept[key], clash = _merge_rows(first, row)
        line = (f"الكلمة «{first.main_keyword}» مكررة: {first.tab}#{first.row} و{row.tab}#{row.row}؛ "
                f"تم الإبقاء على الأول ودمج الكلمات الثانوية والمراجع")
        if clash:
            line += f"؛ رابطان مختلفان: أُبقي {first.url} ونُقل {row.url} إلى المراجع"
        report.append(line)
    return list(kept.values()), report


def _select(grids: dict[str, SheetTab], tabs: tuple[str, ...], skip: tuple[str, ...]) -> tuple[list[str], list[str]]:
    by_lower = {name.lower(): name for name in grids}
    if tabs:
        missing = [t for t in tabs if t.lower() not in by_lower]
        if missing:
            raise UserFixableError(f"Tab(s) not found: {', '.join(missing)}. Available: {', '.join(grids)}")
        return [by_lower[t.lower()] for t in tabs], []
    skipped = {s.lower() for s in skip}
    names = [n for n in grids if n.lower() not in skipped]
    return names, [f"تبويب «{n}»: تم تخطيه (قائمة التبويبات المستبعدة)" for n in grids if n.lower() in skipped]


def read_mastersheet(
    source: str,
    domain: str,
    *,
    tabs: tuple[str, ...] = (),
    skip_tabs: tuple[str, ...] = DEFAULT_SKIP_TABS,
    existing_marker: tuple[str, ...] = DEFAULT_EXISTING_MARKER,
    fetch: Callable[[str], bytes] | None = None,
) -> tuple[list[SheetRow], list[str]]:
    """Rows of every selected tab (duplicates merged) and Arabic report lines for what was skipped or merged."""
    grids = load_tabs(source, fetch)
    names, report = _select(grids, tabs, skip_tabs)
    marker = tuple(m.strip().lower() for m in existing_marker)
    rows: list[SheetRow] = []
    for name in names:
        tab_rows, tab_report = _parse_tab(name, grids[name], domain, marker)
        rows.extend(tab_rows)
        report.extend(tab_report)
    merged, merge_report = _dedupe(rows)
    return merged, [*report, *merge_report]
