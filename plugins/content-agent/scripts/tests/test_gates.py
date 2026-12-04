import pytest

from contentlib import gates
from contentlib.errors import GateNotApproved, UserFixableError
from contentlib.niche import NichePaths


@pytest.fixture
def paths(tmp_path):
    (tmp_path / "decisions").mkdir()
    (tmp_path / "decisions" / "validation.csv").write_text("keyword,decision\nx,keep\n", encoding="utf-8")
    return NichePaths(tmp_path)


def test_approve_records_who_and_when(paths):
    record = gates.approve(paths, "validation", by="Khaled", note="ok")
    assert record["by"] == "Khaled" and record["note"] == "ok" and record["at"]
    assert gates.approval(paths, "validation")["by"] == "Khaled"


def test_approval_is_void_after_the_decision_file_changes(paths):
    gates.approve(paths, "validation", by="Khaled")
    paths.decisions.joinpath("validation.csv").write_text("keyword,decision\nx,drop\n", encoding="utf-8")
    assert gates.approval(paths, "validation") is None


def test_require_passes_when_approved(paths):
    gates.approve(paths, "validation", by="Khaled")
    gates.require(paths, "validation")


def test_require_blocks_an_unapproved_gate_and_says_how_to_approve(paths):
    with pytest.raises(GateNotApproved, match="approve validation"):
        gates.require(paths, "validation")


def test_approve_needs_a_human_name(paths):
    with pytest.raises(UserFixableError, match="--by"):
        gates.approve(paths, "validation", by="  ")


def test_approve_fails_when_there_is_nothing_to_approve(paths):
    with pytest.raises(UserFixableError, match="map.csv"):
        gates.approve(paths, "map", by="Khaled")


def test_unknown_gate_is_rejected(paths):
    with pytest.raises(UserFixableError, match="Unknown gate"):
        gates.approve(paths, "launch", by="Khaled")


def test_brief_gate_is_tied_to_the_page_brief_file(paths):
    paths.briefs.mkdir()
    paths.brief_json("fadl-surah-al-mulk").write_text("{}", encoding="utf-8")
    gates.approve(paths, "brief:fadl-surah-al-mulk", by="Khaled")
    assert gates.approval(paths, "brief:fadl-surah-al-mulk") is not None
    assert gates.approval(paths, "brief:other-page") is None


def test_revoke_removes_an_approval(paths):
    gates.approve(paths, "validation", by="Khaled")
    gates.revoke(paths, "validation")
    assert gates.approval(paths, "validation") is None


def test_an_approval_survives_a_change_of_line_endings(paths):
    """git on Windows checks text files out with CRLF: the approved decisions are still the same."""
    gates.approve(paths, "validation", by="Khaled")
    target = paths.decisions / "validation.csv"
    target.write_bytes(target.read_bytes().replace(b"\n", b"\r\n"))
    assert gates.approval(paths, "validation")["by"] == "Khaled"
