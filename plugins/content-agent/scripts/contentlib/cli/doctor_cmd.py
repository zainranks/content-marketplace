"""`doctor`: is this machine ready? Python, the niche folder, DataForSEO credentials and, with
`--online`, the account balance and whether DataForSEO Labs covers the niche's language.

Credentials are only ever reported as found or missing; their values are never printed.
"""
from __future__ import annotations

import argparse
import sys

from contentlib import dfs
from contentlib.cli.common import emit, emit_json, niche_from_args
from contentlib.dfs import default_client
from contentlib.errors import AccountError, ContentError, UserFixableError
from contentlib.niche import Niche

OK, WARN, FAIL = "ok", "warn", "fail"
MIN_PYTHON = (3, 10)
LOW_BALANCE_USD = 1.0
FAILURE_EXIT_CODE = 1


def _check(name: str, status: str, detail: str) -> dict:
    return {"name": name, "status": status, "detail": detail}


def _python() -> dict:
    version = sys.version_info
    found = f"Python {version.major}.{version.minor}.{version.micro}"
    if (version.major, version.minor) >= MIN_PYTHON:
        return _check("python", OK, found)
    return _check("python", FAIL, f"{found}: version {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer is needed")


def _niche(args: argparse.Namespace) -> tuple[dict, Niche | None]:
    try:
        niche = niche_from_args(args)
    except UserFixableError as exc:
        return _check("niche", WARN, f"{exc} Create one with /content-agent:setup-niche."), None
    detail = f"{niche.name} ({niche.domain}), location {niche.location_code}, language {niche.language_code}"
    return _check("niche", OK, detail), niche


def _credentials() -> dict:
    try:
        dfs.load_credentials()
    except AccountError as exc:
        return _check("credentials", FAIL, str(exc))
    return _check("credentials", OK, "DataForSEO credentials found (values are never shown)")


def _balance(balance: float | None) -> dict:
    if balance is None:
        return _check("balance", WARN, "the account answered but the balance could not be read")
    if balance < LOW_BALANCE_USD:
        return _check("balance", WARN, f"${balance:.2f} left: top up before a big run")
    return _check("balance", OK, f"${balance:.2f} left")


def _labs_language(niche: Niche, languages: list[str]) -> dict:
    if niche.language_code in languages:
        return _check("labs_language", OK, f"DataForSEO Labs covers '{niche.language_code}' in {niche.location_code}")
    return _check(
        "labs_language", WARN,
        f"DataForSEO Labs has no keyword data for '{niche.language_code}' in location {niche.location_code}: "
        "volumes will come from Google Ads only (no difficulty), and gap analysis will find little",
    )


def _online(niche: Niche | None) -> list[dict]:
    try:
        client = default_client()
        found = [_balance(client.balance())]
        if niche is not None:
            found.append(_labs_language(niche, client.labs_languages(niche.location_code)))
    except ContentError as exc:
        return [_check("balance", FAIL, str(exc))]
    return found


def _doctor(args: argparse.Namespace) -> int:
    niche_check, niche = _niche(args)
    found = [_python(), niche_check, _credentials()]
    if args.online:
        found.extend(_online(niche))
    healthy = all(check["status"] != FAIL for check in found)
    if args.json:
        emit_json({"ok": healthy, "checks": found})
    else:
        for check in found:
            emit(f"[{check['status']}] {check['name']}: {check['detail']}")
    return 0 if healthy else FAILURE_EXIT_CODE


def register(subparsers: argparse._SubParsersAction) -> None:
    doctor = subparsers.add_parser("doctor", help="check the tools, the niche folder and the DataForSEO account")
    doctor.add_argument("--online", action="store_true", help="also ask DataForSEO for the balance (free call)")
    doctor.add_argument("--json", action="store_true")
    doctor.set_defaults(handler=_doctor)
