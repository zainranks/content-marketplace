import json

from gapkit import (
    FADL_ID,
    KIDS,
    KIDS_ID,
    PILLAR_ID,
    STORY,
    STORY_CLUSTER,
    STORY_ID,
    TABARAK,
    built_niche,
    edit_gap,
)
from support import FADL, make_serp, run_cli, use_fake_dfs

from contentlib import mapio, onpage
from contentlib.store import read_text

WEAK_RESULTS = [(f"https://plain{n}.net/some-page", "عنوان") for n in range(10)]
STEPS_PAGE = (
    '<html><head><title>t</title><meta property="og:type" content="article"></head><body><h1>طريقة</h1>'
    "<h2>الخطوة 1: افتح الإعدادات</h2><h2>الخطوة 2: اختر اللغة</h2><h2>الخطوة 3: احفظ</h2></body></html>"
)


def ready(tmp_path, monkeypatch, **niche_overrides):
    """A niche with a built map; every command talks to the fake DataForSEO."""
    niche, fake, _ = built_niche(tmp_path, **niche_overrides)
    use_fake_dfs(monkeypatch, fake)
    return niche, fake


def fetched(tmp_path, capsys, monkeypatch):
    niche, fake = ready(tmp_path, monkeypatch)
    code, _, err = run_cli(capsys, niche, "gap", "fetch", "--approve-cost")
    assert code == 0, err
    return niche, fake


def test_estimate_shows_the_cost_and_buys_nothing(tmp_path, capsys, monkeypatch):
    niche, fake = ready(tmp_path, monkeypatch)

    code, out, _ = run_cli(capsys, niche, "gap", "estimate")
    assert code == 0 and "2 competitors" in out and "103 requests" in out and "--approve-cost" in out

    code, out, _ = run_cli(capsys, niche, "gap", "estimate", "--json")
    data = json.loads(out)
    assert (data["competitors"], data["requests"], data["threshold"], data["needs_approval"]) == (2, 103, 50, True)
    assert fake.calls == []


def test_fetch_stops_with_exit_3_until_the_cost_is_approved(tmp_path, capsys, monkeypatch):
    niche, fake = ready(tmp_path, monkeypatch)

    code, _, err = run_cli(capsys, niche, "gap", "fetch")

    assert code == 3 and "103 requests" in err and "--approve-cost" in err
    assert fake.calls == [] and not (niche.paths.decisions / "gap.csv").exists()


def test_fetch_says_what_was_found_and_what_comes_next(tmp_path, capsys, monkeypatch):
    niche, _ = ready(tmp_path, monkeypatch)

    code, out, _ = run_cli(capsys, niche, "gap", "fetch", "--approve-cost")

    assert code == 0 and "rival-one.com, rival-two.com" in out
    assert "6 keyword(s)" in out and "already covered: 2" in out and "brand: 1" in out
    assert "Validated 3 keywords" in out and "keep: 2" in out and "merge: 1" in out
    assert STORY in out and "content-agent gap place" in out  # the page nobody placed yet
    assert "decisions/gap.csv" in out and "reports/gap.md" in out and "suggestions" not in out
    assert "approve gap" in out and "content-agent gap promote" in out

    code, out, _ = run_cli(capsys, niche, "gap", "fetch", "--json")  # everything is cached: nothing to approve
    data = json.loads(out)
    assert code == 0 and data["keywords"] == 3 and data["unplaced"] == [STORY]
    assert data["competitors"] == ["rival-one.com", "rival-two.com"]
    assert data["found"] == {"competitor_keywords": 6, "already_covered": 2, "brand": 1, "low_volume": 0,
                             "over_cap": 0}
    assert data["files"] == {"decisions": "decisions/gap.csv", "report": "reports/gap.md",
                             "classification": "reports/gap-classification.md"}


def test_fetch_reports_a_competitor_request_that_failed(tmp_path, capsys, monkeypatch):
    niche, fake = ready(tmp_path, monkeypatch)
    fake.fail = {"rival-one.com"}

    code, out, err = run_cli(capsys, niche, "gap", "fetch", "--approve-cost")

    assert code == 0 and "ranked keywords" in err and "Validated 2 keywords" in out


def test_the_gap_gate_stays_closed_until_every_new_page_has_a_place(tmp_path, capsys, monkeypatch):
    niche, _ = fetched(tmp_path, capsys, monkeypatch)
    code, _, err = run_cli(capsys, niche, "approve", "gap", "--by", "Khaled")
    assert code == 2 and "not ready" in err and STORY in err and "pillar_id" in err

    code, out, _ = run_cli(capsys, niche, "gap", "place", STORY, "--pillar", PILLAR_ID, "--cluster", STORY_CLUSTER,
                           "--by", "agent", "--reason", "a story told in the surah")
    assert code == 0 and STORY in out and f"{PILLAR_ID} / {STORY_CLUSTER}" in out
    assert "every new page has a place" in out.lower() and "approve gap" in out

    code, out, _ = run_cli(capsys, niche, "approve", "gap", "--by", "Khaled")
    assert code == 0 and "Approved" in out


