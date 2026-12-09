"""`map from-import`: the topical map built straight from an imported mastersheet whose validation a person
approved (spec §6.2). The sheet is the person's plan, so there is no separate map approval: the script
writes decisions/map.csv and records an automatic `map` approval tied to that file's hash.

Pillar = sheet tab, cluster = sheet cluster. Pages decided drop / not a fit are left out; a page merged
into another disappears, its URL goes to the survivor's references (and to a redirect suggestion when it
was live). The survivor is the page whose own URL ranks best in the shared SERP, else the merge target.

A secondary keyword stays on its sheet page unless a person decided otherwise on its row: `separate page`
or `different page type` makes it a page of its own (same tab and cluster), `merge → X` puts it on page X
only, and drop / not a fit leaves it out. A keyword is never targeted by two pages.

Page ids are stable across re-imports: a page keeps the id the niche already gives it (same main keyword,
else same URL, in map.csv or topical-map.json), so its status, history, brief and draft stay with it. A new
page never takes an id another page already has; a clash gets a numeric suffix (-2, -3).
"""
from __future__ import annotations

from dataclasses import dataclass

from contentlib import applied, decisions, gates, mapbuild, mapdraft, mapio
from contentlib.errors import UserFixableError
from contentlib.mapdraft import unique_id
from contentlib.maprows import HUB, IMPORT_SOURCE, MAP_COLUMNS, join_cell, map_csv_path
from contentlib.niche import Niche
from contentlib.store import read_csv, read_json, write_csv
from contentlib.textutils import normalize_text, normalize_url, slugify_ascii

MAP_URL_FIELDS = ("url", "existing_url", "planned_url")  # where a known page keeps its address

SUPPORTING = "supporting"
DEFAULT_CLUSTER = "main"
PILLAR_FALLBACK, CLUSTER_FALLBACK = "pillar", "cluster"
NOT_RANKED = float("inf")
MAX_MERGE_DEPTH = 50
SHOWN_PAGES = 10  # differing pages named in a refusal
OWN_PAGE_KINDS = (decisions.SEPARATE, decisions.DIFFERENT_TYPE)  # a secondary row decided as a page of its own


@dataclass(frozen=True)
class _Page:
    """One imported page with the decision a person made for its main keyword."""
    sheet: dict
    keyword: str  # the approved main keyword (the SERP's candidate when the person kept that one)
    decision: decisions.Decision
    results: tuple[dict, ...]

    @property
    def live(self) -> bool:
        return bool(self.sheet.get("url_kind") == "existing" and self.sheet.get("url"))


Verdicts = dict[str, decisions.Decision]  # normalized keyword -> the decision a person approved on its row


def _load(niche: Niche) -> tuple[list[dict], list[dict], dict[str, dict]]:
    stored = read_json(niche.paths.import_json)
    if not isinstance(stored, dict) or not stored.get("pages"):
        raise UserFixableError("No imported mastersheet: run `content-agent import mastersheet <file>` first.")
    state = read_json(niche.paths.runs / "validation" / "records.json", default={}) or {}
    rows = read_csv(gates.gate_file(niche.paths, "validation"))
    return stored["pages"], state.get("records") or [], {normalize_text(r.get("keyword", "")): r for r in rows}


def _resolve(page: dict, records: list[dict], rows: dict[str, dict]) -> _Page:
    """The decision row of a page: under its sheet keyword, or under the SERP candidate the person kept."""
    record = next((r for r in records if r.get("page_ref") == page["page_ref"] and r.get("input_type") == "main"), {})
    candidate = ((record.get("main_keyword_candidate") or {}).get("candidate") or "").strip()
    for keyword in (page["main_keyword"], candidate):
        row = rows.get(normalize_text(keyword)) if keyword else None
        if row is not None:
            return _Page(page, row["keyword"].strip(), decisions.parse_decision(row.get("decision")),
                         tuple(record.get("results") or ()))
    suggested = f" or the SERP's suggested main keyword '{candidate}'" if candidate else ""
    raise UserFixableError(
        f"{page['page_ref']}: no row in validation.csv has the keyword cell '{page['main_keyword']}'{suggested}. "
        "The keyword cell of an imported page must be its sheet keyword or the suggested main keyword "
        "(write the suggestion there to accept it); any other text is not recognised. "
        "Fix: put one of those back in the keyword cell, then have a person approve validation again."
    )


