"""Load a niche folder: niche.md front matter is the machine-readable config, its body is the
prose (audience, tone, rules) the writing and review agents read."""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from contentlib import taxonomy as tx
from contentlib import writing_standards as ws
from contentlib.config import DEFAULT_DEVICE, DEFAULT_EXISTING_MARKER, DEFAULT_SKIP_TABS, Thresholds
from contentlib.errors import UserFixableError
from contentlib.store import split_front_matter
from contentlib.textutils import host_of

NICHE_FILE = "niche.md"
KNOWN_KEYS = (
    "name", "domain", "language_code", "location_code", "device", "default_content_type", "supported_types",
    "custom_types", "competitors", "brand_terms", "thresholds", "fact_check", "writing_standards",
    "internal_links", "page_roles", "tab_roles", "existing_marker", "skip_tabs", "skip_urls",
    "page_templates", "cta_codes", "cta_box", "videos",
)
MEDIA_KEYS = ("cta_box", "videos")  # the client's HTML CTA box and the video library, files in the niche folder
REQUIRED_FIELDS = ("name", "domain", "language_code", "location_code")
DEVICES = ("mobile", "desktop")
PAGE_ROLES = ("money", "informational")
DEFAULT_SKIP_URLS = ("/",)
_TYPE_ID = re.compile(r"^[a-z][a-z0-9_]*$")
_SECTION = re.compile(r"^##\s+(.+?)\s*$", re.M)
_PAGE_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")  # the same shape the map schema requires
PAGE_ID_MAX_CHARS = 80
_TEMPLATE_NAME = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*")
TEMPLATE_NAME_MAX_CHARS = 60


def checked_page_id(page_id: str) -> str:
    """A page id is used in file names, so anything that is not a plain id is refused here."""
    if not isinstance(page_id, str) or len(page_id) > PAGE_ID_MAX_CHARS or not _PAGE_ID.fullmatch(page_id):
        shown = str(page_id)[:PAGE_ID_MAX_CHARS]
        raise UserFixableError(
            f"'{shown}' is not a page id. A page id looks like 'fadl-surah-al-mulk' (lowercase letters, digits "
            "and hyphens); `content-agent map show` lists them."
        )
    return page_id


def checked_template_name(name: str) -> str:
    """A template name is a file name under formats/, so anything that is not a plain name is refused."""
    if not isinstance(name, str) or len(name) > TEMPLATE_NAME_MAX_CHARS or not _TEMPLATE_NAME.fullmatch(name):
        raise UserFixableError(
            f"'{str(name)[:TEMPLATE_NAME_MAX_CHARS]}' is not a valid template name. Use lowercase letters, digits, "
            "hyphens and underscores, for example 'course-page'."
        )
    return name


@dataclass(frozen=True)
class CustomType:
    """A page type that exists only in this niche (for example text_page for a Quran site)."""

    id: str
    label: str
    intent: str
    title_patterns: tuple[str, ...]
    url_patterns: tuple[str, ...]
    domains: tuple[str, ...]


