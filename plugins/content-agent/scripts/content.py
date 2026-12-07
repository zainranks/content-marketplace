#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0", "jsonschema>=4.20", "openpyxl>=3.1"]
# ///
"""Content Agent command line. Run with: uv run content.py <command> (or the `content-agent` wrapper)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from contentlib.cli.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
