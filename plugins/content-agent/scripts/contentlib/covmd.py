"""Small markdown helpers shared by the coverage and blind-eval reports."""
from __future__ import annotations

EMPTY = "—"


def cell(value: object) -> str:
    text = "" if value is None else str(value)
    return (text or EMPTY).replace("|", "\\|").replace("\n", " ")


def table(headers: list[str], rows: list[list[object]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(":---" for _ in headers) + " |"]
    return lines + ["| " + " | ".join(cell(value) for value in row) + " |" for row in rows]


def percent(share: float | None) -> str:
    return EMPTY if share is None else f"{round(share * 100)}%"


def number(value: float | None) -> str:
    return EMPTY if value is None else f"{value:g}"
