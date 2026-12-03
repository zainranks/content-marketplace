import copy

from mapkit import cluster, map_of, page, pillar

from contentlib import links, mapio


def linked(data):
    return {pg["id"]: pg["links_to"] for _, _, pg in mapio.iter_pages(data)}


def sample():
    pages_a = [
        page("hub", "p", role="hub", priority=1),
        page("a1", "a1", priority=5), page("a2", "a2", priority=2),
        page("a3", "a3", priority=4), page("a4", "a4", priority=3), page("a5", "a5", priority=6),
    ]
    for index, pg in enumerate(pages_a):
        pg["priority"] = index + 1
    pages_a[1]["priority"], pages_a[2]["priority"] = 5, 2
    return map_of(pillar("p", "hub", [
        cluster("main", [pages_a[0]]),
        cluster("c1", pages_a[1:]),
    ]), pillar("q", "qh", [cluster("d", [page("qh", "q", role="hub"), page("q1", "q1")])]))


def test_hub_links_to_every_other_page_of_its_pillar():
    result = links.compute_links(sample())
    assert linked(result)["hub"] == ["a1", "a2", "a3", "a4", "a5"]
    assert linked(result)["qh"] == ["q1"]


def test_page_links_up_to_hub_and_three_best_siblings():
    result = linked(links.compute_links(sample()))
    assert result["a1"][0] == "hub"
    siblings = result["a1"][1:]
    assert len(siblings) == links.MAX_SIBLING_LINKS
    assert "a1" not in siblings
    assert result["q1"] == ["qh"]


def test_siblings_are_picked_best_priority_first():
    data = sample()
    prios = {"a1": 10, "a2": 1, "a3": 2, "a4": 3, "a5": 4}
    for _, _, pg in mapio.iter_pages(data):
        if pg["id"] in prios:
            pg["priority"] = prios[pg["id"]]
    result = linked(links.compute_links(data))
    assert result["a1"] == ["hub", "a2", "a3", "a4"]
    assert result["a2"] == ["hub", "a3", "a4", "a5"]


def test_related_links_are_symmetric_and_after_siblings():
    data = sample()
    result = linked(links.compute_links(data, related={"a1": ["q1"]}))
    assert result["a1"][-1] == "q1"
    assert "a1" in result["q1"] and result["q1"][0] == "qh"


def test_existing_links_are_kept_when_target_exists_and_dropped_when_not():
    data = sample()
    for _, _, pg in mapio.iter_pages(data):
        if pg["id"] == "a1":
            pg["links_to"] = ["q1", "gone", "a1", "hub"]
    result = linked(links.compute_links(data))["a1"]
    assert "gone" not in result and "a1" not in result
    assert "q1" in result
    assert len(result) == len(set(result))
    assert result[0] == "hub"
    assert result.index("q1") == len(result) - 1


def test_input_is_not_mutated_and_result_is_a_valid_map():
    data = sample()
    snapshot = copy.deepcopy(data)
    result = links.compute_links(data)
    assert data == snapshot
    assert mapio.validate_map(result) == []


def test_related_ids_that_do_not_exist_are_ignored():
    result = linked(links.compute_links(sample(), related={"a1": ["nope"], "nope": ["a1"]}))
    assert "nope" not in result["a1"]