@dataclass(frozen=True)
class NichePaths:
    root: Path

    @property
    def niche_file(self) -> Path:
        return self.root / NICHE_FILE

    @property
    def keywords_input(self) -> Path:
        return self.root / "keywords-input.csv"

    @property
    def topical_map(self) -> Path:
        return self.root / "topical-map.json"

    @property
    def inventory(self) -> Path:
        return self.root / "inventory.csv"

    @property
    def spend(self) -> Path:
        return self.root / "spend.jsonl"

    @property
    def serp_cache(self) -> Path:
        return self.root / "serp-cache"

    @property
    def decisions(self) -> Path:
        return self.root / "decisions"

    @property
    def reports(self) -> Path:
        return self.root / "reports"

    @property
    def runs(self) -> Path:
        return self.root / "runs"

    @property
    def briefs(self) -> Path:
        return self.root / "briefs"

    @property
    def drafts(self) -> Path:
        return self.root / "drafts"

    @property
    def reviews(self) -> Path:
        return self.root / "reviews"

    @property
    def exports(self) -> Path:
        return self.root / "exports"

    @property
    def sources(self) -> Path:
        return self.root / "sources"

    @property
    def formats(self) -> Path:
        return self.root / "formats"

    @property
    def evals(self) -> Path:
        return self.root / "evals"

    @property
    def imports(self) -> Path:
        return self.root / "imports"

    @property
    def import_json(self) -> Path:
        return self.imports / "mastersheet.json"

    @property
    def approvals(self) -> Path:
        return self.decisions / "approvals.json"

    def template(self, name: str) -> Path:
        return self.formats / f"{checked_template_name(name)}.md"

    def brief_json(self, page_id: str) -> Path:
        return self.briefs / f"{checked_page_id(page_id)}.brief.json"

    def brief_md(self, page_id: str) -> Path:
        return self.briefs / f"{checked_page_id(page_id)}.md"

    def brief_data(self, page_id: str) -> Path:
        return self.briefs / f"{checked_page_id(page_id)}.data.json"

    def answers(self, page_id: str) -> Path:
        return self.briefs / f"{checked_page_id(page_id)}.answers.json"

    def brief_current(self, page_id: str) -> Path:
        return self.briefs / f"{checked_page_id(page_id)}.current.md"

    def fanout_json(self, page_id: str) -> Path:
        return self.briefs / f"{checked_page_id(page_id)}.fanout.json"

    def draft(self, page_id: str) -> Path:
        return self.drafts / f"{checked_page_id(page_id)}.md"

    def review_json(self, page_id: str) -> Path:
        return self.reviews / f"{checked_page_id(page_id)}.review.json"

    def review_md(self, page_id: str) -> Path:
        return self.reviews / f"{checked_page_id(page_id)}.review.md"

    def judgments(self, page_id: str) -> Path:
        return self.reviews / f"{checked_page_id(page_id)}.judgments.json"

    def factcheck(self, page_id: str) -> Path:
        return self.reviews / f"{checked_page_id(page_id)}.factcheck.json"

    def reviewed_draft(self, page_id: str) -> Path:
        """The draft the last finalized round judged: the next round's packs compare against it."""
        return self.reviews / f"{checked_page_id(page_id)}.reviewed.md"

    @property
    def packs(self) -> Path:
        return self.root / "packs"

    def export(self, page_id: str) -> Path:
        return self.exports / f"{checked_page_id(page_id)}.md"


@dataclass(frozen=True)
class Niche:
    paths: NichePaths
    name: str
    domain: str
    language_code: str
    location_code: int
    device: str
    default_content_type: str
    supported_types: tuple[str, ...]
    custom_types: tuple[CustomType, ...]
    competitors: tuple[str, ...]
    brand_terms: tuple[str, ...]
    thresholds: Thresholds
    fact_check: dict
    body: str
    sections: dict[str, str]
    writing_standards: str = ws.DEFAULT
    internal_links: bool = True
    page_roles: dict[str, tuple[str, ...]] = field(default_factory=dict)
    tab_roles: dict[str, str] = field(default_factory=dict)
    existing_marker: tuple[str, ...] = DEFAULT_EXISTING_MARKER
    skip_tabs: tuple[str, ...] = DEFAULT_SKIP_TABS
    skip_urls: tuple[str, ...] = DEFAULT_SKIP_URLS
    page_templates: dict[str, str] = field(default_factory=dict)
    cta_codes: dict[str, str] = field(default_factory=dict)
    cta_box: str = ""  # path of the HTML box the export puts at every `[CTA box]` line; "" = no box
    videos: str = ""  # path of the video library the writer picks two videos from; "" = no videos

    @property
    def root(self) -> Path:
        return self.paths.root

    @property
    def custom_intents(self) -> dict[str, str]:
        return {c.id: c.intent for c in self.custom_types}

    @property
    def known_types(self) -> set[str]:
        """Every page type that may appear in this niche's files: built-in plus custom."""
        return {*tx.CONTENT_TYPES, *(c.id for c in self.custom_types)}

    def supports(self, content_type: str) -> bool:
        return content_type in self.supported_types


def find_niche_root(start: Path) -> Path:
    """The nearest folder at or above `start` that holds niche.md."""
    start = start.resolve()
    for folder in (start, *start.parents):
        if (folder / NICHE_FILE).exists():
            return folder
    raise UserFixableError(
        f"No {NICHE_FILE} found in {start} or any parent folder. Run this inside a niche folder "
        "(create one with the setup-niche skill) or pass --niche <folder>."
    )


