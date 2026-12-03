import copy
import math

from mapkit import cluster, map_of, page, pillar

from contentlib import config, mapio, priority


def test_score_combines_opportunity_and_role_importance():
    max_volume = 1000
    opportunity = (math.log1p(1000) / math.log1p(max_volume)) * (1 - 20 / 100)
    expected = config.PRIORITY_OPPORTUNITY_WEIGHT * opportunity + config.PRIORITY_IMPORTANCE_WEIGHT * 0.7
    assert priority.score(1000, 20, "core", max_volume) == round(expected, 4)


def test_score_handles_unknowns():
    ease = config.DEFAULT_EASE
    no_kd = priority.score(1000, None, "hub", 1000)
    assert no_kd == round(0.7 * ease + 0.3 * 1.0, 4)
    no_volume = priority.score(None, 10, "core", 1000)
    assert no_volume == round(0.3 * 0.7, 4)
    assert priority.score(500, 10, None, 0) == round(0.3 * 0.4, 4)


def test_score_never_exceeds_one_even_with_stale_max_volume():
    assert priority.score(5000, 0, "hub", 1000) <= 1.0


def test_apply_priorities_ranks_the_whole_map_and_does_not_mutate():
    data = map_of(
        pillar("p", "hub", [cluster("c", [
            page("hub", "p", volume=100, role="hub"),
            page("big", "big", volume=9000, kd=10, role="core"),
            page("small", "small", volume=10, kd=90, role="supporting"),
        ])]),
        pillar("q", "qh", [cluster("d", [page("qh", "q", volume=500, kd=20, role="hub")])]),
    )
    snapshot = copy.deepcopy(data)
    ranked = priority.apply_priorities(data)
    assert data == snapshot
    ranks = {pg["id"]: pg["priority"] for _, _, pg in mapio.iter_pages(ranked)}
    assert sorted(ranks.values()) == [1, 2, 3, 4]
    assert ranks["big"] == 1
    assert ranks["small"] == 4
    assert all("priority_score" in pg for _, _, pg in mapio.iter_pages(ranked))


def test_ties_break_by_volume_then_page_id():
    data = map_of(pillar("p", "a", [cluster("c", [
        page("b", "b", volume=100, role="supporting"),
        page("a", "a", volume=100, role="supporting"),
        page("z", "z", volume=100, role="supporting"),
    ])]))
    ranked = priority.apply_priorities(data)
    order = sorted(mapio.iter_pages(ranked), key=lambda t: t[2]["priority"])
    assert [pg["id"] for _, _, pg in order] == ["a", "b", "z"]


def test_ordered_pages_filters_and_adds_pillar_and_cluster():
    data = priority.apply_priorities(map_of(
        pillar("p", "hub", [cluster("c", [
            page("hub", "p", volume=100, role="hub"),
            page("w", "w", volume=50, status="written"),
        ])]),
        pillar("q", "qh", [cluster("d", [page("qh", "q", volume=500, role="hub")])]),
    ))
    everything = priority.ordered_pages(data)
    assert [p["priority"] for p in everything] == sorted(p["priority"] for p in everything)
    assert {p["pillar_id"] for p in everything} == {"p", "q"}
    assert [p["id"] for p in priority.ordered_pages(data, status="written")] == ["w"]
    assert {p["id"] for p in priority.ordered_pages(data, pillar="q")} == {"qh"}


def test_next_page_is_best_planned_or_needs_rewrite():
    data = priority.apply_priorities(map_of(pillar("p", "hub", [cluster("c", [
        page("hub", "p", volume=9000, role="hub", status="published", url="https://x.com/"),
        page("a", "a", volume=100, status="written"),
        page("b", "b", volume=50, status="planned"),
        page("c", "c", volume=500, status="needs_rewrite", url="https://x.com/c"),
    ])])))
    assert priority.next_page(data)["id"] == "c"
    done = map_of(pillar("p", "h", [cluster("c", [page("h", "h", role="hub", status="written")])]))
    assert priority.next_page(priority.apply_priorities(done)) is None
