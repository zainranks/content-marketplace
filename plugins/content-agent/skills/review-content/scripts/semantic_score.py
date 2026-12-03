#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0", "jsonschema>=4.20"]
# ///
"""Semantic coverage of a draft against its brief (PLAN.md sections 3 and 4-G): covered / total.

Usage: semantic_score.py <page-id> [--niche DIR] [--json]
Same as: content-agent review score <page-id>. Reads the brief and the draft; nothing is fetched.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from contentlib.cli.main import main_for  # noqa: E402

COMMAND = ("review", "score")

if __name__ == "__main__":
    sys.exit(main_for(COMMAND, sys.argv[1:]))
