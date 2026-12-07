import pytest
from support import FakeDfs, make_niche

from contentlib import costs, ideas, validate_report
from contentlib.errors import ApprovalRequired, UserFixableError
from contentlib.fetcher import Fetcher
from contentlib.store import read_csv, write_csv

INPUT_COLUMNS = ["keyword", "type", "notes"]
SEED = "سورة الملك"


def setup(tmp_path, rows: list[dict], fake: FakeDfs | None = None):
    niche = make_niche(tmp_path, thresholds={"min_search_volume": 50})
    write_csv(niche.paths.keywords_input, rows, INPUT_COLUMNS)
    fake = fake or FakeDfs()
    return niche, Fetcher(niche, client_factory=lambda: fake), fake


def seed_rows(*keywords: str, kind: str = "main") -> list[dict]:
    return [{"keyword": keyword, "type": kind, "notes": ""} for keyword in keywords]


def suggestions(niche) -> dict[str, dict]:
    return {row["keyword"]: row for row in read_csv(niche.paths.decisions / validate_report.SUGGESTIONS_FILE)}


def test_the_seeds_are_the_main_keywords_of_the_input(tmp_path):
    niche, _, _ = setup(tmp_path, [*seed_rows("a", "b"), *seed_rows("c", kind="secondary")])
    assert ideas.seeds(niche) == ["a", "b"]
    assert ideas.seeds(niche, limit=1) == ["a"]


def test_without_main_keywords_there_is_nothing_to_grow_from(tmp_path):
    niche, _, _ = setup(tmp_path, seed_rows("c", kind="secondary"))
    with pytest.raises(UserFixableError, match="main"):
        ideas.seeds(niche)


def test_each_new_seed_costs_two_requests(tmp_path):
    niche, fetcher, _ = setup(tmp_path, seed_rows("a", "b", "c"))
    plan = ideas.estimate(niche, fetcher, ideas.seeds(niche), per_seed=40)
    assert plan.requests == 6 and plan.usd > 0


def test_the_estimate_says_how_many_seeds_are_already_cached():
    plan = costs.estimate_ideas(3, 40, total_seeds=4)
    assert plan.detail == "3 of 4 seed keyword(s) not in the cache yet, up to 40 ideas from each source"
    assert costs.estimate_ideas(2, 40).detail.startswith("2 seed keyword(s) not in the cache yet")


def test_a_run_above_the_request_limit_waits_for_the_person(tmp_path):
    niche, fetcher, fake = setup(tmp_path, seed_rows(*(f"k{n}" for n in range(26))))
    with pytest.raises(ApprovalRequired, match="52 requests"):
        ideas.run(niche, fetcher)
    assert fake.calls == []


def test_ideas_land_in_the_suggestions_for_a_person_to_accept(tmp_path):
    fake = FakeDfs()
    fake.related = {SEED: [{"keyword": "تفسير سورة الملك", "search_volume": 900},
                           {"keyword": "كلمة نادرة", "search_volume": 10},
                           {"keyword": "سورة الملك", "search_volume": 9000}]}
    fake.suggested = {SEED: [{"keyword": "سورة الملك مكتوبة", "search_volume": 2400},
                             {"keyword": "تفسير سورة الملك", "search_volume": 900}]}
    niche, fetcher, _ = setup(tmp_path, seed_rows(SEED), fake)

    summary = ideas.run(niche, fetcher)

    rows = suggestions(niche)
    assert set(rows) == {"تفسير سورة الملك", "سورة الملك مكتوبة"}  # below the volume floor or already a keyword: out
    assert rows["تفسير سورة الملك"]["source"] == "labs_related+labs_suggestions"
    assert rows["تفسير سورة الملك"]["search_volume"] == "900"
    assert rows["سورة الملك مكتوبة"]["from_keywords"] == SEED
    assert summary == {"seeds": 1, "ideas": 2, "file": "decisions/suggestions.csv"}


def test_a_validation_run_keeps_the_ideas_and_the_persons_answers(tmp_path):
    fake = FakeDfs()
    fake.suggested = {SEED: [{"keyword": "سورة الملك مكتوبة", "search_volume": 2400}]}
    niche, fetcher, _ = setup(tmp_path, seed_rows(SEED), fake)
    ideas.run(niche, fetcher)
    path = niche.paths.decisions / validate_report.SUGGESTIONS_FILE
    answered = [{**row, "decision": "new"} for row in read_csv(path)]
    write_csv(path, answered, validate_report.SUGGESTION_COLUMNS)

    validate_report.refresh_suggestions(niche, [])

    assert suggestions(niche)["سورة الملك مكتوبة"]["decision"] == "new"
    ideas.run(niche, fetcher)
    assert (fake.count("related"), fake.count("suggestions")) == (1, 1)  # cached: bought once
