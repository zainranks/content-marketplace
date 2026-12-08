"""Format templates (DESIGN section 5.4): which sections a page of a given format must have.

Lookup order: the niche's `formats/` folder first, then the plugin's reference templates.
The front matter is validated here, where it enters the program.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import urlsplit

from contentlib import gates, taxonomy
from contentlib import writing_standards as ws
from contentlib.errors import UserFixableError
from contentlib.niche import Niche, checked_template_name
from contentlib.store import split_front_matter

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
PLUGIN_FORMATS = PLUGIN_ROOT / "skills" / "write-content" / "references" / "formats"
PLACEMENTS = ("intro", "body")
SNIPPET_TARGETS = ("paragraph", "list", "table", "none")
VALUE_CHECKS = ("max_words", "min_words", "min_numbered_items", "min_subheadings", "min_h2",
                "min_items_same_structure", "min_items", "max_items")
MONEY_ROLE = "money"
FLAG_CHECKS = ("has_table", "has_list", "has_ordered_list", "has_cta")
RANGE_CHECKS = ("intro_words", "first_paragraph_words")
PROFILE_FORMATS_DIRNAME = {ws.SEO_ACUITY: "seo-acuity"}
CHECK_TYPES = VALUE_CHECKS + FLAG_CHECKS + RANGE_CHECKS


@dataclass(frozen=True)
class CheckSpec:
    type: str
    params: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SectionSpec:
    id: str
    label: str
    required: bool
    placement: str
    checks: tuple[CheckSpec, ...] = ()


@dataclass(frozen=True)
class FormatSpec:
    id: str
    label: str
    snippet_target: str
    sections: tuple[SectionSpec, ...]
    document_checks: tuple[CheckSpec, ...]
    body: str
    path: Path
    strict: bool = False


def format_id_for(classification: dict) -> str:
    """The template id for a page: its format for articles, its type for everything else."""
    content_type = classification.get("content_type") or ""
    if content_type in taxonomy.TYPES_WITH_FORMATS:
        return classification.get("content_format") or taxonomy.DEFAULT_FORMAT
    return content_type


def _candidates(niche: Niche, format_id: str) -> list[Path]:
    hyphen = format_id.replace("_", "-")
    names = [f"{format_id}.md"] + ([f"{hyphen}.md"] if hyphen != format_id else [])
    profile_dir = PROFILE_FORMATS_DIRNAME.get(niche.writing_standards)
    profile = [PLUGIN_FORMATS / profile_dir / f"{hyphen}.md"] if profile_dir else []
    return [niche.paths.formats / name for name in names] + profile + [PLUGIN_FORMATS / f"{hyphen}.md"]


def _template_folders(niche: Niche) -> set[Path]:
    profiles = (PLUGIN_FORMATS / name for name in PROFILE_FORMATS_DIRNAME.values())
    return {folder.resolve() for folder in (niche.paths.formats, PLUGIN_FORMATS, *profiles)}


def template_path(niche: Niche, format_id: str) -> Path:
    """The template file a format reads: the niche's own, the writing profile's, then the plugin's. The id
    is a plain name (a brief or an answer may carry anything), and the file found must sit in one of those
    folders."""
    candidates = _candidates(niche, checked_template_name(format_id))
    for path in candidates:
        if path.exists():
            if path.resolve().parent not in _template_folders(niche):
                raise UserFixableError(f"{path} is outside the formats folders, so it is not read as a template.")
            return path
    niche_path, plugin_path = candidates[0], candidates[-1]
    raise UserFixableError(
        f"No format template for '{format_id}'. Looked in {niche_path} and {plugin_path}. "
        f"To add one, copy the plugin's guide.md (skills/write-content/references/formats/guide.md) "
        f"to {niche_path} and edit its sections."
    )


def template_label(niche: Niche, format_id: str) -> str:
    """The template's path as the brief shows it: relative to the niche, or to the plugin."""
    path = template_path(niche, format_id)
    if path.is_relative_to(niche.root):
        return path.relative_to(niche.root).as_posix()
    return "plugin: " + path.relative_to(PLUGIN_ROOT).as_posix()


def _url_path(url: str) -> str:
    try:
        return urlsplit(url.strip()).path
    except ValueError:
        return ""


def template_for_url(niche: Niche, url: str) -> str | None:
    """The template of the longest `page_templates` prefix the URL's path starts with, or None."""
    path = _url_path(url or "")
    matches = [(len(prefix), name) for prefix, name in niche.page_templates.items() if path.startswith(prefix)]
    return max(matches)[1] if matches else None


def _page_url(page: dict) -> str:
    return str(page.get("url") or page.get("planned_url") or page.get("existing_url") or "")


def template_for_page(niche: Niche, page: dict) -> str | None:
    """The `page_templates` name for the page's URL (the one mapping brief and write use), or None."""
    return template_for_url(niche, _page_url(page))


