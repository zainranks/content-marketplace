import json

import pytest
from support import make_niche, run_cli

from contentlib import competitors, validate
from contentlib.errors import UserFixableError
from contentlib.store import write_json


def result(position: int, domain: str, content_type: str = "blog_post") -> dict:
    return {"position": position, "url": f"https://{domain}/p{position}", "domain": domain,
            "title": "t", "content_type": content_type, "content_format": "guide"}


def record(keyword: str, *results: dict) -> dict:
    return {"keyword": keyword, "results": list(results)}


def state(*records: dict) -> dict:
    return {"records": list(records)}


def test_domains_are_ranked_by_how_much_of_the_niche_serps_they_hold(tmp_path):
    niche = make_niche(tmp_path)
    found = competitors.serp_competitors(niche, state(
        record("a", result(1, "strong.com"), result(5, "weak.com")),
        record("b", result(2, "strong.com")),
        record("c", result(9, "weak.com")),
    ))
    assert [row["domain"] for row in found] == ["strong.com", "weak.com"]
    strong, weak = found
    assert (strong["keywords"], strong["score"], strong["best_position"]) == (2, 6, 1)
    assert (weak["keywords"], weak["score"], weak["best_position"]) == (2, 3, 5)
    assert strong["share"] == 0.667  # a share is stored rounded: it is read by people


def test_a_domain_counts_once_per_keyword_with_its_best_result(tmp_path):
    niche = make_niche(tmp_path)
    found = competitors.serp_competitors(niche, state(
        record("a", result(2, "twice.com"), result(8, "twice.com"))))
    assert (found[0]["keywords"], found[0]["score"], found[0]["best_position"]) == (1, 3, 2)


def test_subdomains_belong_to_their_site(tmp_path):
    niche = make_niche(tmp_path)
    found = competitors.serp_competitors(niche, state(
        record("a", result(1, "www.site.com")), record("b", result(1, "blog.site.com"))))
    assert [(row["domain"], row["keywords"]) for row in found] == [("site.com", 2)]


def test_the_niche_own_site_is_left_out_and_listed_competitors_are_marked(tmp_path):
    niche = make_niche(tmp_path, domain="mine.com", competitors=["known.com"])
    found = competitors.serp_competitors(niche, state(
        record("a", result(1, "www.mine.com"), result(2, "known.com"), result(3, "new.com"))))
    assert {row["domain"]: row["listed"] for row in found} == {"known.com": True, "new.com": False}


def test_keywords_without_a_serp_do_not_dilute_the_share(tmp_path):
    niche = make_niche(tmp_path)
    found = competitors.serp_competitors(niche, state(record("a", result(1, "x.com")), record("empty")))
    assert found[0]["share"] == 1.0


def test_the_kind_of_page_a_domain_ranks_with_is_reported(tmp_path):
    niche = make_niche(tmp_path)
    found = competitors.serp_competitors(niche, state(
        record("a", result(1, "tube.com", "video")), record("b", result(1, "tube.com", "video")),
        record("c", result(1, "tube.com", "blog_post"))))
    assert found[0]["main_type"] == "video"


def test_only_the_strongest_are_returned(tmp_path):
    niche = make_niche(tmp_path)
    many = state(record("a", *[result(i, f"d{i}.com") for i in range(1, 11)]))
    assert [row["domain"] for row in competitors.serp_competitors(niche, many, limit=3)] == [
        "d1.com", "d2.com", "d3.com"]


def test_an_empty_run_has_no_competitors(tmp_path):
    assert competitors.serp_competitors(make_niche(tmp_path), state()) == []


# ------------------------------------------------------------------ the command

def stored(niche, *records: dict) -> None:
    write_json(validate.state_path(niche), state(*records))


def test_the_command_lists_the_domains_and_says_what_to_do_with_them(tmp_path, capsys):
    niche = make_niche(tmp_path, competitors=["known.com"])
    stored(niche, record("a", result(1, "known.com"), result(2, "new.com", "video")))
    code, out, _ = run_cli(capsys, niche, "validate", "competitors")
    assert code == 0
    assert "known.com" in out and "new.com" in out and "video" in out
    assert "already in niche.md" in out and "competitors:" in out


def test_the_command_prints_json_for_agents(tmp_path, capsys):
    niche = make_niche(tmp_path)
    stored(niche, record("a", result(1, "x.com")))
    code, out, _ = run_cli(capsys, niche, "validate", "competitors", "--json", "--limit", "5")
    assert code == 0 and json.loads(out)[0]["domain"] == "x.com"


def test_the_command_needs_a_validation_run(tmp_path, capsys):
    code, _, err = run_cli(capsys, make_niche(tmp_path), "validate", "competitors")
    assert code == 2 and "validate run" in err


def test_no_run_is_a_fixable_error_for_library_callers(tmp_path):
    with pytest.raises(UserFixableError):
        competitors.from_validation(make_niche(tmp_path))
