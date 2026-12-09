"""The team's writing guide (إرشادات الكتابة, 2026-12-09) on top of the SEO Acuity standards.

Keywords sit in their H2 and in the first paragraph under it: the main keyword in the first H2 (the first
section after the intro), every secondary keyword in an H2 of its own. A source is never a competitor's
site. Messages are Arabic and say what to change, like the rest of `standards_checks`.
"""
from __future__ import annotations

import re

from contentlib import mdparse, textutils
from contentlib import writing_standards as ws
from contentlib.mdparse import Draft, Section
from contentlib.niche import Niche
from contentlib.store import read_json

MATCHING = ("exact", "partial")
_URL = re.compile(r"https?://[^\s)\]>\"']+", re.I)
_MARKER_ONLY = re.compile(r"^\[[^\]\n]+\]$")
# A site that ranks in the SERP is a competitor unless it is a credible public source the guide asks for:
# a government, academic, international or military domain (also as a country's second level: gov.sa,
# edu.eg, ac.uk) or one of these reference sites. A site the niche lists as a competitor always is one.
CREDIBLE_LABELS = ("gov", "edu", "ac", "int", "mil")
CREDIBLE_SITES = ("wikipedia.org",)
CREDIBLE_LABEL_DEPTH = 2  # the last two labels of the host: "moh.gov.sa" -> gov, sa


def _mentions(keyword: str, text: str) -> bool:
    return textutils.phrase_match(keyword, text) in MATCHING


def _first_paragraph(section: Section) -> str:
    """The first paragraph under the H2, before any H3: the bridge paragraph when H3s follow. '' if none."""
    for block in mdparse.parse_blocks(section.body):
        if block.kind == "heading":
            return ""
        text = mdparse.plain_text(block.text).strip() if block.kind == "paragraph" else ""
        if text and not _MARKER_ONLY.match(text):  # lists, tables, comments and [image: …] are skipped
            return text
    return ""


def main_keyword_in_first_paragraph(draft: Draft, brief: dict) -> list[str]:
    keyword = str(brief.get("main_keyword") or "").strip()
    if not keyword or not draft.sections or _mentions(keyword, _first_paragraph(draft.sections[0])):
        return []
    heading = draft.sections[0].heading.text
    return [f"أول فقرة تحت أول H2 «{heading}» لازم تحتوي الكيوورد «{keyword}»: اكتبها في أول جملة تحت العنوان"]


def _secondaries(brief: dict) -> list[str]:
    """The brief's secondary keywords, without blanks, repeats or the main keyword itself."""
    main = textutils.normalize_text(str(brief.get("main_keyword") or ""))
    value = brief.get("secondary_keywords") or []
    found: dict[str, str] = {}
    for item in value if isinstance(value, list) else []:
        text = " ".join(str(item).split())
        key = textutils.normalize_text(text)
        if key and key != main:
            found.setdefault(key, text)
    return list(found.values())


def _secondary_problem(keyword: str, sections: tuple[Section, ...]) -> str | None:
    headed = [s for s in sections if _mentions(keyword, s.heading.text)]
    if not headed:
        return f"الكيوورد الثانوية «{keyword}»: مالهاش عنوان H2 خاص بيها، أضف H2 فيه الكيوورد وفقرة تحته فيها الكيوورد"
    if any(_mentions(keyword, _first_paragraph(s)) for s in headed):
        return None
    return (f"الكيوورد الثانوية «{keyword}»: موجودة في عنوان «{headed[0].heading.text}» لكن مش في أول فقرة "
            "تحته، اكتبها في أول جملة تحت العنوان")


def secondary_keywords_in_h2(draft: Draft, brief: dict) -> list[str]:
    problems = (_secondary_problem(keyword, draft.sections) for keyword in _secondaries(brief))
    return [problem for problem in problems if problem]


# ------------------------------------------------------------------ sources: never a competitor

def _serp_rows(niche: Niche, brief: dict) -> list:
    """The brief's `serp_references`, or the ones `brief prepare` wrote to data.json when the brief left them out."""
    rows = brief.get("serp_references")
    if not isinstance(rows, list) and brief.get("page_id"):
        data = read_json(niche.paths.brief_data(str(brief["page_id"])), default=None)
        rows = data.get("serp_references") if isinstance(data, dict) else None
    return rows if isinstance(rows, list) else []


def _credible(host: str) -> bool:
    labels = host.split(".")[-CREDIBLE_LABEL_DEPTH:]
    return any(label in CREDIBLE_LABELS for label in labels) or any(_same_site(host, s) for s in CREDIBLE_SITES)


def _competitors(niche: Niche, brief: dict) -> set[str]:
    """The niche's competitors and every non-credible site that ranks in the SERP, never the niche's own domain."""
    rows = [row for row in _serp_rows(niche, brief) if isinstance(row, dict)]
    ranking = {textutils.host_of(str(row.get("url") or "")) for row in rows}
    hosts = {textutils.host_of(c) for c in niche.competitors} | {h for h in ranking if not _credible(h)}
    own = textutils.host_of(niche.domain)
    return {host for host in hosts if host and not _same_site(host, own)}


def _same_site(host: str, site: str) -> bool:
    return bool(site) and (host == site or host.endswith("." + site))


def competitor_sources(niche: Niche, draft: Draft, brief: dict) -> list[str]:
    section = next((s for s in draft.sections if s.marker == ws.SOURCES_SECTION), None)
    if section is None:
        return []
    rivals = _competitors(niche, brief)
    hosts = dict.fromkeys(textutils.host_of(url) for url in _URL.findall(section.body))
    found = [host for host in hosts if any(_same_site(host, rival) for rival in rivals)]
    return [f"المصادر: «{host}» موقع منافس، احذفه وحط مصدر موثوق غير منافس (حكومي أو أكاديمي أو منظمة معروفة)"
            " أو سيب المصدر لو مفيش" for host in found]
