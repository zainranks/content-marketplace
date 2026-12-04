"""Shared helpers of the guard's tests: a workspace with one niche folder in it, and one call per tool."""
from __future__ import annotations

from pathlib import Path

import guard

RESEARCHER = "content-agent:seo-researcher"
WRITER = "content-agent:content-writer"
REVIEWER = "content-agent:content-reviewer"
FACT_CHECKER = "content-agent:fact-checker"
NICHE_FOLDERS = ("decisions", "runs/validation", "serp-cache/serp", "briefs", "drafts", "reviews")


def make_site(root: Path) -> Path:
    """A workspace whose `quran` folder is a niche."""
    niche = root / "quran"
    for folder in NICHE_FOLDERS:
        (niche / folder).mkdir(parents=True)
    (niche / "niche.md").write_text("---\nname: quran\n---\n", encoding="utf-8")
    return root


def bash(command: str, cwd: Path, agent: str | None = None) -> tuple[str, str]:
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
    return guard.decide({**event, **({"agent_type": agent} if agent else {})})


def write(path: str, cwd: Path, agent: str | None = None, tool: str = "Write") -> tuple[str, str]:
    event = {"tool_name": tool, "tool_input": {"file_path": path}, "cwd": str(cwd)}
    return guard.decide({**event, **({"agent_type": agent} if agent else {})})
