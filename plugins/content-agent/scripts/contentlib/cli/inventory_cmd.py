"""`inventory` commands. Filled in by the module owner (see docs/dev/DESIGN.md)."""
from __future__ import annotations

import argparse


def register(subparsers: argparse._SubParsersAction) -> None:
    """Add this group's commands to the CLI."""
