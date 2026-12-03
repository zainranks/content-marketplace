import pytest

from contentlib import gates, maprows
from contentlib.errors import UserFixableError
from contentlib.niche import load_niche
from contentlib.store import write_csv

NICHE_MD = """---
name: demo
domain: example.com
language_code: ar
location_code: 2818
supported_types: [blog_post, hub, text_page]
custom_types:
  - id: text_page
    label: صفحة نص
    intent: informational
---
# Niche
"""


@pytest.fixture
def niche(tmp_path):
    (tmp_path / "niche.md").write_text(NICHE_MD, encoding="utf-8")
    return load_niche(tmp_path)


def mrow(**cells):
    base = {
        "page_id": "a", "main_keyword": "a", "secondary_keywords": "", "search_volume": "100",
        "keyword_difficulty": "10", "content_type": "blog_post", "content_format": "guide",
        "content_angle": "", "intent": "informational", "confidence": "0.8", "pillar_id": "p",
        "pillar_title": "P", "cluster_id": "p-c", "cluster_title": "c", "role": "core", "related_pages": "",
        "existing_url": "", "source": "input", "notes": "", "decision": "keep",
    }
    return {**base, **cells}


def hub(**cells):
    return mrow(page_id="p-hub", main_keyword="p", role="hub", content_type="hub", content_format="", **cells)


def test_a_clean_file_has_no_problems(niche):
    assert maprows.check_rows([hub(), mrow()], niche) == []


@pytest.mark.parametrize("cells, expected", [
    ({"page_id": "Bad ID"}, "page_id"),
    ({"page_id": ""}, "page_id"),
    ({"pillar_id": ""}, "pillar_id"),
    ({"cluster_id": ""}, "cluster_id"),
    ({"cluster_id": "Not Valid"}, "cluster_id"),
    ({"role": "boss"}, "role"),
    ({"content_type": "podcast"}, "content_type"),
    ({"content_format": "essay"}, "content_format"),
    ({"source": "web"}, "source"),
    ({"decision": "maybe"}, "decision"),
    ({"decision": ""}, "decision"),
    ({"main_keyword": ""}, "main_keyword"),
    ({"search_volume": "lots"}, "search_volume"),
    ({"keyword_difficulty": "150"}, "keyword_difficulty"),
    ({"confidence": "2"}, "confidence"),
    ({"related_pages": "ghost"}, "ghost"),
    ({"related_pages": "a"}, "itself"),
])
def test_each_bad_cell_is_reported_with_its_page(niche, cells, expected):
    problems = maprows.check_rows([hub(), mrow(**cells)], niche)
    assert any(expected in p for p in problems), problems


def test_duplicate_page_ids_and_keywords_are_reported(niche):
    rows = [hub(), mrow(), mrow(main_keyword="other"), mrow(page_id="b")]
    problems = maprows.check_rows(rows, niche)
    assert any("duplicate" in p.lower() and "'a'" in p for p in problems)
    assert any("more than once" in p and "main keyword" in p for p in problems)


def test_every_pillar_needs_exactly_one_kept_hub(niche):
    assert any("no hub" in p for p in maprows.check_rows([mrow()], niche))
    two = [hub(), mrow(page_id="h2", main_keyword="h2", role="hub")]
    assert any("2 hub" in p for p in maprows.check_rows(two, niche))
    dropped_second = [hub(), mrow(page_id="h2", main_keyword="h2", role="hub", decision="drop")]
    assert maprows.check_rows(dropped_second, niche) == []


def test_dropped_rows_are_not_checked_but_cannot_be_related_to(niche):
    rows = [hub(), mrow(), mrow(page_id="x", main_keyword="x", role="boss", decision="drop"),
            mrow(page_id="b", main_keyword="b", related_pages="x")]
    problems = maprows.check_rows(rows, niche)
    assert not any("role" in p for p in problems)
    assert any("'x'" in p and "kept" in p for p in problems)


def test_a_cluster_cannot_belong_to_two_pillars(niche):
    rows = [hub(), mrow(), hub_of("q"), mrow(page_id="b", main_keyword="b", pillar_id="q", pillar_title="Q")]
    assert any("cluster" in p and "p-c" in p for p in maprows.check_rows(rows, niche))


def hub_of(pillar_id):
    return mrow(page_id=f"{pillar_id}-hub", main_keyword=pillar_id, role="hub", content_type="hub",
                content_format="", pillar_id=pillar_id, pillar_title=pillar_id.upper(), cluster_id="p-c")


def test_a_pillar_needs_a_title_and_something_must_be_kept(niche):
    assert any("pillar_title" in p for p in maprows.check_rows([hub(pillar_title=""), mrow(pillar_title="")], niche))
    assert any("nothing" in p.lower() for p in maprows.check_rows([mrow(decision="drop")], niche))


def test_format_defaults_instead_of_failing(niche):
    rows = [hub(), mrow(content_format=""), mrow(page_id="s", main_keyword="s", content_type="text_page",
                                                  content_format="guide")]
    assert maprows.check_rows(rows, niche) == []


def test_precheck_lists_problems_and_needs_the_file(niche):
    with pytest.raises(UserFixableError, match="map draft"):
        maprows.precheck(niche, "map")
    write_csv(niche.paths.decisions / "map.csv", [mrow(role="boss")], maprows.MAP_COLUMNS)
    with pytest.raises(UserFixableError, match="role"):
        maprows.precheck(niche, "map")
    write_csv(niche.paths.decisions / "map.csv", [hub(), mrow()], maprows.MAP_COLUMNS)
    maprows.precheck(niche, "map")
    assert gates.approve(niche.paths, "map", by="K")["by"] == "K"


def test_split_cell_uses_the_pipe_separator():
    assert maprows.split_cell(" a | b |  | c ") == ["a", "b", "c"]
    assert maprows.join_cell(["a", "b"]) == "a | b"
