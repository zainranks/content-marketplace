import json
from pathlib import Path

import pytest
from support import make_niche

from contentlib.cli import doctor_cmd
from contentlib.cli.main import main
from contentlib.errors import AccountError

SECRET_LOGIN, SECRET_PASSWORD = "team-login-value", "team-password-value"


class FakeAccount:
    def __init__(self, balance=12.5, languages=("ar", "en")):
        self._balance, self._languages = balance, list(languages)

    def balance(self):
        return self._balance

    def labs_languages(self, location_code):
        return self._languages


@pytest.fixture
def no_credentials(monkeypatch, tmp_path):
    for name in ("DATAFORSEO_LOGIN", "DATAFORSEO_USERNAME", "DATAFORSEO_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "empty-home")


@pytest.fixture
def credentials(monkeypatch, no_credentials):
    monkeypatch.setenv("DATAFORSEO_LOGIN", SECRET_LOGIN)
    monkeypatch.setenv("DATAFORSEO_PASSWORD", SECRET_PASSWORD)


def doctor(capsys, *argv):
    code = main([*argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def checks(out):
    return {check["name"]: check for check in json.loads(out)["checks"]}


def test_missing_credentials_fail_with_the_fix(tmp_path, capsys, no_credentials):
    niche = make_niche(tmp_path / "site")
    code, out, _ = doctor(capsys, "--niche", str(niche.root), "doctor")
    assert code == 1 and "[fail] credentials" in out and "DATAFORSEO_LOGIN" in out
    assert "[ok] niche" in out and "quran" in out


def test_credentials_are_confirmed_without_being_shown(tmp_path, capsys, credentials):
    niche = make_niche(tmp_path / "site")
    code, out, err = doctor(capsys, "--niche", str(niche.root), "doctor")
    assert code == 0 and "[ok] credentials" in out
    assert SECRET_LOGIN not in out + err and SECRET_PASSWORD not in out + err


def test_outside_a_niche_folder_is_a_warning_not_a_failure(tmp_path, capsys, credentials, monkeypatch):
    monkeypatch.chdir(tmp_path)
    code, out, _ = doctor(capsys, "doctor")
    assert code == 0 and "[warn] niche" in out and "setup-niche" in out


def test_online_checks_show_the_balance_and_the_language_support(tmp_path, capsys, credentials, monkeypatch):
    niche = make_niche(tmp_path / "site")
    monkeypatch.setattr(doctor_cmd, "default_client", lambda: FakeAccount())
    code, out, _ = doctor(capsys, "--niche", str(niche.root), "doctor", "--online", "--json")
    found = checks(out)
    assert code == 0 and json.loads(out)["ok"] is True
    assert found["balance"]["status"] == "ok" and "12.50" in found["balance"]["detail"]
    assert found["labs_language"]["status"] == "ok"


def test_online_warns_when_labs_has_no_data_for_the_language(tmp_path, capsys, credentials, monkeypatch):
    niche = make_niche(tmp_path / "site")
    monkeypatch.setattr(doctor_cmd, "default_client", lambda: FakeAccount(balance=0.4, languages=("en",)))
    code, out, _ = doctor(capsys, "--niche", str(niche.root), "doctor", "--online", "--json")
    found = checks(out)
    assert code == 0
    assert found["labs_language"]["status"] == "warn" and "Google Ads" in found["labs_language"]["detail"]
    assert found["balance"]["status"] == "warn"


def test_an_account_problem_online_is_a_failure(tmp_path, capsys, credentials, monkeypatch):
    def broken():
        raise AccountError("HTTP 401 from DataForSEO (check credentials and balance)")

    niche = make_niche(tmp_path / "site")
    monkeypatch.setattr(doctor_cmd, "default_client", broken)
    code, out, _ = doctor(capsys, "--niche", str(niche.root), "doctor", "--online")
    assert code == 1 and "[fail] balance" in out and "401" in out


def test_outside_a_niche_folder_the_fix_is_said_once(tmp_path, capsys, credentials, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _, out, _ = doctor(capsys, "doctor")
    niche_line = next(line for line in out.splitlines() if "niche" in line and "[warn]" in line)
    assert niche_line.lower().count("create one") == 1