def _verdicts(rows: dict[str, dict]) -> Verdicts:
    found = {key: decisions.parse_decision(row.get("decision")) for key, row in rows.items()}
    return {key: decision for key, decision in found.items() if decision is not None}


def _secondary_page(parent: dict, keyword: str, records: list[dict], row: dict) -> _Page:
    """A sheet secondary a person made a page of its own: it lives in its sheet page's tab and cluster."""
    key = normalize_text(keyword)
    sheet = {**parent, "page_ref": f"{parent['page_ref']}/{keyword}", "main_keyword": keyword, "secondary": [],
             "url": "", "url_kind": None, "client_doc": "", "references": [], "notes": {}}
    record = next((r for r in records if normalize_text(r.get("keyword", "")) == key), {})
    return _Page(sheet, row["keyword"].strip(), decisions.parse_decision(row.get("decision")),
                 tuple(record.get("results") or ()))


def _pages(sheet_pages: list[dict], records: list[dict], rows: dict[str, dict]) -> list[_Page]:
    """Every imported page in sheet order, each followed by its secondaries decided as pages of their own."""
    verdicts = _verdicts(rows)
    taken = {normalize_text(p["main_keyword"]) for p in sheet_pages}
    pages: list[_Page] = []
    for sheet in sheet_pages:
        pages.append(_resolve(sheet, records, rows))
        for keyword in sheet["secondary"]:
            key = normalize_text(keyword)
            decision = verdicts.get(key)
            if decision is not None and decision.kind in OWN_PAGE_KINDS and key not in taken:
                taken.add(key)
                pages.append(_secondary_page(sheet, keyword, records, rows[key]))
    return pages


def _leaving(page: _Page, verdicts: Verdicts) -> set[str]:
    """Sheet secondaries of a page that a person sent elsewhere: to a page of their own or merged into another."""
    own = {normalize_text(page.keyword), normalize_text(page.sheet["main_keyword"])}
    leaving = set()
    for keyword in page.sheet["secondary"]:
        key = normalize_text(keyword)
        decision = verdicts.get(key)
        if decision is None:
            continue
        if decision.kind in OWN_PAGE_KINDS or (decision.kind == decisions.MERGE
                                               and normalize_text(decision.target) not in own):
            leaving.add(key)
    return leaving


def _unresolved(page: _Page, current: _Page, why: str) -> UserFixableError:
    return UserFixableError(
        f"'{page.keyword}' ({page.sheet['page_ref']}) is merged into '{current.decision.target}', {why}. "
        "Fix: point the merge at an imported page that is kept, then have a person approve validation again."
    )


def _head(page: _Page, pages: list[_Page]) -> _Page:
    """The page this one finally merges into (itself when it is kept). Raises when the chain ends nowhere."""
    owners = {normalize_text(p.keyword): p for p in pages} | {normalize_text(p.sheet["main_keyword"]): p
                                                              for p in pages}
    current, previous, seen = page, page, {page.sheet["page_ref"]}
    while current.decision.kind not in decisions.PAGE_KINDS:
        if current.decision.kind != decisions.MERGE:
            decided = decisions.format_decision(current.decision)
            raise _unresolved(page, previous, f"which was then decided '{decided}'")
        target = owners.get(normalize_text(current.decision.target))
        if target is None:
            raise _unresolved(page, current, "which is not the main keyword of an imported page")
        if target.sheet["page_ref"] in seen:
            raise _unresolved(page, current, "and the merges lead back to the page itself (a cycle)")
        seen.add(target.sheet["page_ref"])
        previous, current = current, target
    return current


def _rank(page: _Page, group: list[_Page]) -> float:
    url = normalize_url(page.sheet.get("url") or "")
    positions = [r["position"] for member in group for r in member.results
                 if url and normalize_url(r.get("url") or "") == url]
    return min(positions, default=NOT_RANKED)


