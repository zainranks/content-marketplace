import pytest
from support import FADL, MP3, SLEEP, TAFSIR, TEXT, blog_results, make_niche, make_serp, plan_setup, weak_example

from contentlib import validate
from contentlib.errors import ApprovalRequired, UserFixableError
from contentlib.store import read_csv, read_json, read_text, write_csv
from contentlib.validate_report import Target

setup = plan_setup


def by_keyword(state):
    return {record["keyword"]: record for record in state["records"]}


def test_the_plan_example_ends_with_the_plan_decisions(tmp_path):
    niche, fake, fetcher = setup(tmp_path)
    records = by_keyword(validate.run(niche, fetcher))

    assert {k: r["suggested_decision"] for k, r in records.items()} == {
        FADL: "keep",
        SLEEP: f"merge → {FADL}",
        TEXT: "different page type",
        TAFSIR: "separate page",
        MP3: "not a fit",
    }
    fadl = records[FADL]
    assert fadl["search_volume"] == 5400 and fadl["keyword_difficulty"] == 12
    assert fadl["classification"]["content_type"] == "blog_post"
    assert fadl["classification"]["status"] == "clear"
    assert fadl["classification"]["classified_at"] == fetcher.serp_entry(FADL)["fetched_at"][:10]
    assert fadl["group"] == FADL and records[SLEEP]["group"] == FADL
    assert records[SLEEP]["shared_urls_with_head"] == 7
    assert records[TEXT]["classification"]["content_type"] == "text_page" and records[TEXT]["fit"] is True
    assert records[MP3]["classification"]["content_type"] == "video" and records[MP3]["fit"] is False
    assert len(fadl["results"]) == 10 and fadl["results"][0]["signals"]
    assert fadl["paa"] == ["ما فضل سورة الملك؟", TAFSIR]


def test_run_writes_the_decision_file_the_reports_and_the_state(tmp_path):
    niche, _, fetcher = setup(tmp_path)
    validate.run(niche, fetcher)

    rows = {row["keyword"]: row for row in read_csv(niche.paths.decisions / "validation.csv")}
    assert rows[FADL]["decision"] == "keep" and rows[FADL]["content_type"] == "blog_post"
    assert rows[SLEEP]["decision"] == f"merge → {FADL}" and rows[SLEEP]["shared_urls_with_head"] == "7"
    assert rows[TEXT]["search_volume"] == "9900"
    assert read_json(niche.paths.runs / "validation" / "records.json")["records"]
    report = read_text(niche.paths.reports / "validation.md")
    assert FADL in report and "not a fit" in report and "merge" in report
    reasons = read_text(niche.paths.reports / "classification.md")
    assert "site1.com" in reasons and "blog/article URL" in reasons


def test_paa_and_related_become_suggestions_unless_already_in_the_input(tmp_path):
    niche, _, fetcher = setup(tmp_path)
    validate.run(niche, fetcher)
    suggestions = {row["keyword"]: row for row in read_csv(niche.paths.decisions / "suggestions.csv")}
    assert set(suggestions) == {"ما فضل سورة الملك؟", "سورة الملك للأطفال"}
    assert suggestions["ما فضل سورة الملك؟"]["source"] == "paa"
    assert suggestions["سورة الملك للأطفال"]["from_keywords"] == FADL
    assert suggestions["سورة الملك للأطفال"]["decision"] == ""


