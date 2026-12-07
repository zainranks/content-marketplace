import json

from briefkit import FADL, HUB_ID, PAGE_ID, TAFSIR_ID, days_ago, setup, valid_brief, write_brief
from support import blog_results, make_serp, run_cli

from contentlib import gates, onpage
from contentlib.costs import CONTENT_PARSING_USD, SERP_USD
from contentlib.mapio import find_page, load_map, save_map, update_page
from contentlib.maprows import MAP_COLUMNS
from contentlib.store import read_csv, read_json, read_jsonl, write_csv


def data_of(niche):
    return read_json(niche.paths.brief_data(PAGE_ID))


def map_page(niche):
    return find_page(load_map(niche.paths.topical_map), PAGE_ID)


def text_page_serp():
    results = [(f"https://text{n}.com/page", "سورة الملك مكتوبة كاملة") for n in range(10)]
    return make_serp(FADL, results)


# ---- brief data

def test_data_writes_the_research_file(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch)
    code, out, err = run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert code == 0 and "10 page(s) read" in out and "brief check" in out and err == ""
    data = data_of(niche)
    assert data["page_id"] == PAGE_ID and data["main_keyword"] == FADL
    assert data["secondary_keywords"] and data["search_volume"] == 5400
    assert data["classification"]["content_type"] == "blog_post"
    assert data["classification_check"]["checked"] is False
    assert data["classification_check"]["reason"] == "fresh"
    assert len(data["serp"]["results"]) == 10 and data["serp"]["paa"] and data["serp"]["related"]
    assert len(data["serp_references"]) == 10 and data["serp_references"][0]["content_type"] == "blog_post"
    assert [p["position"] for p in data["pages_read"]] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert data["length"]["pages"] == 10 and data["length"]["suggested"]["min_words"] > 0
    assert data["common_headings"][0]["pages"] == 10
    assert all(c["text"] != "اترك تعليقا" for c in data["common_headings"])
    assert any("عذاب القبر" in t["term"] for t in data["terms"])
    assert {q["source"] for q in data["questions"]} >= {"paa", "heading"}
    assert data["snippet_target"] == {"target": "paragraph", "source": "format"}
    assert data["format"]["id"] == "guide" and data["format"]["sections"][0]["id"] == "intro_answer"
    assert data["format"]["document_checks"][0] == {"type": "min_h2", "value": 4} and data["format"]["body"]
    assert [row["id"] for row in data["links"]["links_to"]] == [HUB_ID, TAFSIR_ID]
    assert {row["id"] for row in data["links"]["linked_from"]} == {HUB_ID, TAFSIR_ID}
    assert "قواعد صارمة" in data["niche_sections"] and data["generated_at"] and data["warnings"] == []


def test_data_prefers_pages_of_the_planned_type_and_records_spend(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch)
    run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert fake.count("serp") == 1 and fake.count("page") == 10
    kinds = [row["kind"] for row in read_jsonl(niche.paths.spend)]
    assert kinds.count("serp") == 1 and kinds.count("content_parsing") == 10
    run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert fake.count("serp") == 1 and fake.count("page") == 10  # everything cached


def test_unreadable_page_is_a_warning_and_a_direct_read_is_the_fallback(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch)
    del fake.pages["https://site3.com/blog/post"]
    del fake.pages["https://site4.com/blog/post"]
    html = "<html><body><h2>نزول السورة</h2><p>" + "عذاب القبر والشفاعة للمؤمن " * 30 + "</p></body></html>"
    monkeypatch.setattr(onpage, "load_page", lambda url, opener=None: html if "site3" in url else None)
    code, out, err = run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert code == 0 and "WARNING" in err and "site4.com" in err
    data = data_of(niche)
    sources = {p["position"]: p["source"] for p in data["pages_read"]}
    assert sources[3] == "direct" and 4 not in sources and len(data["pages_read"]) == 9
    assert any("site4.com" in w for w in data["warnings"])


