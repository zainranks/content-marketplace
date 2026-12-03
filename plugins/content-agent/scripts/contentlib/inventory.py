"""The site's existing pages, so a planned page can update what is already live instead of
duplicating it. Sources: the sitemap (fetch) or a crawler / WordPress export (CSV)."""
from __future__ import annotations

import csv
import urllib.request
import zlib
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

from contentlib import mapio
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.store import read_csv, write_csv
from contentlib.textutils import host_of, registered_domain, similarity

INVENTORY_COLUMNS = ["url", "slug", "title", "lastmod"]
INVENTORY_MATCH_MIN = 0.6
MAX_SITEMAPS = 20
MAX_URLS = 5000
MAX_BYTES = 5 * 1024 * 1024
FETCH_TIMEOUT_SECONDS = 20
USER_AGENT = "content-agent/1.0"
WEB_SCHEMES = ("http", "https")
GZIP_MAGIC = b"\x1f\x8b"
_FORBIDDEN_MARKERS = (b"<!doctype", b"<!entity")
_URL_HEADERS = ("url", "address")
_TITLE_HEADERS = ("title", "title 1")
_LASTMOD_HEADERS = ("lastmod", "last modified", "last-modified")


def _check_web_url(url: str) -> None:
    parts = urlsplit(url.strip())
    if parts.scheme not in WEB_SCHEMES or not parts.netloc:
        raise UserFixableError(f"'{url}' is not a usable address: only http and https URLs are allowed")


def _open(request: urllib.request.Request, timeout: int):
    """An opener that only speaks http/https, so a redirect cannot lead to ftp or file URLs."""
    opener = urllib.request.OpenerDirector()
    for handler in (urllib.request.HTTPHandler(), urllib.request.HTTPSHandler(),
                    urllib.request.HTTPRedirectHandler(), urllib.request.HTTPDefaultErrorHandler(),
                    urllib.request.HTTPErrorProcessor()):
        opener.add_handler(handler)
    return opener.open(request, timeout=timeout)