def unknown_key_warnings(root: Path) -> list[str]:
    """One warning per top-level front-matter key of niche.md that no setting reads, with the closest known key."""
    meta, _ = split_front_matter(NichePaths(Path(root)).niche_file.read_text(encoding="utf-8"), NICHE_FILE)
    warnings = []
    for key in meta:
        if key in KNOWN_KEYS:
            continue
        close = difflib.get_close_matches(str(key), KNOWN_KEYS, n=1, cutoff=0.0)
        warnings.append(f"unknown key '{key}' in {NICHE_FILE} (closest known key: '{close[0]}')")
    return warnings


def load_niche(root: Path) -> Niche:
    paths = NichePaths(Path(root))
    if not paths.niche_file.exists():
        raise UserFixableError(f"{paths.niche_file} does not exist")
    meta, body = split_front_matter(paths.niche_file.read_text(encoding="utf-8"), NICHE_FILE)
    missing = [f for f in REQUIRED_FIELDS if meta.get(f) in (None, "")]
    if missing:
        raise UserFixableError(f"{NICHE_FILE} is missing required field(s): {', '.join(missing)}")
    custom_types = tuple(_custom_type(raw) for raw in _as_list(meta.get("custom_types"), "custom_types"))
    known_types = set(tx.CONTENT_TYPES) | {c.id for c in custom_types}
    supported = tuple(_as_list(meta.get("supported_types"), "supported_types")) or ("blog_post", "hub")
    unknown = [t for t in supported if t not in known_types]
    if unknown:
        raise UserFixableError(
            f"{NICHE_FILE}: unknown supported_types {', '.join(unknown)}. "
            f"Use built-in types ({', '.join(tx.CONTENT_TYPES)}) or define them under custom_types."
        )
    default_type = str(meta.get("default_content_type") or "blog_post")
    if default_type not in known_types:
        raise UserFixableError(f"{NICHE_FILE}: default_content_type '{default_type}' is not a known type")
    return Niche(
        paths=paths,
        name=str(meta["name"]),
        domain=host_of(str(meta["domain"])),
        language_code=str(meta["language_code"]),
        location_code=_location_code(meta["location_code"]),
        device=_device(meta.get("device")),
        default_content_type=default_type,
        supported_types=supported,
        custom_types=custom_types,
        competitors=tuple(host_of(str(c)) for c in _as_list(meta.get("competitors"), "competitors")),
        brand_terms=tuple(str(t) for t in _as_list(meta.get("brand_terms"), "brand_terms")),
        thresholds=Thresholds.from_mapping(meta.get("thresholds")),
        fact_check=meta.get("fact_check") or {},
        body=body,
        sections=_sections(body),
        **_writing_settings(meta),
        **_import_settings(meta),
        **{key: _niche_file(meta.get(key), key) for key in MEDIA_KEYS},
    )


def _writing_settings(meta: dict) -> dict:
    """`writing_standards` (a profile of writing_standards.py) and `internal_links` (its default follows it)."""
    profile = str(meta.get("writing_standards") or ws.DEFAULT)
    if profile not in ws.PROFILES:
        raise UserFixableError(f"{NICHE_FILE}: writing_standards must be one of {', '.join(ws.PROFILES)}, "
                               f"got '{profile}'")
    links = meta.get("internal_links", ws.internal_links_default(profile))
    if not isinstance(links, bool):
        raise UserFixableError(f"{NICHE_FILE}: internal_links must be true or false, got {links!r}")
    return {"writing_standards": profile, "internal_links": links}


def _import_settings(meta: dict) -> dict:
    """The mastersheet import settings: page roles by URL prefix or tab, markers, skips, templates, CTA codes."""
    return {
        "page_roles": _page_roles(meta.get("page_roles")),
        "tab_roles": _tab_roles(meta.get("tab_roles")),
        "existing_marker": _strings(meta.get("existing_marker"), "existing_marker", DEFAULT_EXISTING_MARKER),
        "skip_tabs": _strings(meta.get("skip_tabs"), "skip_tabs", DEFAULT_SKIP_TABS),
        "skip_urls": _strings(meta.get("skip_urls"), "skip_urls", DEFAULT_SKIP_URLS),
        "page_templates": _string_map(meta.get("page_templates"), "page_templates"),
        "cta_codes": _string_map(meta.get("cta_codes"), "cta_codes"),
    }