def test_stale_classification_refetches_the_serp_and_stamps_the_map(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, classified_at=days_ago(90))
    code, out, err = run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert code == 0 and err == "" and fake.count("serp") == 1
    check = data_of(niche)["classification_check"]
    assert check["checked"] and check["reason"] == "stale" and check["changed"] is False and check["map_updated"]
    assert map_page(niche)["classification"]["classified_at"] != days_ago(90)


def test_refresh_forces_a_new_serp_even_when_the_date_is_fresh(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch)
    run_cli(capsys, niche, "brief", "data", PAGE_ID)
    run_cli(capsys, niche, "brief", "data", PAGE_ID, "--refresh")
    assert fake.count("serp") == 2
    assert data_of(niche)["classification_check"]["reason"] == "refresh"


def test_needs_rewrite_rechecks_without_buying_a_new_serp(tmp_path, capsys, monkeypatch):
    niche, fake, fetcher = setup(tmp_path, monkeypatch, status="needs_rewrite")
    fetcher.fetch_serps([FADL])  # the coverage audit just fetched it
    spent = fake.count("serp")
    code, _, _ = run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert code == 0 and fake.count("serp") == spent
    check = data_of(niche)["classification_check"]
    assert check["reason"] == "needs_rewrite" and check["checked"] and check["map_updated"]


def test_a_changed_type_warns_and_leaves_the_map_alone_until_a_human_decides(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, classified_at=days_ago(90))
    fake.serps[FADL] = text_page_serp()
    before = map_page(niche)
    code, out, err = run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert code == 0 and "WARNING" in err and "brief reclassify" in err
    assert map_page(niche) == before
    check = data_of(niche)["classification_check"]
    assert check["changed"] and check["current"]["content_type"] == "text_page"
    assert check["current"]["status"] == "clear"
    assert check["previous"]["content_type"] == "blog_post" and check["map_updated"] is False

    code, out, _ = run_cli(capsys, niche, "brief", "reclassify", PAGE_ID, "--by", "Sara", "--note", "SERP moved")
    assert code == 0 and "text_page" in out and "brief data" in out
    page = map_page(niche)
    assert page["classification"]["content_type"] == "text_page"
    assert page["history"][-1]["by"] == "Sara" and "text_page" in page["history"][-1]["note"]
    assert data_of(niche)["classification_check"]["resolved"]["by"] == "Sara"
    code, _, err = run_cli(capsys, niche, "brief", "reclassify", PAGE_ID, "--by", "Sara")
    assert code == 2 and "Nothing to apply" in err


def set_by_hand(niche):
    """Make the page's kind a hand-typed one: no confidence, no SERP reading."""
    data = load_map(niche.paths.topical_map)
    found = {**find_page(data, PAGE_ID)["classification"], "confidence": 0, "serp_observed": None}
    save_map(niche.paths.topical_map, update_page(data, PAGE_ID, {"classification": found}),
             known_types=niche.known_types)


def map_csv_row(niche):
    return next(r for r in read_csv(niche.paths.decisions / "map.csv") if r["page_id"] == PAGE_ID)


def test_reclassify_records_the_reading_and_changes_the_row_in_map_csv(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, classified_at=days_ago(90))
    row = {column: "" for column in MAP_COLUMNS} | {
        "page_id": PAGE_ID, "main_keyword": FADL, "content_type": "blog_post", "content_format": "guide",
        "intent": "informational", "decision": "keep"}
    write_csv(niche.paths.decisions / "map.csv", [row], MAP_COLUMNS)
    gates.approve(niche.paths, "map", by="K")
    fake.serps[FADL] = text_page_serp()
    run_cli(capsys, niche, "brief", "data", PAGE_ID)

    code, out, _ = run_cli(capsys, niche, "brief", "reclassify", PAGE_ID, "--by", "Sara")

    assert code == 0 and "map.csv" in out
    assert map_page(niche)["classification"]["serp_observed"] == "text_page"
    assert (map_csv_row(niche)["content_type"], map_csv_row(niche)["content_format"]) == ("text_page", "")
    assert gates.approval(niche.paths, "map") is None  # the plan changed, so a person approves it again


