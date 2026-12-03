"""Helpers shared by every command module: output, niche resolution and argument parsing."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from contentlib.fetcher import Fetcher
from contentlib.niche import Niche, find_niche_root, load_niche


def emit(text: str = "") -> None:
    """Write one line of command output."""
    sys.stdout.write(text + "\n")


def emit_json(data: object) -> None:
    emit(json.dumps(data, ensure_ascii=False, indent=2))


def warn(text: str) -> None:
    sys.stderr.write(f"WARNING: {text}\n")


def niche_from_args(args: argparse.Namespace) -> Niche:
    """The niche named by --niche, or the nearest folder above the current one that has niche.md."""
    root = Path(args.niche) if getattr(args, "niche", None) else find_niche_root(Path.cwd())
    return load_niche(root)


def make_fetcher(niche: Niche) -> Fetcher:
    """The paid-lookup layer for a command. Commands call it as `common.make_fetcher` so tests can swap it."""
    return Fetcher(niche)


def split_csv_arg(value: str | None) -> list[str]:
    """'a, b,,c' -> ['a', 'b', 'c']"""
    return [part.strip() for part in (value or "").split(",") if part.strip()]