def default_fetch(url: str) -> bytes:
    """Download one document (http/https only, timeout, size cap)."""
    _check_web_url(url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with _open(request, FETCH_TIMEOUT_SECONDS) as response:
            body = response.read(MAX_BYTES + 1)
    except OSError as exc:
        raise UserFixableError(f"Could not download {url} ({exc}). Check it or use `inventory import`") from exc
    if len(body) > MAX_BYTES:
        raise UserFixableError(f"{url} is larger than {MAX_BYTES // (1024 * 1024)} MB; import a CSV export instead")
    return body


def _plain_xml(url: str, body: bytes) -> bytes:
    if body[:2] == GZIP_MAGIC:
        unpacker = zlib.decompressobj(wbits=zlib.MAX_WBITS | 16)
        try:
            body = unpacker.decompress(body, MAX_BYTES + 1)
        except zlib.error as exc:
            raise UserFixableError(f"{url} is not a valid gzip file ({exc})") from exc
        if len(body) > MAX_BYTES:
            raise UserFixableError(f"{url} is larger than {MAX_BYTES // (1024 * 1024)} MB once unpacked")
    lowered = body.lower()
    if any(marker in lowered for marker in _FORBIDDEN_MARKERS):
        raise UserFixableError(f"{url} contains a DOCTYPE/ENTITY declaration and was refused (unsafe XML)")
    return body


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children_text(node: ElementTree.Element, name: str) -> str:
    for child in node:
        if _local(child.tag) == name:
            return (child.text or "").strip()
    return ""


def _parse(url: str, body: bytes) -> ElementTree.Element:
    try:
        return ElementTree.fromstring(_plain_xml(url, body))  # noqa: S314 - DOCTYPE/ENTITY refused above
    except ElementTree.ParseError as exc:
        raise UserFixableError(f"{url} is not valid XML ({exc})") from exc


def slug_of(url: str) -> str:
    """Last path segment of a URL, percent-decoded."""
    segments = [s for s in urlsplit(url).path.split("/") if s]
    return unquote(segments[-1]) if segments else ""


def _row(url: str, lastmod: str = "", title: str = "") -> dict:
    return {"url": url, "slug": slug_of(url), "title": title, "lastmod": lastmod}


def fetch_sitemap(url: str, fetch=default_fetch) -> list[dict]:
    """Rows {url, slug, title, lastmod} from a sitemap or a sitemap index (same site only)."""
    _check_web_url(url)
    site = registered_domain(host_of(url))
    queue, rows, seen, followed = [url], [], set(), 0
    while queue and len(rows) < MAX_URLS:
        current = queue.pop(0)
        root = _parse(current, fetch(current))
        kind = _local(root.tag)
        if kind not in ("urlset", "sitemapindex"):
            raise UserFixableError(f"{current} is not a sitemap (expected <urlset> or <sitemapindex>)")
        for entry in root:
            loc = _children_text(entry, "loc")
            if kind == "urlset" and loc and loc not in seen and urlsplit(loc).scheme in WEB_SCHEMES:
                seen.add(loc)
                rows.append(_row(loc, _children_text(entry, "lastmod")))
            elif kind == "sitemapindex" and followed < MAX_SITEMAPS and _same_site(loc, site):
                followed += 1
                queue.append(loc)
    return rows[:MAX_URLS]


def _same_site(loc: str, site: str) -> bool:
    return urlsplit(loc).scheme in WEB_SCHEMES and registered_domain(host_of(loc)) == site


def _pick(header: list[str], names: tuple[str, ...]) -> str | None:
    lowered = {h.strip().lower(): h for h in header}
    return next((lowered[n] for n in names if n in lowered), None)


def import_csv(path: Path) -> list[dict]:
    """Rows from a Screaming Frog / WordPress / any CSV with a URL column."""
    if not path.exists():
        raise UserFixableError(f"{path} does not exist")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        url_col = _pick(header, _URL_HEADERS)
        if url_col is None:
            raise UserFixableError(
                f"{path.name} has no url column. Add a header named url, URL or Address (found: {', '.join(header)})"
            )
        title_col, mod_col = _pick(header, _TITLE_HEADERS), _pick(header, _LASTMOD_HEADERS)
        rows = [
            _row(raw[url_col].strip(), (raw.get(mod_col) or "").strip() if mod_col else "",
                 (raw.get(title_col) or "").strip() if title_col else "")
            for raw in reader
            if urlsplit((raw.get(url_col) or "").strip()).scheme in WEB_SCHEMES
        ]
    if not rows:
        raise UserFixableError(f"{path.name} has no usable rows (every url must start with http:// or https://)")
    return rows


def save_inventory(niche: Niche, rows: list[dict]) -> None:
    write_csv(niche.paths.inventory, rows, INVENTORY_COLUMNS)


def load_inventory(niche: Niche) -> list[dict]:
    return read_csv(niche.paths.inventory)


def match_pages(pages: list[dict], inventory: list[dict]) -> list[dict]:
    """The best existing URL for each planned page, when it is similar enough to be the same topic."""
    matches = []
    for page in pages:
        keyword = page["main_keyword"]
        best_row, best_score = None, 0.0
        for row in inventory:
            slug_text = (row.get("slug") or "").replace("-", " ").replace("_", " ")
            score = max(similarity(keyword, row.get("title") or ""), similarity(keyword, slug_text))
            if score > best_score:
                best_row, best_score = row, score
        if best_row is not None and best_score >= INVENTORY_MATCH_MIN:
            matches.append({"page_id": page.get("page_id") or page.get("id"), "main_keyword": keyword,
                            "url": best_row["url"], "score": round(best_score, 2)})
    return matches


def planned_pages(niche: Niche) -> list[dict]:
    """Pages to match: the topical map when it exists, otherwise the kept rows of decisions/map.csv."""
    if niche.paths.topical_map.exists():
        data = mapio.load_map(niche.paths.topical_map)
        return [{"id": page["id"], "main_keyword": page["main_keyword"]} for _, _, page in mapio.iter_pages(data)]
    rows = read_csv(niche.paths.decisions / "map.csv")
    kept = [r for r in rows if (r.get("decision") or "keep").strip().lower() != "drop"]
    if not kept:
        raise UserFixableError("No planned pages yet. Run `content-agent map draft` first, then `inventory match`.")
    return [{"id": r["page_id"], "main_keyword": r["main_keyword"]} for r in kept]


def match_report(matches: list[dict], total_pages: int) -> str:
    """reports/inventory-match.md (Arabic, technical tokens in English)."""
    lines = [
        "# مطابقة الصفحات الموجودة مع الخريطة",
        "",
        f"عدد الصفحات المطابقة: {len(matches)} من {total_pages}",
        "",
        "الصفحة المطابقة تُحدَّث بدل كتابة صفحة جديدة. راجع كل مطابقة يدويًا قبل اعتمادها،",
        "ثم ضع الرابط في عمود `existing_url` في `decisions/map.csv`.",
        "",
        "| page_id | الكيوورد | الرابط الموجود | score |",
        "| --- | --- | --- | --- |",
    ]
    lines += [f"| {m['page_id']} | {m['main_keyword']} | {m['url']} | {m['score']} |" for m in matches]
    return "\n".join(lines) + "\n"