def test_keeping_the_planned_kind_is_a_recorded_decision_that_ends_the_warning(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, classified_at=days_ago(90))
    fake.serps[FADL] = text_page_serp()
    run_cli(capsys, niche, "brief", "data", PAGE_ID)

    code, out, _ = run_cli(capsys, niche, "brief", "keep", PAGE_ID, "--by", "Sara", "--note", "we stay a guide")

    page = map_page(niche)
    assert code == 0 and "blog_post / guide" in out
    assert (page["classification"]["content_type"], page["classification"]["content_format"]) == ("blog_post", "guide")
    assert page["classification"]["serp_observed"] == "text_page"
    assert page["history"][-1]["by"] == "Sara" and "kept" in page["history"][-1]["note"]
    assert "we stay a guide" in page["history"][-1]["note"]
    assert data_of(niche)["classification_check"]["resolved"]["by"] == "Sara"

    code, _, err = run_cli(capsys, niche, "brief", "data", PAGE_ID, "--refresh")  # the SERP still shows text pages
    assert code == 0 and "classification check" not in err
    assert data_of(niche)["classification_check"]["needs_human"] is False
    code, _, err = run_cli(capsys, niche, "brief", "keep", PAGE_ID, "--by", "Sara")
    assert code == 2 and "Nothing to decide" in err


def test_keep_also_settles_a_serp_that_stopped_being_clear(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, classified_at=days_ago(90))
    blogs = blog_results("a", 5)
    texts = [(f"https://text{n}.com/page", "سورة الملك مكتوبة كاملة") for n in range(5)]
    fake.serps[FADL] = make_serp(FADL, [row for pair in zip(blogs, texts, strict=True) for row in pair])
    run_cli(capsys, niche, "brief", "data", PAGE_ID)

    code, _, _ = run_cli(capsys, niche, "brief", "keep", PAGE_ID, "--by", "Sara")

    assert code == 0 and map_page(niche)["classification"]["serp_observed"] is None
    code, _, err = run_cli(capsys, niche, "brief", "data", PAGE_ID, "--refresh")
    assert code == 0 and "classification check" not in err  # never clear since: nothing new to decide


def test_a_kind_set_by_hand_is_set_against_the_serp_the_first_time(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch)  # the date is fresh: only the missing reading asks for a look
    set_by_hand(niche)
    fake.serps[FADL] = text_page_serp()

    code, _, err = run_cli(capsys, niche, "brief", "data", PAGE_ID)

    check = data_of(niche)["classification_check"]
    assert code == 0 and check["reason"] == "unmeasured" and check["changed"] and "WARNING" in err
    assert "brief keep" in err and "brief reclassify" in err


def test_a_hand_set_kind_the_serp_agrees_with_becomes_measured(tmp_path, capsys, monkeypatch):
    niche, _, _ = setup(tmp_path, monkeypatch)
    set_by_hand(niche)

    code, _, err = run_cli(capsys, niche, "brief", "data", PAGE_ID)

    found = map_page(niche)["classification"]
    assert code == 0 and "WARNING" not in err
    assert found["serp_observed"] == "blog_post/guide" and found["confidence"] > 0


def test_a_brief_cannot_be_approved_while_the_serp_check_waits_for_a_person(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, classified_at=days_ago(90))
    fake.serps[FADL] = text_page_serp()
    run_cli(capsys, niche, "brief", "data", PAGE_ID)
    write_brief(niche)

    code, out, _ = run_cli(capsys, niche, "brief", "check", PAGE_ID)
    assert code == 0 and "PROBLEM" in out and "brief keep" in out
    code, _, err = run_cli(capsys, niche, "approve", f"brief:{PAGE_ID}", "--by", "Sara")
    assert code == 2 and "brief keep" in err and "brief reclassify" in err

    run_cli(capsys, niche, "brief", "keep", PAGE_ID, "--by", "Sara")
    run_cli(capsys, niche, "brief", "render", PAGE_ID)
    code, _, _ = run_cli(capsys, niche, "approve", f"brief:{PAGE_ID}", "--by", "Sara")
    assert code == 0 and map_page(niche)["status"] == "briefed"