def _niche_file(value: object, field_name: str) -> str:
    """A path relative to the niche folder that stays inside it, or "" when the key is not set."""
    if value is None or value == "":
        return ""
    path = PurePosixPath(value) if isinstance(value, str) else None
    if path is None or path.is_absolute() or ".." in path.parts:
        raise UserFixableError(f"{NICHE_FILE}: {field_name} must be a file path inside the niche folder "
                               f"(e.g. sources/cta-box.html), got {value!r}")
    return str(path)


def _mapping(value: object, field_name: str) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise UserFixableError(f"{NICHE_FILE}: {field_name} must be a mapping (key: value)")
    return value


def _strings(value: object, field_name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    if value is None:
        return default
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise UserFixableError(f"{NICHE_FILE}: {field_name} must be a list of text values")
    return tuple(value)


def _string_map(value: object, field_name: str) -> dict[str, str]:
    mapping = _mapping(value, field_name)
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in mapping.items()):
        raise UserFixableError(f"{NICHE_FILE}: {field_name} must map text to text")
    return dict(mapping)


def _role(value: object, field_name: str) -> str:
    if value not in PAGE_ROLES:
        raise UserFixableError(f"{NICHE_FILE}: {field_name} role must be one of {', '.join(PAGE_ROLES)}, got {value!r}")
    return value  # type: ignore[return-value]


def _page_roles(value: object) -> dict[str, tuple[str, ...]]:
    mapping = _mapping(value, "page_roles")
    return {_role(role, "page_roles"): _strings(prefixes, "page_roles", ()) for role, prefixes in mapping.items()}


def _tab_roles(value: object) -> dict[str, str]:
    mapping = _mapping(value, "tab_roles")
    if not all(isinstance(tab, str) for tab in mapping):
        raise UserFixableError(f"{NICHE_FILE}: tab_roles keys must be tab names")
    return {tab: _role(role, "tab_roles") for tab, role in mapping.items()}


def _as_list(value: object, field: str) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        raise UserFixableError(f"{NICHE_FILE}: {field} must be a list")
    return value


def _location_code(value: object) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise UserFixableError(
            f"{NICHE_FILE}: location_code must be a DataForSEO location number (e.g. 2818 for Egypt), got {value!r}"
        ) from exc


def _device(value: object) -> str:
    device = str(value or DEFAULT_DEVICE)
    if device not in DEVICES:
        raise UserFixableError(f"{NICHE_FILE}: device must be one of {', '.join(DEVICES)}, got '{device}'")
    return device


def _custom_type(raw: object) -> CustomType:
    if not isinstance(raw, dict) or not raw.get("id"):
        raise UserFixableError(f"{NICHE_FILE}: every custom_types entry needs an id")
    type_id = str(raw["id"])
    if not _TYPE_ID.match(type_id) or type_id in tx.CONTENT_TYPES + tx.OBSERVED_ONLY_TYPES:
        raise UserFixableError(
            f"{NICHE_FILE}: custom type id '{type_id}' must be lowercase_with_underscores and not a built-in type"
        )
    intent = str(raw.get("intent") or "informational")
    if intent not in tx.INTENTS:
        raise UserFixableError(f"{NICHE_FILE}: custom type '{type_id}' has unknown intent '{intent}'")
    return CustomType(
        id=type_id,
        label=str(raw.get("label") or type_id),
        intent=intent,
        title_patterns=tuple(str(p) for p in _as_list(raw.get("title_patterns"), "title_patterns")),
        url_patterns=tuple(str(p) for p in _as_list(raw.get("url_patterns"), "url_patterns")),
        domains=tuple(host_of(str(d)) for d in _as_list(raw.get("domains"), "domains")),
    )


def _sections(body: str) -> dict[str, str]:
    """Body text keyed by its '## ' headings."""
    matches = list(_SECTION.finditer(body))
    sections = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        sections[match.group(1)] = body[match.end():end].strip()
    return sections
