"""`import mastersheet`: turn the agency keyword mastersheet into the niche's pipeline inputs.

Writes keywords-input.csv (one `main` row per page plus its `secondary` rows, each tagged with the
page it came from), imports/mastersheet.json (everything the sheet knows about each page) and
reports/import.md. The same sheet always gives the same files, so a re-import changes nothing: when the
pages are unchanged, imports/mastersheet.json is left as it is (its first import time too), so the
validation approval, which is bound to that file's digest, keeps counting.
"""
from __future__ import annotations

from dataclasses import replace

from contentlib.errors import UserFixableError
from contentlib.mastersheet import SheetRow, read_mastersheet
from contentlib.niche import Niche
from contentlib.store import now_iso, read_csv, read_json, write_csv, write_json, write_text
from contentlib.textutils import normalize_text, url_path

CSV_COLUMNS = ["keyword", "type", "notes", "page_ref"]
MAIN, SECONDARY = "main", "secondary"
EXISTING, PLANNED = "existing", "planned"
REPORT_NAME = "import.md"


def page_ref(row: SheetRow) -> str:
    return f"{row.tab}#{row.row}"


def _path(url: str) -> str:
    return url_path(url).rstrip("/") or "/"


def page_role(row: SheetRow, niche: Niche) -> str | None:
    """money / informational by the longest matching URL prefix, then by the tab, else None (unknown)."""
    path = _path(row.url) if row.url else ""
    matches = [(len(prefix), role) for role, prefixes in niche.page_roles.items() for prefix in prefixes
               if path and (path + "/").startswith(prefix.lower().rstrip("/") + "/")]
    if matches:
        return max(matches)[1]
    tabs = {tab.lower(): role for tab, role in niche.tab_roles.items()}
    return tabs.get(row.tab.lower())


def _url_kind(row: SheetRow) -> str | None:
    if row.marked_existing:
        return EXISTING
    return PLANNED if row.url else None


def _page(row: SheetRow, niche: Niche, secondary_of: list[str]) -> dict:
    """The page as imports/mastersheet.json keeps it. `also_secondary_of` (only when the sheet listed this
    main keyword as another page's secondary) makes validation ask the person about this page."""
    marked = {"also_secondary_of": secondary_of} if secondary_of else {}
    return {
        "page_ref": page_ref(row), "tab": row.tab, "row": row.row, "main_keyword": row.main_keyword,
        "secondary": list(row.secondary), "cluster": row.cluster, "pillar": row.tab,
        "page_role": page_role(row, niche), "url": row.url, "url_kind": _url_kind(row),
        "client_doc": row.client_doc, "references": list(row.references), "notes": dict(row.notes), **marked,
    }


def _main_keywords_first(rows: list[SheetRow]) -> tuple[list[SheetRow], dict[str, list[str]], list[str]]:
    """A keyword that is one page's main keyword and another page's secondary stays only the main keyword of
    its own page: it leaves the other page's secondaries, and its page is marked for the person to review.
    Returns the rows, page_ref -> the page_refs that listed its main keyword, and report lines."""
    owners = {normalize_text(row.main_keyword): page_ref(row) for row in rows}
    secondary_of: dict[str, list[str]] = {}
    notes: list[str] = []
    out: list[SheetRow] = []
    for row in rows:
        ref = page_ref(row)
        moved = [k for k in row.secondary if owners.get(normalize_text(k), ref) != ref]
        for keyword in moved:
            owner = owners[normalize_text(keyword)]
            secondary_of.setdefault(owner, []).append(ref)
            notes.append(f"الكلمة «{keyword}» رئيسية في {owner} وثانوية في {ref}: حُذفت من ثانويات {ref}، "
                         f"وصفحة {owner} ستظهر في استثناءات الفحص لتقرر بنفسك")
        out.append(replace(row, secondary=tuple(k for k in row.secondary if k not in moved)) if moved else row)
    return out, secondary_of, notes


def _csv_rows(rows: list[SheetRow]) -> list[dict]:
    out: list[dict] = []
    for row in rows:
        ref = page_ref(row)
        out.append({"keyword": row.main_keyword, "type": MAIN, "notes": "", "page_ref": ref})
        out.extend({"keyword": kw, "type": SECONDARY, "notes": "", "page_ref": ref} for kw in row.secondary)
    return out


