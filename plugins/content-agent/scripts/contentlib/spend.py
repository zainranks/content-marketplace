"""spend.jsonl: one line per paid API call (who, when, what, cost), read from the API's own cost field."""
from __future__ import annotations

import getpass
import os
import threading
from pathlib import Path

from contentlib.store import append_jsonl, now_iso, read_jsonl

COST_DECIMALS = 4
_lock = threading.Lock()


def current_user() -> str:
    return os.environ.get("CONTENT_AGENT_USER") or getpass.getuser()


def record(path: Path, kind: str, label: str, cost: float, user: str | None = None) -> None:
    entry = {"at": now_iso(), "user": user or current_user(), "kind": kind, "label": label, "cost": cost}
    with _lock:
        append_jsonl(path, entry)


def summary(path: Path) -> dict:
    by_kind: dict[str, dict] = {}
    for entry in read_jsonl(path):
        bucket = by_kind.setdefault(entry["kind"], {"calls": 0, "cost": 0.0})
        bucket["calls"] += 1
        bucket["cost"] = round(bucket["cost"] + float(entry["cost"]), COST_DECIMALS)
    return {
        "by_kind": by_kind,
        "total_cost": round(sum(b["cost"] for b in by_kind.values()), COST_DECIMALS),
        "total_calls": sum(b["calls"] for b in by_kind.values()),
    }
