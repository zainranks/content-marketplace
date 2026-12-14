"""`niche init` (create a niche folder from the template), `niche check` (validate niche.md) and
`niche quran-corpus` (download the Quran.com text with full tashkeel into sources/)."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

from contentlib import quran_corpus
from contentlib import writing_standards as ws
from contentlib.cli.common import emit, emit_json, niche_from_args, split_csv_arg
from contentlib.errors import UserFixableError
from contentlib.niche import NICHE_FILE, NichePaths, load_niche, unknown_key_warnings
from contentlib.store import write_csv, write_text
from contentlib.textutils import host_of

TEMPLATES = Path(__file__).resolve().parents[3] / "templates"
NICHE_SUBFOLDERS = (
    "decisions", "reports", "runs", "briefs", "drafts", "reviews", "exports",
    "serp-cache", "sources", "formats",
)
KEYWORD_INPUT_FIELDS = ["keyword", "type", "notes"]
NICHE_GITIGNORE = "*.tmp\n.DS_Store\n"
SEO_ACUITY_SOURCES_NOTE = (
    "\nمحتوى العميل الأصلي (الخدمات، المنهجية، البراهين، الأسئلة اللي بيجاوبها) في فولدر `sources/`. "
    "هو المصدر الأساسي لكل مقال، والبحث على الويب بيكمّله بس. أضف هنا أي مصدر معتمد تاني.\n"
)
SEO_ACUITY_CTA_NOTE = (
    "\nاكتب هنا الـ CTA الافتراضي للعميل (نص الزر أو كوده بالظبط). لو البريف ما حدّدش زر، "
    "الكاتب بيحط `[CTA button placeholder]`.\n"
)


def _yaml_list(values: list[str]) -> str:
    return "[" + ", ".join(values) + "]"


def _standards_replacements(profile: str, internal_links: str | None) -> dict[str, str]:
    """The template's `writing_standards`, `internal_links` and the per-profile body notes."""
    links_line = "# internal_links: true" if internal_links is None else f"internal_links: {internal_links}"
    seo_acuity = profile == ws.SEO_ACUITY
    return {
        "{{writing_standards}}": profile,
        "{{internal_links_line}}": links_line,
        "{{sources_note}}": SEO_ACUITY_SOURCES_NOTE if seo_acuity else "",
        "{{cta_note}}": SEO_ACUITY_CTA_NOTE if seo_acuity else "",
    }


def _init(args: argparse.Namespace) -> int:
    root = Path(args.dir)
    paths = NichePaths(root)
    if paths.niche_file.exists():
        raise UserFixableError(f"{paths.niche_file} already exists; edit it instead of running init again")
    supported = split_csv_arg(args.supported_types) or ["blog_post", "hub"]
    replacements = {
        **_standards_replacements(args.writing_standards, args.internal_links),
        "{{name}}": args.name,
        "{{domain}}": host_of(args.domain),
        "{{language_code}}": args.language,
        "{{location_code}}": str(args.location),
        "{{supported_types}}": _yaml_list(supported),
        "{{competitors}}": _yaml_list([host_of(c) for c in split_csv_arg(args.competitors)]),
    }
    text = (TEMPLATES / NICHE_FILE).read_text(encoding="utf-8")
    for placeholder, value in replacements.items():
        text = text.replace(placeholder, value)
    for sub in NICHE_SUBFOLDERS:
        (root / sub).mkdir(parents=True, exist_ok=True)
    write_text(paths.niche_file, text)
    if not paths.keywords_input.exists():
        write_csv(paths.keywords_input, [], KEYWORD_INPUT_FIELDS)
    if not (root / ".gitignore").exists():
        write_text(root / ".gitignore", NICHE_GITIGNORE)
    niche = load_niche(root)
    emit(f"Created niche '{niche.name}' in {root}")
    emit(f"Next: fill the prose sections of {NICHE_FILE}, then add keywords to {paths.keywords_input.name}")
    return 0


def _check(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    summary = {
        "name": niche.name, "domain": niche.domain, "language_code": niche.language_code,
        "location_code": niche.location_code, "device": niche.device,
        "default_content_type": niche.default_content_type,
        "supported_types": list(niche.supported_types),
        "custom_types": [c.id for c in niche.custom_types],
        "competitors": list(niche.competitors),
        "thresholds": asdict(niche.thresholds),
        "empty_sections": [name for name, body in niche.sections.items() if not body.strip()],
        "fact_check_configured": bool(niche.fact_check),
        "writing_standards": niche.writing_standards,
        "internal_links": niche.internal_links,
        "warnings": unknown_key_warnings(niche.root),
    }
    if args.json:
        emit_json(summary)
        return 0
    emit(f"niche.md is valid: {niche.name} ({niche.domain}, {niche.language_code}/{niche.location_code})")
    emit(f"Supported types: {', '.join(niche.supported_types)}")
    emit(f"Writing standards: {niche.writing_standards}")
    emit(f"Internal links: {'on' if niche.internal_links else 'off'}")
    emit(f"Competitors: {', '.join(niche.competitors) or 'none yet'}")
    if summary["empty_sections"]:
        emit(f"Sections still empty: {', '.join(summary['empty_sections'])}")
    for warning in summary["warnings"]:
        emit(f"Warning: {warning}")
    return 0


def _quran_corpus(args: argparse.Namespace) -> int:
    niche = niche_from_args(args)
    target = quran_corpus.write_corpus(niche.root, args.file)
    emit(f"Wrote {target}: {quran_corpus.VERSE_COUNT} verses from Quran.com, full tashkeel")
    emit(f"Point fact_check.corpora (id: quran) at file: {args.file} with exact: true, so every quoted verse "
         "must match Quran.com character for character")
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    niche = subparsers.add_parser("niche", help="create or check a niche folder")
    actions = niche.add_subparsers(dest="niche_action", metavar="<action>")

    init = actions.add_parser("init", help="create a new niche folder from the template")
    init.add_argument("--dir", required=True, help="folder to create")
    init.add_argument("--name", required=True)
    init.add_argument("--domain", required=True)
    init.add_argument("--language", required=True, help="DataForSEO language code, e.g. ar")
    init.add_argument("--location", required=True, type=int, help="DataForSEO location code, e.g. 2818")
    init.add_argument("--supported-types", help="comma-separated content types the site can build")
    init.add_argument("--competitors", help="comma-separated competitor domains")
    init.add_argument("--writing-standards", choices=ws.PROFILES, default=ws.DEFAULT,
                      help="writing standards profile (default: default)")
    init.add_argument("--internal-links", choices=("true", "false"),
                      help="internal links in articles (default: true)")
    init.set_defaults(handler=_init)

    check = actions.add_parser("check", help="validate niche.md and show the loaded configuration")
    check.add_argument("--json", action="store_true")
    check.set_defaults(handler=_check)

    corpus = actions.add_parser("quran-corpus",
                                help="download the Quran.com Uthmani text (full tashkeel) as the niche's Quran corpus")
    corpus.add_argument("--file", default=quran_corpus.DEFAULT_CORPUS_FILE,
                        help=f"path inside the niche folder (default: {quran_corpus.DEFAULT_CORPUS_FILE})")
    corpus.set_defaults(handler=_quran_corpus)
