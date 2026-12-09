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

MATCHING = ("exact", "partial")
_URL = re.compile(r"https?://[^\s)\]>\"']+", re.I)


def _mentions(keyword: str, text: str) -> bool:
    return textutils.phrase_match(keyword, text) in MATCHING


def _first_paragraph(section: Section) -> str:
    """The first paragraph under the H2, before any H3: the bridge paragraph when H3s follow. '' if none."""
    for block in mdparse.parse_blocks(section.body):
        if block.kind == "heading":
            return ""
        text = mdparse.plain_text(block.text) if block.kind == "paragraph" else ""
        if text.strip():  # a comment-only line is not the paragraph a reader sees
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

def _competitors(niche: Niche, brief: dict) -> set[str]:
    """The niche's competitors and every site that ranks in the brief's SERP, never the niche's own domain."""
    serp = brief.get("serp_references") if isinstance(brief.get("serp_references"), list) else []
    hosts = {textutils.host_of(c) for c in niche.competitors}
    hosts |= {textutils.host_of(str(row.get("url") or "")) for row in serp if isinstance(row, dict)}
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
