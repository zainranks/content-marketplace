from covkit import (
    FADL_KEYWORD,
    HUB_KEYWORD,
    SERVICE_RESULTS,
    TAFSIR_KEYWORD,
    TODAY,
    draft_text,
    write_draft,
    write_scenario,
)
from support import FakeDfs, Fetcher, blog_results, make_niche, make_serp

from contentlib import applied, coverage_decide, coverage_run, gates, mapio, review, status
from contentlib.store import write_csv, write_json, write_text


def actions(niche) -> list[str]:
    return [item["action"] for item in status.build_status(niche, today=TODAY)["next"]]


def touch_validation(niche, approved=False):
    write_json(niche.paths.runs / "validation" / "records.json", {"records": []})
    write_csv(niche.paths.decisions / "validation.csv", [{"keyword": "k"}], ["keyword"])
    if approved:
        gates.approve(niche.paths, "validation", by="K")


def touch_map_csv(niche, approved=False):
    """What `map draft` leaves behind (and, with approved=True, a person's approval of it)."""
    write_csv(niche.paths.decisions / "map.csv", [{"page_id": "p"}], ["page_id"])
    applied.record(niche, "map_draft")
    if approved:
        gates.approve(niche.paths, "map", by="K")


def test_an_empty_niche_starts_with_keywords(tmp_path):
    niche = make_niche(tmp_path)
    found = status.build_status(niche, today=TODAY)
    assert found["next"][0]["action"] == "add_keywords" and "keywords-input.csv" in found["next"][0]["command"]
    assert found["pages"] == {"total": 0, "by_status": {}} and found["niche"] == "quran"
    assert found["calibration"] == {"done": False, "passed": False, "agreement": None}
    assert found["spend"]["total_calls"] == 0 and found["briefs_waiting_approval"] == []


def test_keywords_without_a_validation_run_point_to_estimate_then_run(tmp_path):
    niche = make_niche(tmp_path)
    write_csv(niche.paths.keywords_input, [{"keyword": "k", "type": "main", "notes": ""}], ["keyword", "type", "notes"])
    items = status.build_status(niche, today=TODAY)["next"]
    assert [i["action"] for i in items] == ["validate_estimate", "validate_run"]
    assert items[0]["command"] == "content-agent validate estimate"
    assert all(i["why"] for i in items)


def test_validation_waits_for_a_human_and_calibration_is_only_advice(tmp_path):
    niche = make_niche(tmp_path)
    write_csv(niche.paths.keywords_input, [{"keyword": "k", "type": "main", "notes": ""}], ["keyword", "type", "notes"])
    touch_validation(niche)
    assert actions(niche) == ["approve_validation", "calibrate_init"]
    write_text(niche.paths.decisions / "calibration.csv", "keyword\n")
    assert actions(niche) == ["approve_validation", "calibrate_score"]
    touch_validation(niche, approved=True)
    write_json(niche.paths.runs / "calibration" / "result.json", {"passed": True, "overall_agreement": 0.94})
    assert actions(niche) == ["map_draft"]
    assert status.build_status(niche, today=TODAY)["calibration"] == {"done": True, "passed": True, "agreement": 0.94}


def test_map_steps_in_order(tmp_path):
    niche = make_niche(tmp_path)
    write_csv(niche.paths.keywords_input, [{"keyword": "k", "type": "main", "notes": ""}], ["keyword", "type", "notes"])
    touch_validation(niche, approved=True)
    write_json(niche.paths.runs / "calibration" / "result.json", {"passed": True, "overall_agreement": 1.0})
    touch_map_csv(niche)
    assert actions(niche) == ["approve_map"]
    touch_map_csv(niche, approved=True)
    assert actions(niche) == ["map_build"]


def test_gates_are_reported_with_who_and_when(tmp_path):
    niche = make_niche(tmp_path)
    touch_validation(niche, approved=True)
    found = status.build_status(niche, today=TODAY)["gates"]
    assert found["validation"]["approved"] is True and found["validation"]["by"] == "K"
    assert found["map"] == {"exists": False, "approved": False, "by": None, "at": None}


def pipeline_niche(tmp_path):
    niche = make_niche(tmp_path)
    write_csv(niche.paths.keywords_input, [{"keyword": "k", "type": "main", "notes": ""}], ["keyword", "type", "notes"])
    touch_validation(niche, approved=True)
    touch_map_csv(niche, approved=True)
    write_json(niche.paths.runs / "calibration" / "result.json", {"passed": True, "overall_agreement": 1.0})
    write_scenario(niche)
    return niche