def test_low_volume_wrong_intent_and_mixed_serps(tmp_path):
    homes = [(f"https://brand{n}.com/", "Brand") for n in range(10)]
    mixed = blog_results("m", 3) + [(f"https://agency{n}.com/services/x", "خدمة") for n in range(4)] + [
        (f"https://www.youtube.com/watch?v={n}", "فيديو") for n in range(3)]
    rows = [{"keyword": k, "type": "main", "notes": ""} for k in ("قليلة", "موقع", "مختلطة")]
    serps = {"قليلة": make_serp("قليلة", blog_results("low")), "موقع": make_serp("موقع", homes),
             "مختلطة": make_serp("مختلطة", mixed)}
    overview = {k: {"search_volume": v, "keyword_difficulty": 5, "intent": None}
                for k, v in (("قليلة", 0), ("موقع", 900), ("مختلطة", 900))}
    niche, _, fetcher = setup(tmp_path, rows, serps, overview)
    records = by_keyword(validate.run(niche, fetcher))

    assert records["قليلة"]["suggested_decision"] == "drop (no volume)"
    assert records["موقع"]["suggested_decision"] == "drop (wrong intent)"
    assert records["مختلطة"]["suggested_decision"] == "mixed → ✋"
    assert records["مختلطة"]["classification"]["status"] == "mixed_two"
    rows = {row["keyword"]: row for row in read_csv(niche.paths.decisions / "validation.csv")}
    assert rows["مختلطة"]["decision"] == "" and rows["مختلطة"]["suggested_decision"] == "mixed → ✋"
    assert [item["keyword"] for item in validate.review_queue(validate.load_state(niche))] == ["مختلطة"]


def test_a_rerun_keeps_what_the_human_wrote_and_refreshes_the_rest(tmp_path):
    niche, _, fetcher = setup(tmp_path)
    validate.run(niche, fetcher)
    path = niche.paths.decisions / "validation.csv"
    rows = read_csv(path)
    for row in rows:
        if row["keyword"] == TAFSIR:
            row.update(decision=f"merge → {FADL}", reviewer_notes="نفس المقال")
        if row["keyword"] == MP3:
            row.update(final_type="blog_post", final_format="guide")
    write_csv(path, rows, list(rows[0]))

    validate.run(niche, fetcher)

    rows = {row["keyword"]: row for row in read_csv(path)}
    assert rows[TAFSIR]["decision"] == f"merge → {FADL}" and rows[TAFSIR]["reviewer_notes"] == "نفس المقال"
    assert rows[TAFSIR]["suggested_decision"] == "separate page"
    assert rows[MP3]["final_type"] == "blog_post" and rows[MP3]["decision"] == "not a fit"
    assert rows[FADL]["decision"] == "keep"


def test_a_big_run_waits_for_cost_approval(tmp_path):
    niche, fake, fetcher = setup(tmp_path, thresholds={"approval_request_threshold": 3})
    with pytest.raises(ApprovalRequired, match="7 requests"):
        validate.run(niche, fetcher)
    assert fake.calls == []
    assert len(validate.run(niche, fetcher, approve_cost=True)["records"]) == 5


def test_limit_and_fetch_errors(tmp_path):
    niche, fake, fetcher = setup(tmp_path)
    fake.fail = {TAFSIR}
    state = validate.run(niche, fetcher)
    tafsir = by_keyword(state)[TAFSIR]
    assert tafsir["classification"]["status"] == "no_serp"
    assert any("fetch_error" in flag for flag in tafsir["flags"])
    assert tafsir["suggested_decision"] == ""
    assert state["errors"] == {TAFSIR: "40501: Invalid Field"}
    assert len(validate.run(niche, fetcher, limit=2)["records"]) == 2


def test_weak_evidence_goes_to_the_review_queue(tmp_path):
    niche, _, fetcher = setup(tmp_path, *weak_example())
    state = validate.run(niche, fetcher)
    assert by_keyword(state)["كلمة"]["classification"]["status"] == "uncertain"
    queue = validate.review_queue(state)
    assert queue[0]["keyword"] == "كلمة" and len(queue[0]["results"]) == 10


