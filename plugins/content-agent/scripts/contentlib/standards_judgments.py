"""The reviewer's standards judgment (`standards` block of `reviews/<id>.judgments.json`).

One entry for every id of `ws.CRITERIA`; each quote is verified against the draft exactly like the
evidence of the other judgments. PRESENCE criteria pass only with verified quotes, VIOLATION criteria
fail only with a verified quote of the offending text.
"""
from __future__ import annotations

from dataclasses import dataclass

from contentlib import mdparse, textutils
from contentlib import writing_standards as ws
from contentlib.checkresult import FAIL, NEEDS_JUDGMENT, PASS, make_result
from contentlib.errors import UserFixableError
from contentlib.judgments import DraftText, quote_problem
from contentlib.mdparse import Draft

CHECK_ID = "standards_judgment"
SOFT_CTAS = "soft_ctas"
COUNTED = ("information_gain_items", SOFT_CTAS, "objections_defused")  # one distinct place per item
NO_QUOTE_AR = "الاقتباس غير موجود في الدرافت"
DROPPED_AR = "مخالفة مرفوضة لأن اقتباسها غير موجود في الدرافت"
MISSING_AR = "حكم المراجع ناقص على المعيار"
MIN_QUOTES = 1  # a PRESENCE pass always needs at least one verified quote


@dataclass(frozen=True)
class _Verdict:
    missing: tuple[str, ...] = ()
    details: tuple[str, ...] = ()


# ------------------------------------------------------------------ shape

def check_shape(data: dict, source: str) -> dict:
    """Fail fast with a clear message when the `standards` block is malformed. No block is fine."""
    if "standards" not in data:
        return data
    block = data["standards"]
    if not isinstance(block, dict):
        raise UserFixableError(f"{source}: 'standards' must be a JSON object")
    criteria = block.get("criteria")
    if not isinstance(criteria, list):
        raise UserFixableError(f"{source}: 'standards.criteria' must be a list")
    seen: set[str] = set()
    for entry in criteria:
        _check_entry(entry, source, seen)
    return data


def _check_entry(entry: object, source: str, seen: set[str]) -> None:
    if not isinstance(entry, dict):
        raise UserFixableError(f"{source}: every criterion is an object with 'id', 'pass', 'evidence', 'fix'")
    cid = entry.get("id")
    if not isinstance(cid, str) or cid not in ws.CRITERIA:
        raise UserFixableError(f"{source}: unknown criterion id '{cid}' (known: {', '.join(ws.CRITERIA)})")
    if cid in seen:
        raise UserFixableError(f"{source}: criterion '{cid}' is listed twice")
    seen.add(cid)
    if not isinstance(entry.get("pass"), bool):
        raise UserFixableError(f"{source}: '{cid}': 'pass' must be true or false")
    evidence = entry.get("evidence")
    ok = evidence is None or isinstance(evidence, str) or (
        isinstance(evidence, list) and all(isinstance(q, str) for q in evidence))
    if not ok:
        raise UserFixableError(f"{source}: '{cid}': 'evidence' must be a string or a list of strings")
    if not entry["pass"] and not str(entry.get("fix") or "").strip():
        raise UserFixableError(f"{source}: '{cid}': pass false needs a 'fix' (what to change)")


# ------------------------------------------------------------------ verification

def _quotes(entry: dict) -> list[str]:
    evidence = entry.get("evidence")
    raw = [evidence] if isinstance(evidence, str) else list(evidence or [])
    return list(dict.fromkeys(q for q in raw if q.strip()))


def _split(quotes: list[str], text: DraftText) -> tuple[list[str], list[str]]:
    good = [q for q in quotes if quote_problem(q, text, "") is None]
    return good, [q for q in quotes if q not in good]


# ------------------------------------------------------------------ counted criteria

BLOCK_BREAK = "¶"  # never a token: a counted quote cannot run across two blocks
_NOT_PROSE = ("heading", "code")


@dataclass(frozen=True)
class _Context:
    text: DraftText
    prose: tuple[str, ...]  # tokens of the reader's prose, no headings or comments
    body_prose: tuple[str, ...]  # the same, before the hard CTA block (where soft CTAs live)


def _prose_tokens(draft: Draft, stop_line: int | None) -> tuple[str, ...]:
    tokens: list[str] = []
    for block in mdparse.parse_blocks(mdparse.without_comments(draft.body)):
        if block.kind in _NOT_PROSE or (stop_line is not None and block.line >= stop_line):
            continue
        tokens += textutils.tokens(mdparse.plain_text(block.text)) + [BLOCK_BREAK]
    return tuple(tokens)


