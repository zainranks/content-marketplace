"""serp-cache/: every paid DataForSEO result is stored here and reused until it is older than its
TTL (plan section 9), so re-running a step never buys the same data twice."""
from __future__ import annotations

import hashlib
from pathlib import Path

from contentlib.store import days_since, now_iso, read_json, write_json

KEY_CHARS = 16

SERP = "serp"
OVERVIEW = "overview"
ONPAGE = "onpage"
LABS = "labs"


class Cache:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    @staticmethod
    def key(*parts: object) -> str:
        """Stable id for a request: case and extra spaces in any part do not matter."""
        normalized = "|".join(" ".join(str(part).lower().split()) for part in parts)
        return hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:KEY_CHARS]

    def path(self, kind: str, key: str) -> Path:
        return self.root / kind / f"{key}.json"

    def get(self, kind: str, key: str, max_age_days: int, today: str | None = None) -> dict | None:
        """The stored entry, or None when it is missing or older than max_age_days."""
        entry = read_json(self.path(kind, key))
        if not isinstance(entry, dict) or not entry.get("fetched_at"):
            return None
        if days_since(entry["fetched_at"], today) > max_age_days:
            return None
        return entry

    def put(self, kind: str, key: str, request: dict, result: object, cost: float,
            fetched_at: str | None = None) -> dict:
        entry = {
            "kind": kind, "request": request, "fetched_at": fetched_at or now_iso(),
            "cost": cost, "result": result,
        }
        write_json(self.path(kind, key), entry)
        return entry