def _refuse_hand_made_rows(niche: Niche) -> None:
    """keywords-input.csv rows without a page_ref were typed by a person; an import would erase them."""
    rows = read_csv(niche.paths.keywords_input)
    if any((r.get("keyword") or "").strip() and not (r.get("page_ref") or "").strip() for r in rows):
        raise UserFixableError(
            f"{niche.paths.keywords_input.name} has rows that were not imported from the mastersheet (no page_ref). "
            "Importing would overwrite them. Run again with --replace to overwrite the hand-made rows, or copy "
            "the file somewhere first."
        )


def _split_skipped(rows: list[SheetRow], niche: Niche) -> tuple[list[SheetRow], list[SheetRow]]:
    skip = {_path(f"https://{niche.domain}{path}") for path in niche.skip_urls}
    kept = [r for r in rows if not (r.url and _path(r.url) in skip)]
    return kept, [r for r in rows if r not in kept]


def _report(per_tab: dict[str, int], notes: list[str], skipped: list[SheetRow], unknown: list[dict]) -> str:
    lines = ["# تقرير استيراد الماستر شيت", "", "## عدد الصفحات لكل تبويب", ""]
    lines += [f"- {tab}: {count}" for tab, count in per_tab.items()] or ["- لا توجد صفحات"]
    lines += ["", "## تم تخطيه ودمجه", ""]
    lines += [f"- {line}" for line in notes] or ["- لا يوجد"]
    lines += [f"- {page_ref(r)}: رابط مستبعد ({r.url})، تم تخطي الصف" for r in skipped]
    lines += ["", "## صفحات بدور غير معروف (money / informational)", ""]
    lines += [f"- {p['page_ref']}: {p['main_keyword']}" for p in unknown] or ["- لا يوجد"]
    return "\n".join(lines) + "\n"


def _write_import(niche: Niche, source: str, pages: list[dict], now: str | None) -> None:
    """Write imports/mastersheet.json unless it already holds exactly these pages."""
    try:
        before = read_json(niche.paths.import_json, default=None)
    except ValueError:
        before = None  # a broken file is replaced
    if isinstance(before, dict) and before.get("pages") == pages:
        return
    write_json(niche.paths.import_json, {"source": source, "imported_at": now or now_iso(), "pages": pages})


def _refuse_empty(source: str, notes: list[str], skipped: list[SheetRow]) -> UserFixableError:
    """No page found: `run` writes nothing, so the previous import stays; say why it most likely happened."""
    details = [*notes, *(f"{page_ref(r)}: skipped URL ({r.url})" for r in skipped)] or ["no filled row was found"]
    return UserFixableError(
        f"{source} gave 0 pages, so nothing was written and the previous import is kept. Likely cause: the "
        "keyword column has a header that is not recognised (use Topic / Page / Main Keyword / "
        "الكلمة المفتاحية الرئيسية) or the wrong tab was read. What the import saw:\n  - "
        + "\n  - ".join(details)
        + "\nFix: rename the main-keyword header in the sheet, or name the right tab with --tabs <tab name>."
    )


def run(niche: Niche, source: str, tabs: tuple[str, ...] = (), *, replace: bool = False,
        now: str | None = None) -> dict:
    """Import the sheet; returns the summary (counts per tab, skipped and unknown-role pages)."""
    if not replace:
        _refuse_hand_made_rows(niche)
    rows, notes = read_mastersheet(source, niche.domain, tabs=tabs, skip_tabs=niche.skip_tabs,
                                   existing_marker=niche.existing_marker)
    kept, skipped = _split_skipped(rows, niche)
    if not kept:
        raise _refuse_empty(source, notes, skipped)
    kept, secondary_of, moved = _main_keywords_first(kept)
    notes = [*notes, *moved]
    pages = [_page(row, niche, secondary_of.get(page_ref(row), [])) for row in kept]
    per_tab: dict[str, int] = {}
    for page in pages:
        per_tab[page["tab"]] = per_tab.get(page["tab"], 0) + 1
    unknown = [p for p in pages if p["page_role"] is None]
    write_csv(niche.paths.keywords_input, _csv_rows(kept), CSV_COLUMNS)
    _write_import(niche, source, pages, now)
    write_text(niche.paths.reports / REPORT_NAME, _report(per_tab, notes, skipped, unknown))
    return {"source": source, "pages": len(pages), "per_tab": per_tab,
            "skipped_urls": [page_ref(r) for r in skipped], "unknown_roles": [p["page_ref"] for p in unknown],
            "notes": notes, "report": f"reports/{REPORT_NAME}"}
