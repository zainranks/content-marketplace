"""Blind quality check, step two: open the sealed key, validate the ratings and compare the agent's
articles with the human-written ones."""
from __future__ import annotations

from pathlib import Path

from contentlib import evals
from contentlib.errors import UserFixableError
from contentlib.evals_report import render_report
from contentlib.niche import Niche
from contentlib.store import now_iso, read_csv, read_json, write_json, write_text

MIN_RATING, MAX_RATING = 1, 5
YES_VALUES, NO_VALUES = ("yes", "y"), ("no", "n")
MEAN_DIGITS = 2
SCORE_COLUMNS = {"accuracy": "accuracy_1_5", "usefulness": "usefulness_1_5",
                 "natural_language": "natural_language_1_5"}
REPORT_FILE = "blind-eval.md"


def result_path(niche: Niche) -> Path:
    return niche.paths.runs / "evals" / "result.json"


def _rating(raw: str) -> int | None:
    text = raw.strip()
    if text.isdigit() and MIN_RATING <= int(text) <= MAX_RATING:
        return int(text)
    return None


def _check_row(row: dict) -> tuple[dict | None, list[str]]:
    """(the parsed ratings, problems). A row with every rating cell empty is unrated: (None, [])."""
    cells = {column: (row.get(column) or "").strip() for column in evals.RATING_COLUMNS}
    if not any(cells.values()):
        return None, []
    problems, parsed = [], {}
    for name, column in SCORE_COLUMNS.items():
        value = _rating(cells[column]) if cells[column] else None
        if value is None:
            problems.append(f"{column} is empty" if not cells[column]
                            else f"{column} '{cells[column]}' must be a whole number {MIN_RATING}-{MAX_RATING}")
        parsed[name] = value
    answer = cells["would_publish"].lower()
    if answer in YES_VALUES + NO_VALUES:
        parsed["would_publish"] = answer in YES_VALUES
    else:
        problems.append("would_publish is empty" if not answer else f"would_publish '{cells['would_publish']}' "
                        "must be yes or no")
    return (parsed if not problems else None), problems


def _read_rows(niche: Niche, key: dict) -> tuple[dict[str, dict], list[str], list[str]]:
    """(parsed ratings by item, problems, unrated items)."""
    parsed: dict[str, dict] = {}
    problems: list[str] = []
    seen: set[str] = set()
    for row in read_csv(evals.sheet_path(niche)):
        item = (row.get("item") or "").strip()
        if item not in key:
            problems.append(f"{item or '(blank item)'}: not an item of the last blind-pack")
            continue
        if item in seen:
            problems.append(f"{item}: appears twice in the sheet")
        seen.add(item)
        ratings, errors = _check_row(row)
        problems += [f"{item}: {error}" for error in errors]
        if ratings is not None:
            parsed[item] = {**ratings, "notes": (row.get("notes") or "").strip()}
    return parsed, problems, sorted(item for item in key if item not in parsed)


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), MEAN_DIGITS) if values else None


def _source_stats(items: list[str], parsed: dict[str, dict]) -> dict:
    rated = [parsed[i] for i in items if i in parsed]
    stats = {"items": len(items), "rated": len(rated)}
    for name in SCORE_COLUMNS:
        stats[name] = _mean([r[name] for r in rated])
    stats["publish_rate"] = _mean([1 if r["would_publish"] else 0 for r in rated])
    return stats


def _gap(stats: dict[str, dict]) -> dict | None:
    agent, human = stats.get(evals.AGENT), stats.get(evals.HUMAN)
    if not agent or not human or not agent["rated"] or not human["rated"]:
        return None
    return {name: round(agent[name] - human[name], MEAN_DIGITS) for name in (*SCORE_COLUMNS, "publish_rate")}


def blind_score(niche: Niche) -> dict:
    """Score the filled sheet; writes runs/evals/result.json and reports/blind-eval.md."""
    key = (read_json(evals.key_path(niche), default={}) or {}).get("items")
    if not key:
        raise UserFixableError("There is no blind-pack yet. Run `content-agent eval blind-pack` first.")
    sheet = evals.sheet_path(niche).relative_to(niche.root)
    parsed, problems, unrated = _read_rows(niche, key)
    if problems:
        raise UserFixableError(f"{sheet} has ratings that cannot be scored:\n  - " + "\n  - ".join(problems))
    if not parsed:
        raise UserFixableError(f"No ratings yet: fill the rating columns of {sheet} (1-5, and yes/no), then rerun.")
    by_source: dict[str, list[str]] = {}
    for item, info in sorted(key.items()):
        by_source.setdefault(info["source"], []).append(item)
    stats = {source: _source_stats(items, parsed) for source, items in sorted(by_source.items())}
    result = {
        "scored_at": now_iso(), "rated": len(parsed), "unrated": unrated, "sources": stats, "gap": _gap(stats),
        "items": [{"item": item, "source": key[item]["source"], "ref": key[item]["ref"], **parsed[item]}
                  for item in sorted(parsed)],
    }
    write_json(result_path(niche), result)
    write_text(niche.paths.reports / REPORT_FILE, render_report(niche, result))
    return result