def format_id_for_page(niche: Niche, page: dict) -> str:
    """A money page follows the template of its URL prefix; every other page its classified format."""
    if page.get("page_role") == MONEY_ROLE:
        mapped = template_for_page(niche, page)
        if mapped:
            return mapped
    return format_id_for(page["classification"])


def has_no_template(niche: Niche, page: dict) -> bool:
    """True for a money page whose URL matches no `page_templates` prefix."""
    return page.get("page_role") == MONEY_ROLE and template_for_page(niche, page) is None


def is_page_template(niche: Niche, format_id: str) -> bool:
    """True when niche.md's `page_templates` names this format for a URL prefix."""
    return format_id in niche.page_templates.values()


def _page_template(niche: Niche, format_id: str, path: Path, spec: FormatSpec) -> FormatSpec:
    """A template `page_templates` names is the client's fixed section list: it must be the niche's own file,
    it is always strict (whatever its front matter says now) and it always needs the person's approval."""
    if path.parent != niche.paths.formats:
        raise UserFixableError(
            f"القالب '{format_id}' مذكور في page_templates في niche.md لكن مفيش ملف formats/{format_id}.md في "
            f"فولدر النيتش. الحل: content-agent template capture <url> --name {format_id}، وبعدها الشخص "
            f'يكتب: ! content-agent approve template:{format_id} --by "<name>"'
        )
    gates.require(niche.paths, f"{gates.TEMPLATE_PREFIX}{path.stem}")
    return spec if spec.strict else replace(spec, strict=True)


def load_format(niche: Niche, format_id: str) -> FormatSpec:
    """The format's spec. A strict template of the niche, and every template `page_templates` names, must be
    approved by a person first."""
    path = template_path(niche, format_id)
    spec = _parse(path)
    if is_page_template(niche, format_id):
        return _page_template(niche, format_id, path, spec)
    if spec.strict and path.parent == niche.paths.formats:
        gates.require(niche.paths, f"{gates.TEMPLATE_PREFIX}{path.stem}")
    return spec


def _parse(path: Path) -> FormatSpec:
    name = path.name
    meta, body = split_front_matter(path.read_text(encoding="utf-8"), name)
    if not meta.get("id"):
        raise UserFixableError(f"{name}: the front matter needs an 'id'")
    raw_sections = meta.get("sections")
    if not isinstance(raw_sections, list) or not raw_sections:
        raise UserFixableError(f"{name}: the front matter needs a non-empty 'sections' list")
    snippet = str(meta.get("snippet_target") or "none")
    if snippet not in SNIPPET_TARGETS:
        raise UserFixableError(f"{name}: snippet_target '{snippet}' must be one of {', '.join(SNIPPET_TARGETS)}")
    strict = meta.get("strict", False)
    if not isinstance(strict, bool):
        raise UserFixableError(f"{name}: strict must be true or false, got {strict!r}")
    sections = tuple(_section(raw, name) for raw in raw_sections)
    seen: set[str] = set()
    for section in sections:
        if section.id in seen:
            raise UserFixableError(f"{name}: duplicate section id '{section.id}'")
        seen.add(section.id)
    return FormatSpec(
        id=str(meta["id"]), label=str(meta.get("label") or meta["id"]), snippet_target=snippet,
        sections=sections, document_checks=_checks(meta.get("document_checks"), name),
        body=body, path=path, strict=strict,
    )


def _section(raw: object, name: str) -> SectionSpec:
    if not isinstance(raw, dict) or not raw.get("id"):
        raise UserFixableError(f"{name}: every section needs a section 'id'")
    placement = str(raw.get("placement") or "body")
    if placement not in PLACEMENTS:
        raise UserFixableError(
            f"{name}: section '{raw['id']}' has placement: {placement} (use {' or '.join(PLACEMENTS)})"
        )
    return SectionSpec(
        id=str(raw["id"]), label=str(raw.get("label") or raw["id"]), required=bool(raw.get("required", True)),
        placement=placement, checks=_checks(raw.get("checks"), name),
    )


def _checks(raw: object, name: str) -> tuple[CheckSpec, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise UserFixableError(f"{name}: checks must be a list")
    return tuple(_check(item, name) for item in raw)


def _check(item: object, name: str) -> CheckSpec:
    if not isinstance(item, dict) or "type" not in item:
        raise UserFixableError(f"{name}: every check needs a 'type', got {item!r}")
    kind = str(item["type"])
    params = {k: v for k, v in item.items() if k != "type"}
    if kind not in CHECK_TYPES:
        raise UserFixableError(f"{name}: unknown check type '{kind}'. Known: {', '.join(CHECK_TYPES)}")
    if kind in VALUE_CHECKS and not _is_number(params.get("value")):
        raise UserFixableError(f"{name}: check '{kind}' needs a numeric 'value'")
    if kind in RANGE_CHECKS:
        bounds = [params.get("min"), params.get("max")]
        if all(b is None for b in bounds) or not all(b is None or _is_number(b) for b in bounds):
            raise UserFixableError(f"{name}: check '{kind}' needs 'min' and/or 'max' as numbers")
    return CheckSpec(kind, params)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)
