#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0", "jsonschema>=4.20"]
# ///
"""Classify one keyword from its SERP (PLAN.md sections 3 and 5): content type, format, angle, intent.

Usage: classify_serp.py "<keyword>" [--niche DIR] [--refresh] [--json]
Same as: content-agent validate classify "<keyword>". One SERP request unless it is cached.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from contentlib.cli.main import main_for  # noqa: E402

COMMAND = ("validate", "classify")

if __name__ == "__main__":
    sys.exit(main_for(COMMAND, sys.argv[1:]))