def test_an_override_settles_an_uncertain_keyword_and_the_files_follow(tmp_path):
    niche, fake, fetcher = setup(tmp_path, *weak_example())
    validate.run(niche, fetcher)
    calls = len(fake.calls)

    state = validate.set_override(niche, "كلمة", "blog_post", "how_to", None, by="agent",
                                  reason="the pages are step-by-step tutorials")

    found = by_keyword(state)["كلمة"]["classification"]
    assert (found["content_type"], found["content_format"], found["status"], found["source"]) == (
        "blog_post", "how_to", "clear", "agent")
    assert any("step-by-step" in reason for reason in found["reasons"])
    assert by_keyword(state)["كلمة"]["suggested_decision"] == "keep"
    assert read_csv(niche.paths.decisions / "validation.csv")[0]["content_format"] == "how_to"
    assert len(fake.calls) == calls  # nothing was fetched again
    assert validate.review_queue(state) == []
    with pytest.raises(UserFixableError, match="podcast"):
        validate.set_override(niche, "كلمة", "podcast", None, None, by="agent", reason="x")
    with pytest.raises(UserFixableError, match="not in the last run"):
        validate.set_override(niche, "كلمة مش موجودة", "blog_post", None, None, by="agent", reason="x")


def gap_records(niche, fetcher, keywords):
    entries, _ = fetcher.fetch_serps(keywords)
    return [validate.build_record(niche, validate.InputKeyword(k, "gap"), {"search_volume": 900}, entries[k], None)
            for k in keywords]


def existing_page(record, keyword=FADL):
    """An anchor: a page that is already in the map, with the top 10 of its main keyword."""
    found = record["classification"]
    return {"keyword": keyword, "search_volume": 5400, "content_type": found["content_type"],
            "content_format": found["content_format"], "urls": [url for url, _ in blog_results("site")]}


def test_a_keyword_that_shares_the_serp_of_an_existing_page_is_merged_into_that_page(tmp_path):
    niche, _, fetcher = setup(tmp_path)
    records = gap_records(niche, fetcher, [SLEEP, TAFSIR])
    alone = {r["keyword"]: r for r in validate.finalize(niche, records, {})}
    assert alone[SLEEP]["suggested_decision"] == "keep"

    placed = {r["keyword"]: r for r in validate.finalize(niche, records, {}, [existing_page(records[0])])}

    assert placed[SLEEP]["suggested_decision"] == f"merge → {FADL}"
    assert placed[SLEEP]["group"] == FADL and placed[SLEEP]["shared_urls_with_head"] == 7
    assert placed[TAFSIR]["suggested_decision"] == "keep" and placed[TAFSIR]["group"] == TAFSIR
    assert [r["keyword"] for r in placed.values()] == [SLEEP, TAFSIR]  # an anchor never becomes a row


def test_an_existing_page_of_another_type_is_only_reported_as_the_nearest(tmp_path):
    niche, _, fetcher = setup(tmp_path)
    records = gap_records(niche, fetcher, [SLEEP])
    other_type = {**existing_page(records[0]), "content_type": "text_page", "content_format": None}

    placed = validate.finalize(niche, records, {}, [other_type])[0]

    assert placed["suggested_decision"] == "keep" and placed["group"] == SLEEP
    assert placed["nearest"] == {"keyword": FADL, "shared_urls": 7}


def test_extra_columns_follow_the_record_and_keep_what_a_human_changed(tmp_path):
    niche, _, fetcher = setup(tmp_path)
    target = Target("gap", "عنوان", "gap.md", "gap-classification.md", suggestions=False,
                    extra_columns=("competitors", "pillar_id"), editable_extra=("pillar_id",))
    record = {**gap_records(niche, fetcher, [TAFSIR])[0], "extra": {"competitors": "rival-one.com", "pillar_id": "a"}}
    state = {"generated_at": "2026-12-04T10:00:00", "location_code": 2818, "language_code": "ar",
             "device": "mobile", "records": validate.finalize(niche, [record], {})}
    path = niche.paths.decisions / "gap.csv"

    validate.save_state(niche, target, state)
    row = read_csv(path)[0]
    assert (row["competitors"], row["pillar_id"], row["decision"]) == ("rival-one.com", "a", "keep")
    assert "rival-one.com" in read_text(niche.paths.reports / "gap.md")

    write_csv(path, [{**row, "competitors": "edited", "pillar_id": "b"}], list(row))
    validate.save_state(niche, target, state)

    row = read_csv(path)[0]
    assert row["pillar_id"] == "b"  # where the page goes is the human's call
    assert row["competitors"] == "rival-one.com"  # what the script measured is refreshed
    assert not (niche.paths.decisions / "suggestions.csv").exists()


