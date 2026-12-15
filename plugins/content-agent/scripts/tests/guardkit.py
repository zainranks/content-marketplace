"""Shared helpers of the guard's tests: a workspace with one niche folder in it, and one call per tool."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import guard

HOOK = Path(guard.__file__).resolve().parent / "run-guard.sh"
HOOK_TIMEOUT = 30  # seconds for one run of the hook command
VERDICTS = {0: "allow", 2: "deny"}  # the hook's exit codes; 0 with a JSON decision on stdout is a question
RESEARCHER = "content-agent:seo-researcher"
WRITER = "content-agent:content-writer"
REVIEWER = "content-agent:content-reviewer"
FACT_CHECKER = "content-agent:fact-checker"
NICHE_FOLDERS = ("decisions", "runs/validation", "serp-cache/serp", "briefs", "drafts", "reviews", "packs")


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


def hook(command: str, cwd: Path, agent: str | None = None, env: dict | None = None) -> tuple[str, str]:
    """(allow | deny | ask | error, what the guard printed) for a Bash call sent through the hook command
    itself (`sh run-guard.sh`, what hooks.json runs), with the event on stdin."""
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd),
             **({"agent_type": agent} if agent else {})}
    done = run_hook_script(json.dumps(event), env)
    kind = "ask" if done.returncode == 0 and done.stdout.strip() else VERDICTS.get(done.returncode, "error")
    return kind, done.stderr + done.stdout


def run_hook_script(payload: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["/bin/sh", str(HOOK)], input=payload, capture_output=True, text=True,
                          timeout=HOOK_TIMEOUT, check=False, env=env)