def test_pipeline_actions_for_each_page_state(tmp_path):
    niche = pipeline_niche(tmp_path)
    found = status.build_status(niche, today=TODAY)
    assert found["pages"]["total"] == 7 and found["pages"]["by_status"]["published"] == 2
    names = [i["action"] for i in found["next"]]
    assert names == ["brief_data", "export_page", "gap_estimate", "gap_fetch", "map_build", "coverage_audit"]
    by_name = {i["action"]: i for i in found["next"]}
    assert by_name["brief_data"]["command"] == "content-agent brief data sleep"
    assert by_name["export_page"]["command"] == "content-agent export tafsir"


def test_brief_waiting_for_approval_is_listed_and_replaces_the_brief_step(tmp_path):
    niche = pipeline_niche(tmp_path)
    write_json(niche.paths.brief_json("sleep"), {"page_id": "sleep"})
    found = status.build_status(niche, today=TODAY)
    assert found["briefs_waiting_approval"] == ["sleep"]
    first = found["next"][0]
    assert first["action"] == "approve_brief" and "approve brief:sleep" in first["command"]
    assert [i["action"] for i in found["next"]].count("brief_data") == 1  # text-page is next
    assert any(i["command"] == "content-agent brief data text-page" for i in found["next"])
    gates.approve(niche.paths, "brief:sleep", by="K")
    assert status.build_status(niche, today=TODAY)["briefs_waiting_approval"] == []


def test_briefed_pages_need_a_draft_then_a_review(tmp_path):
    niche = pipeline_niche(tmp_path)
    data = mapio.load_map(niche.paths.topical_map)
    data = mapio.set_status(data, "sleep", "briefed", by="K")
    mapio.save_map(niche.paths.topical_map, data)
    write_json(niche.paths.brief_json("sleep"), {"page_id": "sleep"})
    gates.approve(niche.paths, "brief:sleep", by="K")
    assert "write_draft" in actions(niche)
    write_draft(niche, "sleep", ["mulk-hub"])
    items = status.build_status(niche, today=TODAY)["next"]
    assert any(i["action"] == "review_run" and i["command"] == "content-agent review run sleep" for i in items)
    assert "write_draft" not in [i["action"] for i in items]


def test_gap_and_coverage_age_out(tmp_path):
    niche = pipeline_niche(tmp_path)
    write_json(niche.paths.runs / "gap" / "records.json", {"generated_at": "2026-12-01"})
    write_json(niche.paths.runs / "coverage" / "audit.json", {"generated_at": "2026-12-01"})
    assert "gap_fetch" not in actions(niche) and "coverage_audit" not in actions(niche)
    write_json(niche.paths.runs / "gap" / "records.json", {"generated_at": "2026-09-01"})
    write_json(niche.paths.runs / "coverage" / "audit.json", {"generated_at": "2026-09-01"})
    found = status.build_status(niche, today=TODAY)["next"]
    gap = next(i for i in found if i["action"] == "gap_fetch")
    assert "monthly" in gap["why"] and "coverage_audit" in [i["action"] for i in found]


def touch_gap(niche, approved=False, generated_at="2026-12-01"):
    write_json(niche.paths.runs / "gap" / "records.json", {"generated_at": generated_at})
    write_json(niche.paths.runs / "coverage" / "audit.json", {"generated_at": "2026-12-01"})
    write_csv(niche.paths.decisions / "gap.csv", [{"keyword": "g"}], ["keyword"])
    if approved:
        gates.approve(niche.paths, "gap", by="K")


def test_gap_run_waits_for_a_human_even_when_it_is_old(tmp_path):
    niche = pipeline_niche(tmp_path)
    touch_gap(niche, generated_at="2026-09-01")
    names = actions(niche)
    assert "approve_gap" in names and "gap_fetch" not in names and "gap_estimate" not in names


