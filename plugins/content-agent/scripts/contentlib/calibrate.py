"""Calibration before automation (plan §5.7): a person labels the first keywords by hand from the
SERP, without seeing the script's answer; the script's labels are then compared with theirs and
the rule weights tuned until agreement reaches the target.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from contentlib import taxonomy as tx
from contentlib import validate
from contentlib.calibrate_report import render_report, render_serps
from contentlib.config import CALIBRATION_KEYWORDS, CALIBRATION_TARGET, Thresholds
from contentlib.decide import CLEAR, decide
from contentlib.errors import UserFixableError
from contentlib.niche import Niche
from contentlib.store import now_iso, read_csv, read_json, write_csv, write_json, write_text
from contentlib.textutils import normalize_text

SHEET = "calibration.csv"
SERPS_REPORT = "calibration-serps.md"
REPORT = "calibration.md"
COLUMNS = ["keyword", "human_type", "human_format", "human2_type", "human2_format", "notes"]
HUMAN_MIXED = "mixed"
AGREE, WRONG_TYPE, WRONG_FORMAT, DEFERRED = "agree", "wrong_type", "wrong_format", "deferred"
WEIGHT_SETS = ((3, 2, 1), (2, 2, 1), (1, 1, 1), (4, 2, 1), (5, 3, 1), (3, 1, 1))
DOMINANCE_SHARES = (0.5, 0.55, 0.6, 0.65, 0.7)
MAX_TUNING_ROWS = 6
DECIMALS = 2


def sheet_path(niche: Niche) -> Path:
    return niche.paths.decisions / SHEET


def result_path(niche: Niche) -> Path:
    return niche.paths.runs / "calibration" / "result.json"


def standing(niche: Niche) -> dict:
    """Where the calibration stands after the last scoring: {"done", "passed", "agreement"}."""
    result = read_json(result_path(niche))
    if not isinstance(result, dict):
        return {"done": False, "passed": False, "agreement": None}
    return {"done": True, "passed": bool(result.get("passed")), "agreement": result.get("overall_agreement")}


def init(niche: Niche, count: int = CALIBRATION_KEYWORDS) -> dict:
    """Write the blind labelling sheet and the SERPs to judge from, keeping labels already written."""
    state = validate.load_state(niche)
    sample = [record for record in state["records"] if record["results"]][:max(count, 0)]
    if not sample:
        raise UserFixableError("The last validation run has no SERPs to calibrate on. Run `validate run` first.")
    previous = {normalize_text(row.get("keyword", "")): row for row in read_csv(sheet_path(niche))}
    rows = []
    for record in sample:
        kept = previous.get(normalize_text(record["keyword"]), {})
        rows.append({**{column: (kept.get(column) or "").strip() for column in COLUMNS}, "keyword": record["keyword"]})
    write_csv(sheet_path(niche), rows, COLUMNS)
    write_text(niche.paths.reports / SERPS_REPORT, render_serps(niche, sample))
    return {"keywords": len(rows), "file": f"decisions/{SHEET}", "serps": f"reports/{SERPS_REPORT}"}


def _kind(content_type: str, content_format: str | None) -> str:
    return f"{content_type} / {content_format}" if content_format else content_type


def _label(row: dict, prefix: str) -> tuple[str, str]:
    """(type, format) a rater wrote; the format only counts for page types that have formats."""
    content_type = (row.get(f"{prefix}_type") or "").strip().lower()
    content_format = (row.get(f"{prefix}_format") or "").strip().lower()
    return content_type, content_format if content_type in tx.TYPES_WITH_FORMATS else ""


def _label_problems(rows: list[dict], niche: Niche) -> list[str]:
    allowed = niche.known_types | set(tx.OBSERVED_ONLY_TYPES) | {HUMAN_MIXED}
    problems = []
    for row in rows:
        for prefix in ("human", "human2"):
            content_type = (row.get(f"{prefix}_type") or "").strip().lower()
            content_format = (row.get(f"{prefix}_format") or "").strip().lower()
            if content_type and content_type not in allowed:
                problems.append(f"'{row.get('keyword', '')}': {prefix}_type '{content_type}' is not a page type")
            if content_format and content_format not in tx.CONTENT_FORMATS:
                problems.append(f"'{row.get('keyword', '')}': {prefix}_format '{content_format}' is not a format")
    return problems


def _outcome(verdict: dict, human_type: str, human_format: str) -> tuple[str, bool]:
    """How the script's verdict compares with a person's label, and whether a format was compared."""
    if verdict["status"] != CLEAR:
        return DEFERRED, False
    if human_type == HUMAN_MIXED or verdict["content_type"] != human_type:
        return WRONG_TYPE, False
    if not human_format:
        return AGREE, False
    return (AGREE if verdict["content_format"] == human_format else WRONG_FORMAT), True


def _share(part: int, whole: int) -> float | None:
    return round(part / whole, DECIMALS) if whole else None


def _metrics(outcomes: list[tuple[str, bool]]) -> dict:
    settled = [pair for pair in outcomes if pair[0] != DEFERRED]
    formats = [pair for pair in settled if pair[1]]
    return {
        "settled": len(settled),
        "settled_share": _share(len(settled), len(outcomes)) or 0.0,
        "type_agreement": _share(sum(1 for o, _ in settled if o != WRONG_TYPE), len(settled)),
        "format_agreement": _share(sum(1 for o, _ in formats if o == AGREE), len(formats)),
        "overall_agreement": _share(sum(1 for o, _ in settled if o == AGREE), len(settled)),
    }


def _measured(record: dict) -> dict:
    return record.get("script_classification") or record["classification"]


def _variant(base: Thresholds, weights: tuple[int, int, int], share: float) -> Thresholds:
    return replace(base, weight_rank_1_3=weights[0], weight_rank_4_6=weights[1], weight_rank_7_10=weights[2],
                   type_dominance_share=share)


def _tuning(niche: Niche, judged: list[tuple[dict, str, str]]) -> list[dict]:
    """Agreement the same labels would reach under other rank weights and dominance thresholds."""
    limits = niche.thresholds
    current = ((limits.weight_rank_1_3, limits.weight_rank_4_6, limits.weight_rank_7_10), limits.type_dominance_share)
    weight_sets = dict.fromkeys((current[0], *WEIGHT_SETS))
    shares = dict.fromkeys((current[1], *DOMINANCE_SHARES))
    stored = [(validate.stored_labels(record), _measured(record)["classified_at"]) for record, _, _ in judged]
    options = []
    for weights in weight_sets:
        for share in shares:
            thresholds = _variant(limits, weights, share)
            outcomes = [
                _outcome(decide(snapshot, classes, thresholds, niche.custom_intents, today=day), human, fmt)
                for ((snapshot, classes), day), (_, human, fmt) in zip(stored, judged, strict=True)
            ]
            scores = _metrics(outcomes)
            options.append({"weights": list(weights), "type_dominance_share": share,
                            "overall_agreement": scores["overall_agreement"],
                            "settled_share": scores["settled_share"], "current": (weights, share) == current})
    ranked = sorted(options, key=lambda o: (-(o["overall_agreement"] or 0), -o["settled_share"], not o["current"]))
    top = ranked[:MAX_TUNING_ROWS]
    return top if any(option["current"] for option in top) else [*top, next(o for o in ranked if o["current"])]


def _human_agreement(rows: list[dict]) -> float | None:
    both = [(_label(row, "human"), _label(row, "human2")) for row in rows]
    both = [(first, second) for first, second in both if first[0] and second[0]]
    return _share(sum(1 for first, second in both if first == second), len(both))


def _details(judged: list[tuple[dict, str, str]], outcomes: list[tuple[str, bool]]) -> tuple[list[dict], list[dict]]:
    disagreements, deferred = [], []
    for (record, human_type, human_format), (outcome, _) in zip(judged, outcomes, strict=True):
        found = _measured(record)
        human = human_type if human_type == HUMAN_MIXED else _kind(human_type, human_format)
        if outcome == DEFERRED:
            deferred.append({"keyword": record["keyword"], "status": found["status"], "human": human,
                             "type_shares": found["type_shares"]})
        elif outcome != AGREE:
            disagreements.append({
                "keyword": record["keyword"], "script": _kind(found["content_type"], found["content_format"]),
                "human": human, "kind": outcome, "reasons": found["reasons"],
                "results": [{"position": r["position"], "domain": r["domain"], "label": _kind(
                    r["content_type"], r["content_format"]), "signals": r["signals"]} for r in record["results"]],
            })
    return disagreements, deferred


def score(niche: Niche) -> dict:
    """Compare the script with the hand labels; write runs/calibration/result.json and the report."""
    rows = read_csv(sheet_path(niche))
    if not rows:
        raise UserFixableError(f"decisions/{SHEET} does not exist yet. Run `content-agent calibrate init` first.")
    problems = _label_problems(rows, niche)
    if problems:
        raise UserFixableError(f"decisions/{SHEET} has labels that cannot be scored:\n  - " + "\n  - ".join(problems))
    records = {normalize_text(r["keyword"]): r for r in validate.load_state(niche)["records"]}
    judged = [(records[key], *_label(row, "human")) for row in rows
              if (key := normalize_text(row.get("keyword", ""))) in records and _label(row, "human")[0]]
    if not judged:
        raise UserFixableError(
            f"No labels yet: fill human_type (and human_format for blog_post) in decisions/{SHEET}.")
    outcomes = [_outcome(_measured(record), human, fmt) for record, human, fmt in judged]
    disagreements, deferred = _details(judged, outcomes)
    scores = _metrics(outcomes)
    complete = len(judged) == len(rows)
    agreement = scores["overall_agreement"]
    result = {
        "scored_at": now_iso(), "labelled": len(judged), "unlabelled": len(rows) - len(judged), "complete": complete,
        **scores, "target": CALIBRATION_TARGET,
        "passed": bool(complete and agreement is not None and agreement >= CALIBRATION_TARGET),
        "human_agreement": _human_agreement(rows), "disagreements": disagreements, "deferred": deferred,
        "tuning": _tuning(niche, judged),
    }
    write_json(result_path(niche), result)
    write_text(niche.paths.reports / REPORT, render_report(niche, result))
    return result
