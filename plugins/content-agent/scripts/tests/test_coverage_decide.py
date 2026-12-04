"""A person's answer to an Intent Shift finding: the page stays as it is (`coverage keep`)."""
import pytest
from covkit import FADL_KEYWORD, HUB_KEYWORD, SERVICE_RESULTS, TAFSIR_KEYWORD, TODAY, write_scenario
from support import FakeDfs, Fetcher, blog_results, make_niche, make_serp

from contentlib import coverage_decide, coverage_run, mapio
from contentlib.errors import UserFixableError

LATER = "2026-12-20"


def serps(**overrides):
    base = {
        HUB_KEYWORD: make_serp(HUB_KEYWORD, blog_results("hub")),
        FADL_KEYWORD: make_serp(FADL_KEYWORD, SERVICE_RESULTS),
        TAFSIR_KEYWORD: make_serp(TAFSIR_KEYWORD, SERVICE_RESULTS),
    }
    return {**base, **overrides}


def mixed_serp(keyword):
    rows = [row for pair in zip(blog_results("a", 5), SERVICE_RESULTS[:5], strict=True) for row in pair]
    return make_serp(keyword, rows)


def audited(tmp_path, **overrides):
    """A niche whose SERPs were just re-read: fadl (published) and tafsir (written) show service pages."""
    niche = make_niche(tmp_path)
    write_scenario(niche)
    fetcher = Fetcher(niche, client_factory=lambda: FakeDfs(serps=serps(**overrides)))
    coverage_run.run_audit(niche, fetcher, today=TODAY)
    return niche, fetcher


def page_of(niche, page_id):
    return mapio.find_page(mapio.load_map(niche.paths.topical_map), page_id)


def open_ids(niche):
    return [finding["id"] for finding in coverage_decide.open_findings(niche)]


def test_the_open_findings_are_the_ones_nobody_decided(tmp_path):
    niche, _ = audited(tmp_path)
    assert open_ids(niche) == ["fadl", "tafsir"]
    assert coverage_decide.open_findings(make_niche(tmp_path / "empty")) == []


def test_keeping_a_page_the_audit_moved_puts_it_back_and_records_the_reading(tmp_path):
    niche, _ = audited(tmp_path)
    assert page_of(niche, "fadl")["status"] == "needs_rewrite"

    result = coverage_decide.keep(niche, "fadl", by="Sara", note="our guide converts", today=TODAY)

    page = page_of(niche, "fadl")
    assert result["status"] == "published" and page["status"] == "published"
    assert page["classification"]["serp_observed"] == "service_page"
    assert (page["classification"]["content_type"], page["classification"]["content_format"]) == ("blog_post", "guide")
    last = page["history"][-1]
    assert last["by"] == "Sara" and "kept" in last["note"] and "our guide converts" in last["note"]
    assert (last["from"], last["to"]) == ("needs_rewrite", "published")
    assert open_ids(niche) == ["tafsir"]


def test_a_kept_page_is_not_flagged_by_the_next_audit(tmp_path):
    niche, fetcher = audited(tmp_path)
    coverage_decide.keep(niche, "fadl", by="Sara", today=TODAY)

    audit = coverage_run.run_audit(niche, fetcher, today=LATER)

    assert page_of(niche, "fadl")["status"] == "published"
    assert "fadl" not in {item["id"] for item in audit["intent_shift"]["shifted"]}


def test_keeping_a_written_page_only_records_the_reading(tmp_path):
    niche, _ = audited(tmp_path)

    result = coverage_decide.keep(niche, "tafsir", by="Sara", today=TODAY)

    page = page_of(niche, "tafsir")
    assert result["status"] == "written" and page["status"] == "written"
    assert page["classification"]["serp_observed"] == "service_page"
    assert page["history"][-1]["by"] == "Sara" and page["history"][-1]["to"] == "written"


def test_keeping_settles_a_serp_that_stopped_being_clear(tmp_path):
    niche, fetcher = audited(tmp_path, **{FADL_KEYWORD: mixed_serp(FADL_KEYWORD)})
    assert "fadl" in open_ids(niche) and page_of(niche, "fadl")["status"] == "published"

    coverage_decide.keep(niche, "fadl", by="Sara", today=TODAY)

    assert page_of(niche, "fadl")["classification"]["serp_observed"] is None
    assert page_of(niche, "fadl")["status"] == "published" and "fadl" not in open_ids(niche)
    audit = coverage_run.run_audit(niche, fetcher, today=LATER)
    assert audit["intent_shift"]["unsettled"] == []


def test_a_finding_settled_in_a_new_brief_is_not_open_any_more(tmp_path):
    niche, _ = audited(tmp_path)
    data = mapio.load_map(niche.paths.topical_map)
    adopted = {**mapio.find_page(data, "fadl")["classification"], "content_type": "service_page",
               "content_format": None, "serp_observed": "service_page"}  # what `brief reclassify` writes
    mapio.save_map(niche.paths.topical_map, mapio.update_page(data, "fadl", {"classification": adopted}),
                   known_types=niche.known_types)
    assert open_ids(niche) == ["tafsir"]


def test_nothing_to_decide_is_said_plainly(tmp_path):
    niche, _ = audited(tmp_path)
    with pytest.raises(UserFixableError, match="Nothing to decide"):
        coverage_decide.keep(niche, "mulk-hub", by="Sara")
    coverage_decide.keep(niche, "fadl", by="Sara")
    with pytest.raises(UserFixableError, match="Nothing to decide"):
        coverage_decide.keep(niche, "fadl", by="Sara")


def test_keep_needs_a_recheck_and_a_name(tmp_path):
    bare = make_niche(tmp_path / "bare")
    write_scenario(bare)
    with pytest.raises(UserFixableError, match="--recheck-serp"):
        coverage_decide.keep(bare, "fadl", by="Sara")
    niche, _ = audited(tmp_path / "audited")
    with pytest.raises(UserFixableError, match="--by"):
        coverage_decide.keep(niche, "fadl", by="  ")


def test_a_free_audit_keeps_the_last_rechecks_findings_on_the_table(tmp_path):
    niche, _ = audited(tmp_path)

    audit = coverage_run.run_audit(niche, None, today=LATER)

    assert audit["intent_shift"]["checked"] is True and audit["intent_shift"]["checked_at"] == TODAY
    assert audit["generated_at"] == LATER and open_ids(niche) == ["fadl", "tafsir"]


def test_a_decision_shows_in_the_report(tmp_path):
    niche, _ = audited(tmp_path)
    report = niche.paths.reports / "coverage.md"
    assert "coverage keep" in report.read_text(encoding="utf-8")  # the report says how to decide

    coverage_decide.keep(niche, "fadl", by="Sara", today=TODAY)

    assert "Sara" in report.read_text(encoding="utf-8")