def test_new_gap_pages_without_a_place_are_placed_before_the_approval(tmp_path):
    niche = pipeline_niche(tmp_path)
    touch_gap(niche)
    columns = ["keyword", "decision", "pillar_id", "cluster_id"]
    write_csv(niche.paths.decisions / "gap.csv",
              [{"keyword": "كلمة جديدة", "decision": "separate page", "pillar_id": "", "cluster_id": ""}], columns)
    items = status.build_status(niche, today=TODAY)["next"]
    place = next(i for i in items if i["action"] == "gap_place")
    assert place["command"].startswith("content-agent gap place") and "كلمة جديدة" in place["why"]
    assert "approve_gap" not in [i["action"] for i in items]
    write_csv(niche.paths.decisions / "gap.csv",
              [{"keyword": "كلمة جديدة", "decision": "separate page", "pillar_id": "mulk", "cluster_id": "mulk-c1"}],
              columns)
    names = actions(niche)
    assert "approve_gap" in names and "gap_place" not in names


def test_approved_gap_is_applied_with_gap_promote(tmp_path):
    niche = pipeline_niche(tmp_path)
    touch_gap(niche, approved=True)
    item = next(i for i in status.build_status(niche, today=TODAY)["next"] if i["action"] == "gap_promote")
    assert item["command"] == 'content-agent gap promote --by "<name>"'
    applied.record(niche, "gap_promote")  # what `gap promote` does when it finishes
    assert "gap_promote" not in actions(niche)
    write_csv(niche.paths.decisions / "gap.csv", [{"keyword": "another"}], ["keyword"])
    gates.approve(niche.paths, "gap", by="K")
    assert "gap_promote" in actions(niche)  # approved again with other content: not applied yet


def test_proposed_pages_wait_for_the_map_approval_then_a_build(tmp_path):
    niche = pipeline_niche(tmp_path)
    touch_gap(niche)
    write_csv(niche.paths.decisions / "map.csv", [{"page_id": "changed"}], ["page_id"])  # reopens the map gate
    item = next(i for i in status.build_status(niche, today=TODAY)["next"] if i["action"] == "approve_map")
    assert "proposed" in item["why"]
    gates.approve(niche.paths, "map", by="K")
    assert "map_build" in actions(niche) and "approve_map" not in actions(niche)


def test_status_is_deterministic(tmp_path):
    niche = pipeline_niche(tmp_path)
    assert status.build_status(niche, today=TODAY) == status.build_status(niche, today=TODAY)



def item_of(niche, action):
    return next((i for i in status.build_status(niche, today=TODAY)["next"] if i["action"] == action), None)


def no_proposed_pages(niche):
    data = mapio.load_map(niche.paths.topical_map)
    for page_id in ("yasin-hub", "yasin-fadl"):
        data = mapio.set_status(data, page_id, "planned", by="K")
    mapio.save_map(niche.paths.topical_map, data)


def test_a_map_file_changed_after_the_build_waits_for_its_approval_then_a_build(tmp_path):
    niche = pipeline_niche(tmp_path)
    no_proposed_pages(niche)
    applied.record(niche, "map_build")
    assert "map_build" not in actions(niche) and "approve_map" not in actions(niche)

    write_csv(niche.paths.decisions / "map.csv", [{"page_id": "changed"}], ["page_id"])  # e.g. `brief reclassify`

    assert "changed" in item_of(niche, "approve_map")["why"] and "map_build" not in actions(niche)
    gates.approve(niche.paths, "map", by="K")
    assert item_of(niche, "map_build") is not None and "approve_map" not in actions(niche)
    applied.record(niche, "map_build")
    assert "map_build" not in actions(niche)


def test_a_new_validation_approval_asks_for_a_new_map_draft(tmp_path):
    niche = pipeline_niche(tmp_path)
    assert "map_draft" not in actions(niche)

    write_csv(niche.paths.decisions / "validation.csv", [{"keyword": "k"}, {"keyword": "new"}], ["keyword"])
    assert "map_draft" not in actions(niche)  # not approved yet: the approval comes first
    gates.approve(niche.paths, "validation", by="K")

    found = item_of(niche, "map_draft")
    assert found["command"] == "content-agent map draft" and "validation" in found["why"]
    assert "map_build" not in actions(niche) and "approve_map" not in actions(niche)  # one step at a time


def approved_brief(niche, page_id):
    write_json(niche.paths.brief_json(page_id), {"page_id": page_id})
    gates.approve(niche.paths, f"brief:{page_id}", by="K")


def test_a_page_that_needs_a_rewrite_gets_its_old_brief_refreshed(tmp_path):
    niche = pipeline_niche(tmp_path)
    approved_brief(niche, "text-page")  # the brief it was written from, approved long ago
    found = item_of(niche, "rewrite_brief")
    assert found["command"] == "content-agent brief data text-page --refresh"
    assert "needs_rewrite" in found["why"] and "approve" in found["why"]