def _survivor(group: list[_Page]) -> _Page:
    """Best own-URL rank wins; the first of the group (the merge target) when no URL ranks."""
    return min(group, key=lambda page: (_rank(page, group), group.index(page)))


def _groups(pages: list[_Page]) -> list[list[_Page]]:
    """Kept pages with the pages merged into them: [head, *losers], in sheet order of the heads."""
    heads: dict[str, list[_Page]] = {}
    for page in (p for p in pages if p.decision.kind in (*decisions.PAGE_KINDS, decisions.MERGE)):
        head = _head(page, pages)
        members = heads.setdefault(head.sheet["page_ref"], [head])
        if page is not head:
            members.append(page)
    return list(heads.values())


def _unique(values: list[str], exclude: str) -> list[str]:
    seen, out = {normalize_text(exclude)}, []
    for value in values:
        if value.strip() and normalize_text(value) not in seen:
            seen.add(normalize_text(value))
            out.append(value.strip())
    return out


def _secondaries(survivor: _Page, group: list[_Page], plans: dict[str, dict], verdicts: Verdicts,
                 excluded: set[str]) -> list[str]:
    """What was merged into any page of the group, the merged-away pages themselves and the sheet secondaries
    no person sent elsewhere; `excluded` (dropped keywords, the main keywords of the map's pages) left out."""
    found: list[str] = []
    for member in [survivor, *(p for p in group if p is not survivor)]:
        plan = plans.get(normalize_text(member.keyword)) or {}
        leaving = _leaving(member, verdicts)
        found += [] if member is survivor else [member.keyword]
        found += [*plan.get("secondary_keywords", []),
                  *(k for k in member.sheet["secondary"] if normalize_text(k) not in leaving)]
    return _unique([k for k in found if normalize_text(k) not in excluded], survivor.keyword)


def _references(survivor: _Page, group: list[_Page]) -> list[str]:
    found = list(survivor.sheet["references"])
    for loser in (p for p in group if p is not survivor):
        found += [loser.sheet.get("url") or "", *loser.sheet["references"]]
    own = normalize_url(survivor.sheet.get("url") or "")
    return [ref for ref in _unique(found, "") if normalize_url(ref) != own]


def _redirects(survivor: _Page, group: list[_Page]) -> list[dict]:
    target = survivor.sheet.get("url") or ""
    return [{"from": p.sheet["url"], "to": target} for p in group
            if p is not survivor and p.live and target]


def _layout(survivors: list[_Page]) -> dict[str, tuple[str, str, str, str]]:
    """page_ref -> (pillar_id, pillar_title, cluster_id, cluster_title): readable unique slugs per tab and cluster."""
    pillars: dict[str, str] = {}
    clusters: dict[tuple[str, str], str] = {}
    used_pillars: set[str] = set()
    used_clusters: set[str] = set()
    layout = {}
    for page in survivors:
        tab, cluster = page.sheet["pillar"], page.sheet["cluster"] or DEFAULT_CLUSTER
        if tab not in pillars:
            pillars[tab] = unique_id(slugify_ascii(tab) or PILLAR_FALLBACK, used_pillars)
        if (tab, cluster) not in clusters:
            clusters[(tab, cluster)] = unique_id(slugify_ascii(cluster) or CLUSTER_FALLBACK, used_clusters)
        layout[page.sheet["page_ref"]] = (pillars[tab], tab, clusters[(tab, cluster)], cluster)
    return layout


def _hubs(rows: list[dict]) -> set[str]:
    """page_id of each pillar's hub: its highest-volume page, the first in the sheet on a tie."""
    best: dict[str, dict] = {}
    for row in rows:
        volume = float(row["search_volume"] or -1)
        if row["pillar_id"] not in best or volume > float(best[row["pillar_id"]]["search_volume"] or -1):
            best[row["pillar_id"]] = row
    return {row["page_id"] for row in best.values()}