def test_place_explains_a_wrong_place_and_exits_2(tmp_path, capsys, monkeypatch):
    niche, _ = fetched(tmp_path, capsys, monkeypatch)

    code, _, err = run_cli(capsys, niche, "gap", "place", STORY, "--pillar", "nowhere", "--cluster", "stories",
                           "--by", "agent", "--reason", "a guess")
    assert code == 2 and "nowhere" in err and PILLAR_ID in err

    code, out, _ = run_cli(capsys, niche, "gap", "place", KIDS, "--pillar", PILLAR_ID, "--cluster", "kids",
                           "--by", "agent", "--reason", "pages for children")
    assert code == 0 and "1 new page(s) still without a place" in out and STORY in out


def test_promote_waits_for_the_approval_then_says_what_entered_the_map(tmp_path, capsys, monkeypatch):
    niche, _ = fetched(tmp_path, capsys, monkeypatch)
    edit_gap(niche, STORY, pillar_id=PILLAR_ID, cluster_id=STORY_CLUSTER)
    code, _, err = run_cli(capsys, niche, "gap", "promote", "--by", "Khaled")
    assert code == 5 and "approve gap" in err

    run_cli(capsys, niche, "approve", "gap", "--by", "Khaled")
    code, out, _ = run_cli(capsys, niche, "gap", "promote", "--by", "Khaled")
    assert code == 0 and "2 new page(s)" in out and KIDS_ID in out and STORY_ID in out and "proposed" in out
    assert TABARAK in out and FADL_ID in out
    assert "decisions/map.csv" in out and "approve map" in out and "content-agent map build" in out
    assert mapio.find_page(mapio.load_map(niche.paths.topical_map), KIDS_ID)["status"] == "proposed"

    code, out, _ = run_cli(capsys, niche, "gap", "promote", "--by", "Khaled", "--json")
    assert code == 0 and json.loads(out) == {"added": [], "joined": {}, "dismissed": []}
    code, out, _ = run_cli(capsys, niche, "gap", "promote", "--by", "Khaled")
    assert code == 0 and "nothing new" in out.lower()


def test_promote_says_which_keywords_will_not_be_proposed_again(tmp_path, capsys, monkeypatch):
    niche, _ = fetched(tmp_path, capsys, monkeypatch)
    edit_gap(niche, STORY, decision="not a fit")
    run_cli(capsys, niche, "approve", "gap", "--by", "Khaled")

    code, out, _ = run_cli(capsys, niche, "gap", "promote", "--by", "Khaled")

    assert code == 0 and "1 keyword(s) dismissed" in out and STORY in out


def test_the_review_commands_work_on_the_gap_run(tmp_path, capsys, monkeypatch):
    niche, fake = ready(tmp_path, monkeypatch)
    fake.serps[STORY] = make_serp(STORY, WEAK_RESULTS)
    validation_run = read_text(niche.paths.runs / "validation" / "records.json")
    code, out, _ = run_cli(capsys, niche, "gap", "fetch", "--approve-cost")
    assert code == 0 and "1 keyword(s) need a review" in out and "content-agent gap queue" in out

    code, out, _ = run_cli(capsys, niche, "gap", "queue", "--json")
    assert [item["keyword"] for item in json.loads(out)] == [STORY]
    code, out, _ = run_cli(capsys, niche, "gap", "queue")
    assert STORY in out and "content-agent gap set" in out

    code, out, _ = run_cli(capsys, niche, "gap", "set", STORY, "--type", "blog_post", "--format", "guide",
                           "--by", "agent", "--reason", "every result explains the story")
    assert code == 0 and "blog_post / guide" in out and "keep" in out
    code, out, _ = run_cli(capsys, niche, "gap", "queue", "--json")
    assert json.loads(out) == []

    code, out, _ = run_cli(capsys, niche, "gap", "groups", "--json")
    groups = {entry["head"]: entry for entry in json.loads(out)}
    assert groups[FADL]["existing_page"] is True and groups[FADL]["members"] == [
        {"keyword": TABARAK, "shared_urls": 7}]
    code, out, _ = run_cli(capsys, niche, "gap", "groups")
    assert FADL in out and "page in the map" in out and TABARAK in out

    report = niche.paths.reports / "gap.md"
    report.unlink()
    code, out, _ = run_cli(capsys, niche, "gap", "report")
    assert code == 0 and report.exists() and "reports/gap.md" in out
    assert read_text(niche.paths.runs / "validation" / "records.json") == validation_run


def test_onpage_reads_the_pages_of_unsettled_gap_keywords(tmp_path, capsys, monkeypatch):
    niche, fake = ready(tmp_path, monkeypatch)
    fake.serps[STORY] = make_serp(STORY, WEAK_RESULTS)
    monkeypatch.setattr(onpage, "load_page", lambda url: STEPS_PAGE)
    run_cli(capsys, niche, "gap", "fetch", "--approve-cost")

    code, out, _ = run_cli(capsys, niche, "gap", "onpage")

    assert code == 0 and "5 page(s)" in out and "1 keyword(s) settled" in out
    code, out, _ = run_cli(capsys, niche, "gap", "queue", "--json")
    assert json.loads(out) == []


def test_commands_that_need_a_gap_run_say_how_to_get_one(tmp_path, capsys, monkeypatch):
    niche, _ = ready(tmp_path, monkeypatch)
    for command in ("queue", "groups", "report", "onpage"):
        code, _, err = run_cli(capsys, niche, "gap", command)
        assert code == 2 and "content-agent gap fetch" in err
    code, _, err = run_cli(capsys, niche, "gap", "place", STORY, "--pillar", PILLAR_ID, "--cluster", "x",
                           "--by", "agent", "--reason", "r")
    assert code == 2 and "content-agent gap fetch" in err
