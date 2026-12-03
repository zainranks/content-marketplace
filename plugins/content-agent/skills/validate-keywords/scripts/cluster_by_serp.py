#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0", "jsonschema>=4.20"]
# ///
"""Show which keywords share a page, by the results their SERPs have in common (PLAN.md sections 3, 4-B).

Usage: cluster_by_serp.py [--niche DIR] [--json]
Same as: content-agent validate groups. Reads the last validation run; nothing is fetched.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from contentlib.cli.main import main_for  # noqa: E402

COMMAND = ("validate", "groups")

if __name__ == "__main__":
    sys.exit(main_for(COMMAND, sys.argv[1:]))
