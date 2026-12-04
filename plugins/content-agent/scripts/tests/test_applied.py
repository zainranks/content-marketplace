"""Which approved file a step last ran on: how `status` knows what is still waiting to be applied."""
import pytest
from support import make_niche

from contentlib import applied, gates
from contentlib.store import write_csv


def approved_map_csv(niche, page_id="p"):
    write_csv(niche.paths.decisions / "map.csv", [{"page_id": page_id}], ["page_id"])
    gates.approve(niche.paths, "map", by="K")


def test_a_step_is_due_once_its_file_is_approved_and_until_it_has_run(tmp_path):
    niche = make_niche(tmp_path)
    assert applied.is_due(niche, "map_build") is False  # nothing to apply yet
    write_csv(niche.paths.decisions / "map.csv", [{"page_id": "p"}], ["page_id"])
    assert applied.is_due(niche, "map_build") is False  # not approved: the approval comes first
    gates.approve(niche.paths, "map", by="K")
    assert applied.is_due(niche, "map_build") is True

    applied.record(niche, "map_build")

    assert applied.is_due(niche, "map_build") is False


def test_a_new_approval_of_other_content_makes_the_step_due_again(tmp_path):
    niche = make_niche(tmp_path)
    approved_map_csv(niche)
    applied.record(niche, "map_build")
    gates.approve(niche.paths, "map", by="Sara")  # the same file approved again: nothing new to apply
    assert applied.is_due(niche, "map_build") is False

    approved_map_csv(niche, page_id="another")

    assert applied.is_due(niche, "map_build") is True


def test_steps_are_tracked_apart(tmp_path):
    niche = make_niche(tmp_path)
    approved_map_csv(niche)
    write_csv(niche.paths.decisions / "gap.csv", [{"keyword": "g"}], ["keyword"])
    gates.approve(niche.paths, "gap", by="K")
    applied.record(niche, "gap_promote")
    assert applied.is_due(niche, "gap_promote") is False and applied.is_due(niche, "map_build") is True


def test_recording_a_step_whose_file_is_not_approved_changes_nothing(tmp_path):
    niche = make_niche(tmp_path)
    applied.record(niche, "map_build")  # e.g. a build of a file that changed meanwhile: nothing to remember
    approved_map_csv(niche)
    assert applied.is_due(niche, "map_build") is True


def test_an_unknown_step_is_refused(tmp_path):
    with pytest.raises(ValueError, match="unknown step"):
        applied.is_due(make_niche(tmp_path), "launch")