def _row(survivor: _Page, group: list[_Page], plan: dict, page_id: str, secondaries: list[str]) -> dict:
    sheet = survivor.sheet
    url = sheet.get("url") or ""
    row = mapdraft._plan_row({**plan, "secondary_keywords": secondaries}, page_id, url if survivor.live else "")
    return {**{column: "" for column in MAP_COLUMNS}, **row, "source": IMPORT_SOURCE, "role": SUPPORTING,
            "page_role": sheet.get("page_role") or "", "client_doc": sheet.get("client_doc") or "",
            "planned_url": "" if survivor.live else url, "references": join_cell(_references(survivor, group))}


def _plan_of(survivor: _Page, group: list[_Page], plans: dict[str, dict]) -> dict:
    """The approved plan of the survivor; a merged-away page that survives takes the target's page type."""
    own = plans.get(normalize_text(survivor.keyword))
    if own is not None:
        return own
    head = plans[normalize_text(group[0].keyword)]
    return {**head, "main_keyword": survivor.keyword, "secondary_keywords": []}


def _build(niche: Niche) -> tuple[list[dict], list[dict]]:
    plan = decisions.approved_plan(niche)
    sheet_pages, records, rows = _load(niche)
    pages = _pages(sheet_pages, records, rows)
    plans = {normalize_text(p["main_keyword"]): p for p in plan.pages}
    dismissed = {normalize_text(k) for k in plan.dismissed}
    verdicts = _verdicts(rows)
    groups = [(_survivor(g), g) for g in _groups(pages)]
    layout = _layout([s for s, _ in groups])
    page_ids = _page_ids([s for s, _ in groups], _known_ids(niche))
    excluded = dismissed | {normalize_text(s.keyword) for s, _ in groups}  # a page's main is nobody's secondary
    out, redirects = [], []
    for (survivor, group), page_id in zip(groups, page_ids, strict=True):
        row = _row(survivor, group, _plan_of(survivor, group, plans), page_id,
                   _secondaries(survivor, group, plans, verdicts, excluded))
        pillar_id, pillar_title, cluster_id, cluster_title = layout[survivor.sheet["page_ref"]]
        out.append({**row, "pillar_id": pillar_id, "pillar_title": pillar_title, "cluster_id": cluster_id,
                    "cluster_title": cluster_title})
        redirects += _redirects(survivor, group)
    hubs = _hubs(out)
    return [{**r, "role": HUB if r["page_id"] in hubs else SUPPORTING} for r in out], redirects


@dataclass(frozen=True)
class _KnownIds:
    """The page ids the niche already uses, by normalized main keyword and by normalized URL."""
    by_keyword: dict[str, str]
    by_url: dict[str, str]

    @property
    def all(self) -> set[str]:
        return {*self.by_keyword.values(), *self.by_url.values()}


def _known_ids(niche: Niche) -> _KnownIds:
    """Ids of topical-map.json and decisions/map.csv (map.csv wins: it is the newer plan)."""
    entries = []
    if niche.paths.topical_map.exists():
        entries += [page for _, _, page in mapio.iter_pages(mapio.load_map(niche.paths.topical_map))]
    entries += [{**row, "id": row.get("page_id")} for row in read_csv(map_csv_path(niche))]
    by_keyword: dict[str, str] = {}
    by_url: dict[str, str] = {}
    for entry in (e for e in entries if e.get("id")):
        by_keyword[normalize_text(entry.get("main_keyword") or "")] = entry["id"]
        by_url |= {normalize_url(entry[f]): entry["id"] for f in MAP_URL_FIELDS if entry.get(f)}
    return _KnownIds(by_keyword, by_url)


def _match_keyword(page: _Page, known: _KnownIds) -> str | None:
    keys = (normalize_text(page.keyword), normalize_text(page.sheet["main_keyword"]))
    return next((known.by_keyword[key] for key in keys if key in known.by_keyword), None)


def _match_url(page: _Page, known: _KnownIds) -> str | None:
    url = page.sheet.get("url") or ""
    return known.by_url.get(normalize_url(url)) if url else None


