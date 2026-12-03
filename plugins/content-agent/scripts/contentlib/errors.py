"""Exceptions shared by every command. Each carries the process exit code the CLI returns."""
from __future__ import annotations


class ContentError(Exception):
    """Unexpected failure inside the tool."""

    exit_code = 1


class UserFixableError(ContentError):
    """Bad input, invalid file or missing data that the user can fix and retry."""

    exit_code = 2


class ApprovalRequired(ContentError):
    """A paid operation is larger than the approval threshold; rerun with explicit approval."""

    exit_code = 3


class AccountError(ContentError):
    """DataForSEO credentials, balance or account problem: stop the whole run."""

    exit_code = 4


class GateNotApproved(ContentError):
    """A human approval gate is still open, so the next stage must not run."""

    exit_code = 5