def test_an_unclear_serp_warns_and_changes_nothing(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, classified_at=days_ago(90))
    blogs = blog_results("a", 5)
    texts = [(f"https://text{n}.com/page", "سورة الملك مكتوبة كاملة") for n in range(5)]
    fake.serps[FADL] = make_serp(FADL, [row for pair in zip(blogs, texts, strict=True) for row in pair])
    before = map_page(niche)
    code, _, err = run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert code == 0 and "WARNING" in err and map_page(niche) == before
    check = data_of(niche)["classification_check"]
    assert check["needs_human"] and check["current"]["status"] != "clear"
    code, _, err = run_cli(capsys, niche, "brief", "reclassify", PAGE_ID, "--by", "Sara")
    assert code == 2


def test_data_refuses_a_page_that_is_not_ready(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, status="published")
    code, _, err = run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert code == 2 and "published" in err and fake.calls == []
    code, _, err = run_cli(capsys, niche, "brief", "data", "no-such-page")
    assert code == 2 and "not in the topical map" in err


def test_data_stops_for_cost_approval_before_any_paid_call(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch, niche_overrides={"thresholds": {"approval_request_threshold": 3}})
    code, _, err = run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert code == 3 and "--approve-cost" in err and "11 requests" in err and fake.calls == []
    assert SERP_USD > 0 and CONTENT_PARSING_USD > 0
    code, _, _ = run_cli(capsys, niche, "brief", "data", PAGE_ID, "--approve-cost")
    assert code == 0 and fake.count("page") == 10


def test_data_json_flag_prints_the_file(tmp_path, capsys, monkeypatch):
    niche, _, _ = setup(tmp_path, monkeypatch)
    code, out, _ = run_cli(capsys, niche, "brief", "data", PAGE_ID, "--json")
    assert code == 0 and json.loads(out)["page_id"] == PAGE_ID


def test_a_serp_failure_is_a_clear_error(tmp_path, capsys, monkeypatch):
    niche, fake, _ = setup(tmp_path, monkeypatch)
    fake.fail.add(FADL)
    code, _, err = run_cli(capsys, niche, "brief", "data", PAGE_ID)
    assert code == 2 and "SERP" in err and not niche.paths.brief_data(PAGE_ID).exists()


# ---- check, render and approval

def test_check_exits_zero_for_a_failing_brief_and_prints_json(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    code, out, _ = run_cli(capsys, niche, "brief", "check", PAGE_ID, "--json")
    result = json.loads(out)
    assert code == 0 and result["ok"] is False and result["problems"] and result["rendered"] is False
    write_brief(niche)
    code, out, _ = run_cli(capsys, niche, "brief", "check", PAGE_ID)
    assert code == 0 and "OK" in out and "brief render" in out


def test_check_text_lists_problems_and_warnings(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    doc = valid_brief()
    doc["audience"] = ""
    doc["cta"] = ""
    write_brief(niche, doc)
    code, out, _ = run_cli(capsys, niche, "brief", "check", PAGE_ID)
    assert code == 0 and "PROBLEM: audience" in out and "warning: cta" in out


def test_render_then_a_human_approval_moves_the_page_to_briefed(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    write_brief(niche)
    code, _, err = run_cli(capsys, niche, "approve", f"brief:{PAGE_ID}", "--by", "Sara")
    assert code == 2 and "brief render" in err
    code, out, _ = run_cli(capsys, niche, "brief", "render", PAGE_ID)
    assert code == 0 and f"{PAGE_ID}.md" in out and niche.paths.brief_md(PAGE_ID).exists()
    code, out, _ = run_cli(capsys, niche, "approve", f"brief:{PAGE_ID}", "--by", "Sara")
    assert code == 0 and map_page(niche)["status"] == "briefed"
    code, out, _ = run_cli(capsys, niche, "brief", "check", PAGE_ID)
    assert "approve" in out


def test_approving_an_invalid_brief_lists_the_problems(tmp_path, capsys):
    niche, _, _ = setup(tmp_path)
    doc = valid_brief()
    doc["information_gain"] = ""
    write_brief(niche, doc)
    code, _, err = run_cli(capsys, niche, "approve", f"brief:{PAGE_ID}", "--by", "Sara")
    assert code == 2 and "information_gain" in err and map_page(niche)["status"] == "planned"