def briefed_with_draft(tmp_path):
    niche = pipeline_niche(tmp_path)
    data = mapio.set_status(mapio.load_map(niche.paths.topical_map), "sleep", "briefed", by="K")
    mapio.save_map(niche.paths.topical_map, data)
    approved_brief(niche, "sleep")
    write_draft(niche, "sleep", ["mulk-hub"])
    return niche, review.draft_digest(draft_text("sleep", ["mulk-hub"]))


def write_review(niche, digest, verdict, round_number=1):
    write_json(niche.paths.review_json("sleep"), {"page_id": "sleep", "round": round_number, "draft_sha256": digest,
                                                  "verdict": verdict, "history": []})


def test_a_review_waiting_for_judgments_points_to_the_reviewer_then_finalize(tmp_path):
    niche, digest = briefed_with_draft(tmp_path)
    write_review(niche, digest, "pending")
    found = item_of(niche, "review_finalize")
    assert found["command"] == "content-agent review finalize sleep" and "judgments" in found["why"]
    assert "content-reviewer" in found["why"] and "fact-checker" in found["why"]
    assert "reviews/sleep.factcheck.json" in found["why"]
    assert "review_run" not in actions(niche)


def test_a_failed_round_goes_back_to_the_writer_and_a_changed_draft_is_reviewed_again(tmp_path):
    niche, digest = briefed_with_draft(tmp_path)
    write_review(niche, digest, "revise", round_number=2)
    found = item_of(niche, "revise_draft")
    assert "reviews/sleep.review.md" in found["command"] and "round 2" in found["why"]
    assert "review_run" not in actions(niche)

    write_draft(niche, "sleep", ["mulk-hub"], body="نص جديد بعد التعديل.")

    assert item_of(niche, "review_run") is not None and "revise_draft" not in actions(niche)


def test_an_escalated_review_waits_for_a_person(tmp_path):
    niche, digest = briefed_with_draft(tmp_path)
    write_review(niche, digest, "escalate", round_number=3)
    found = item_of(niche, "review_escalated")
    assert "human step" in found["why"] and "reviews/sleep.review.md" in found["command"]
    assert "review_run" not in actions(niche) and "revise_draft" not in actions(niche)


def rechecked(niche):
    serps = {HUB_KEYWORD: make_serp(HUB_KEYWORD, blog_results("hub")),
             FADL_KEYWORD: make_serp(FADL_KEYWORD, SERVICE_RESULTS),
             TAFSIR_KEYWORD: make_serp(TAFSIR_KEYWORD, SERVICE_RESULTS)}
    coverage_run.run_audit(niche, Fetcher(niche, client_factory=lambda: FakeDfs(serps=serps)), today=TODAY)


def test_open_serp_findings_wait_for_a_person(tmp_path):
    niche = pipeline_niche(tmp_path)
    rechecked(niche)  # fadl (published) moved to needs_rewrite, tafsir (written) reported
    found = item_of(niche, "serp_findings")
    assert "coverage keep" in found["command"] and "fadl" in found["why"] and "tafsir" in found["why"]
    assert "human step" in found["why"]

    coverage_decide.keep(niche, "fadl", by="Sara", today=TODAY)
    coverage_decide.keep(niche, "tafsir", by="Sara", today=TODAY)

    assert "serp_findings" not in actions(niche)


def test_a_rewrite_the_audit_asked_for_names_the_way_to_keep_the_page(tmp_path):
    niche = pipeline_niche(tmp_path)
    approved_brief(niche, "fadl")
    rechecked(niche)
    rewrite = next(i for i in status.build_status(niche, today=TODAY)["next"]
                   if i["action"] == "rewrite_brief" and "fadl" in i["command"])
    assert "coverage keep fadl" in rewrite["why"]


def test_old_serp_readings_of_live_pages_ask_for_a_paid_recheck(tmp_path):
    niche = pipeline_niche(tmp_path)
    assert "coverage_recheck" not in actions(niche)  # every live page was read yesterday
    data = mapio.load_map(niche.paths.topical_map)
    old = {**mapio.find_page(data, "fadl")["classification"], "classified_at": "2026-06-01"}
    mapio.save_map(niche.paths.topical_map, mapio.update_page(data, "fadl", {"classification": old}))

    found = item_of(niche, "coverage_recheck")

    assert found["command"] == "content-agent coverage audit --recheck-serp" and "paid" in found["why"]
    assert "1 live page" in found["why"]
