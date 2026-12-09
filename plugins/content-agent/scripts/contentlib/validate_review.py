"""Which validation rows of an imported mastersheet a person must decide (spec §6.2).

Rows without a reason keep their suggestion as the decision, so `approve validation` is one look at a
short exceptions table. Without `imports/mastersheet.json` none of this applies.
"""
from __future__ import annotations

from contentlib.decisions import REVIEW_SEPARATOR, review_reasons
from contentlib.niche import Niche
from contentlib.store import read_json
from contentlib.textutils import normalize_text

PAGE_REVIEW = "page_needs_review"
YES, NO = "yes", "no"


def import_pages(niche: Niche) -> dict[str, dict] | None:
    """page_ref -> the mastersheet page, or None when the niche was not imported."""
    stored = read_json(niche.paths.import_json)
    if not isinstance(stored, dict):
        return None
    return {page["page_ref"]: page for page in stored.get("pages") or [] if page.get("page_ref")}


def _is_main(record: dict, pages: dict[str, dict]) -> bool:
    return record["input_type"] == "main" and record.get("page_ref") in pages


def _shared_with(record: dict, records: list[dict], pages: dict[str, dict]) -> list[str]:
    return [f"{other['keyword']} ({other['page_ref']})" for other in records
            if _is_main(other, pages) and other["group"] == record["group"]
            and other["page_ref"] != record["page_ref"]]


def _listed_as_secondary(pages: dict[str, dict]) -> dict[str, list[str]]:
    """normalized keyword -> the page_refs whose sheet row lists it as a secondary."""
    listed: dict[str, list[str]] = {}
    for ref, page in pages.items():
        for keyword in page.get("secondary") or []:
            listed.setdefault(normalize_text(keyword), []).append(ref)
    return listed


def _secondary_of(record: dict, pages: dict[str, dict], listed: dict[str, list[str]]) -> list[str]:
    """The other pages whose sheet row lists this page's main keyword as a secondary: marked at import
    (`also_secondary_of`), or still in their `secondary` list (an import made before that mark existed)."""
    own = record["page_ref"]
    others = [ref for ref in listed.get(normalize_text(record["keyword"]), []) if ref != own]
    return list(dict.fromkeys([*(pages[own].get("also_secondary_of") or []), *others]))


def _row(record: dict, records: list[dict], pages: dict[str, dict], listed: dict[str, list[str]]) -> dict:
    main = _is_main(record, pages)
    return {"input_type": record["input_type"], "intent": record["classification"].get("intent"),
            "status": record["classification"].get("status"),
            "suggested_decision": record["suggested_decision"],
            "main_keyword_candidate": record.get("main_keyword_candidate"),
            "shared_with": _shared_with(record, records, pages) if main else [],
            "secondary_of": _secondary_of(record, pages, listed) if main else []}


def review_cells(records: list[dict], pages: dict[str, dict] | None) -> list[dict]:
    """One {needs_review, review_reason, reasons} per record; blank cells when there is no import."""
    if pages is None:
        return [{"needs_review": "", "review_reason": "", "reasons": []} for _ in records]
    listed = _listed_as_secondary(pages)
    reasons = [review_reasons(_row(r, records, pages, listed), pages.get(r.get("page_ref"))) for r in records]
    by_page = {r["page_ref"]: (r["keyword"], found) for r, found in zip(records, reasons, strict=True)
               if _is_main(r, pages) and found}
    cells = []
    for record, found in zip(records, reasons, strict=True):
        head = by_page.get(record.get("page_ref"))
        if not found and head and record["input_type"] != "main":
            found = [f"{PAGE_REVIEW}:{head[0]}"]
        cells.append({"needs_review": YES if found else NO, "review_reason": REVIEW_SEPARATOR.join(found),
                      "reasons": found})
    return cells


def exceptions(records: list[dict], cells: list[dict]) -> list[list[object]]:
    """Rows of the report's exceptions table: keyword, page_ref, reasons, suggestion (main rows only)."""
    return [[record["keyword"], record.get("page_ref"), cell["review_reason"],
             record["suggested_decision"]]
            for record, cell in zip(records, cells, strict=True)
            if cell["reasons"] and record["input_type"] == "main"]