def test_inputs_are_checked_before_anything_is_spent(tmp_path):
    niche = make_niche(tmp_path)
    with pytest.raises(UserFixableError, match="keywords-input.csv"):
        validate.read_inputs(niche)
    write_csv(niche.paths.keywords_input, [{"word": "x"}], ["word"])
    with pytest.raises(UserFixableError, match="keyword"):
        validate.read_inputs(niche)
    write_csv(niche.paths.keywords_input, [{"keyword": "x", "type": "primary", "notes": ""}],
              ["keyword", "type", "notes"])
    with pytest.raises(UserFixableError, match="primary"):
        validate.read_inputs(niche)
    rows = [{"keyword": " فضل  سورة الملك ", "type": "", "notes": "a"},
            {"keyword": "فضل سورة الملك", "type": "secondary", "notes": "b"},
            {"keyword": "", "type": "main", "notes": ""}]
    write_csv(niche.paths.keywords_input, rows, ["keyword", "type", "notes"])
    inputs = validate.read_inputs(niche)
    assert [(i.keyword, i.input_type) for i in inputs] == [("فضل سورة الملك", "main")]


def test_accepted_suggestions_join_the_input_file(tmp_path):
    niche, _, fetcher = setup(tmp_path)
    validate.run(niche, fetcher)
    path = niche.paths.decisions / "suggestions.csv"
    rows = read_csv(path)
    rows[0]["decision"] = "new"
    write_csv(path, rows, list(rows[0]))

    added = validate.promote_suggestions(niche)

    assert added == [rows[0]["keyword"]]
    inputs = read_csv(niche.paths.keywords_input)
    assert inputs[-1]["keyword"] == rows[0]["keyword"] and inputs[-1]["type"] == "secondary"
    assert "paa" in inputs[-1]["notes"] or "related" in inputs[-1]["notes"]
    assert validate.promote_suggestions(niche) == []


def test_a_refreshed_run_retries_the_volumes_that_were_unknown(tmp_path):
    niche, fake, fetcher = plan_setup(tmp_path, overview={})
    validate.run(niche, fetcher, approve_cost=True)
    assert all(record["search_volume"] is None for record in validate.load_state(niche)["records"])
    fake.ads = {FADL: 5400}
    validate.run(niche, fetcher, approve_cost=True, refresh=True)
    assert by_keyword(validate.load_state(niche))[FADL]["search_volume"] == 5400


def test_the_snippet_owner_and_text_go_from_the_serp_through_the_record_to_the_brief_data(tmp_path):
    from contentlib import briefdata
    niche, _, _ = setup(tmp_path)
    snippet = {"type": "featured_snippet", "rank_absolute": 1, "url": "https://www.mawdoo3.com/a",
               "domain": "www.mawdoo3.com", "title": "t", "description": "سورة الملك تشفع لصاحبها"}
    entry = {"result": make_serp(FADL, blog_results("site"), [snippet, {"type": "ai_overview"}]),
             "fetched_at": "2026-12-01T00:00:00+00:00"}
    record = validate.build_record(niche, validate.InputKeyword(FADL, "gap"), {}, entry, None)
    facts = briefdata._serp_section(record)["snippet"]
    assert facts == {"owner": "mawdoo3.com", "shape": "paragraph", "text": "سورة الملك تشفع لصاحبها",
                     "ai_overview": True}