def _context(draft: Draft) -> _Context:
    hard_cta = next((s.heading.line for s in draft.sections if s.marker == ws.HARD_CTA_SECTION), None)
    return _Context(DraftText(draft), _prose_tokens(draft, None), _prose_tokens(draft, hard_cta))


def _free_span(needle: tuple[str, ...], stream: tuple[str, ...], taken: list[range]) -> range | None:
    size = len(needle)
    for start in range(len(stream) - size + 1):
        span = range(start, start + size)
        if stream[start:start + size] == needle and not any(set(span) & set(t) for t in taken):
            return span
    return None


def _distinct(quotes: list[str], stream: tuple[str, ...]) -> int:
    """How many quotes are separate places of the prose: a repeat or an overlapping window adds nothing."""
    taken: list[range] = []
    for needle in dict.fromkeys(tuple(textutils.tokens(q)) for q in quotes):
        span = _free_span(needle, stream, taken)
        if span is not None:
            taken.append(span)
    return len(taken)


def _verified_count(cid: str, quotes: list[str], ctx: _Context) -> int:
    good, _ = _split(quotes, ctx.text)
    if cid not in COUNTED:
        return len(good)
    return _distinct(good, ctx.body_prose if cid == SOFT_CTAS else ctx.prose)


def _required(cid: str, brief: dict) -> int:
    conversion = brief.get("conversion") if isinstance(brief.get("conversion"), dict) else {}
    counts = {
        "information_gain_items": len(brief.get("information_gain_items") or []),
        "soft_ctas": ws.SOFT_CTA_MIN,
        "objections_defused": len(conversion.get("objections") or []),
    }
    return max(MIN_QUOTES, counts.get(cid, MIN_QUOTES))


def _line(cid: str, fix: str, quote: str = "") -> str:
    return f"{cid}: {fix}" + (f" («{quote}»)" if quote else "")


def _presence(entry: dict, ctx: _Context, brief: dict) -> _Verdict:
    cid, fix = entry["id"], str(entry.get("fix") or "").strip()
    if not entry["pass"]:
        return _Verdict(missing=(_line(cid, fix),))
    found = _verified_count(cid, _quotes(entry), ctx)
    need = _required(cid, brief)
    if found >= need:
        return _Verdict()
    reason = NO_QUOTE_AR if not found else f"{NO_QUOTE_AR} ({found}/{need})"
    return _Verdict(missing=(_line(cid, reason),))


def _violation(entry: dict, text: DraftText) -> _Verdict:
    cid, fix = entry["id"], str(entry.get("fix") or "").strip()
    if entry["pass"]:
        return _Verdict()
    good, _ = _split(_quotes(entry), text)
    if not good:
        return _Verdict(details=(f"{DROPPED_AR}: {cid}",))
    return _Verdict(missing=(_line(cid, fix, good[0]),))


def _judge(entry: dict, ctx: _Context, brief: dict) -> _Verdict:
    kind = ws.CRITERIA[entry["id"]][0]
    return _presence(entry, ctx, brief) if kind == ws.PRESENCE else _violation(entry, ctx.text)


# ------------------------------------------------------------------ the check

def criterion_holds(entry: object, draft: Draft, brief: dict) -> bool:
    """True when this one judgment would pass `build_check` on this draft. A malformed entry does not hold:
    it is judged again, which is the safe side."""
    if not isinstance(entry, dict) or entry.get("id") not in ws.CRITERIA or not isinstance(entry.get("pass"), bool):
        return False
    try:
        return not _judge(entry, _context(draft), brief).missing
    except (TypeError, KeyError, AttributeError, ValueError):
        return False


def build_check(data: dict, draft: Draft, brief: dict) -> dict:
    """The `standards_judgment` check: NEEDS_JUDGMENT while ids are missing, else PASS / FAIL."""
    entries = {e["id"]: e for e in (data.get("standards") or {}).get("criteria", [])}
    absent = [cid for cid in ws.CRITERIA if cid not in entries]
    if absent:
        return make_result(CHECK_ID, NEEDS_JUDGMENT, missing=[f"{MISSING_AR}: {cid}" for cid in absent])
    ctx = _context(draft)
    verdicts = [_judge(entries[cid], ctx, brief) for cid in ws.CRITERIA]
    missing = [line for v in verdicts for line in v.missing]
    details = [line for v in verdicts for line in v.details]
    return make_result(CHECK_ID, FAIL if missing else PASS, details=details, missing=missing)