def _page_ids(survivors: list[_Page], known: _KnownIds) -> list[str]:
    """One id per surviving page: the id it already has (keyword match first, then URL), else a fresh slug
    that no known page uses."""
    claimed: dict[int, str] = {}
    for match in (_match_keyword, _match_url):
        for index, page in enumerate(survivors):
            found = match(page, known) if index not in claimed else None
            if found and found not in claimed.values():
                claimed[index] = found
    used = {*known.all, *claimed.values()}
    ids = []
    for index, page in enumerate(survivors):
        base = page.sheet["main_keyword"] if page.live else page.keyword
        ids.append(claimed.get(index) or unique_id(slugify_ascii(base) or mapdraft.FALLBACK_SLUG, used))
    return ids


def rows_from_import(niche: Niche) -> list[dict]:
    """The map.csv rows for the approved import (pillar = tab, cluster = sheet cluster)."""
    return _build(niche)[0]


def _cells(rows: list[dict]) -> dict[str, dict[str, str]]:
    """page_id -> the row as map.csv holds it (every cell as text)."""
    return {str(row.get("page_id") or ""): {col: "" if row.get(col) is None else str(row.get(col))
                                            for col in MAP_COLUMNS} for row in rows}


def _differing_pages(niche: Niche, rows: list[dict]) -> list[str]:
    """The page ids whose row in the current map.csv differs from `rows` (added, removed or changed)."""
    before, after = _cells(read_csv(map_csv_path(niche))), _cells(rows)
    return sorted(page for page in {*before, *after} if before.get(page) != after.get(page))


def _protect_person_map(niche: Niche, rows: list[dict], replace: bool) -> bool:
    """False when map.csv already holds exactly `rows` under a person's approval (keep it as it is). Refuses
    when map.csv differs from `rows` and is not the file an automatic approval covers: a person edited or
    approved it, and only `--replace` (the person's choice) overwrites it."""
    if not map_csv_path(niche).exists():
        return True
    current = gates.approval(niche.paths, "map")
    differing = _differing_pages(niche, rows)
    if not differing:
        return current is None or bool(current.get("auto"))
    if replace or (current is not None and current.get("auto")):
        return True
    shown = ", ".join(differing[:SHOWN_PAGES]) + (" ..." if len(differing) > SHOWN_PAGES else "")
    raise UserFixableError(
        f"decisions/{map_csv_path(niche).name} فيه تعديلات أو موافقة من شخص، و from-import كان هيكتب فوقها. "
        f"الصفحات المختلفة: {shown}. الحل: سيب الملف زي ما هو وكمّل بـ `content-agent map build`، أو الشخص "
        "بنفسه يشغّل `content-agent map from-import --replace` عشان يستبدله بالشيت المعتمد."
    )


def run(niche: Niche, replace: bool = False) -> dict:
    """Write decisions/map.csv from the approved import, record the automatic map approval, build and save
    topical-map.json. Returns the summary, including redirect suggestions for merged live pages.
    A map.csv a person edited or approved is never overwritten without `replace`, and a person's approval of
    the same rows is kept, never replaced by an automatic one."""
    approval = gates.approval(niche.paths, "validation")
    if approval is None:
        gates.require(niche.paths, "validation")
    _load(niche)  # an import is needed before anything else is compared
    changed = gates.inputs_changed(niche.paths, "validation")
    if changed:
        raise UserFixableError(
            f"{', '.join(changed)} changed after validation was approved. "
            "Fix: run `content-agent validate run`, then have a person approve validation again."
        )
    rows, redirects = _build(niche)
    problems = mapbuild.check_rows(rows, niche)
    if problems:
        raise UserFixableError(
            f"map: {map_csv_path(niche).name} is not ready to approve:\n  - " + "\n  - ".join(problems))
    if _protect_person_map(niche, rows, replace):
        write_csv(map_csv_path(niche), rows, MAP_COLUMNS)
        gates.record_auto(niche.paths, "map", f"auto (validation approved by {approval['by']})")
    data = mapbuild.build_map(niche)
    mapio.save_map(niche.paths.topical_map, data, known_types=niche.known_types)
    applied.record(niche, "map_build")
    return {"pages": len(rows), "pillars": len(data["pillars"]),
            "rewrites": sum(1 for r in rows if r["existing_url"]), "redirects": redirects,
            "map_csv": map_csv_path(niche).name}
