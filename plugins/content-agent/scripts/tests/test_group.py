from contentlib import group
from contentlib.group import Item

GUIDE = ("blog_post", "guide")
HOW_TO = ("blog_post", "how_to")
TEXT = ("text_page", None)


def urls(*numbers):
    return frozenset(f"site{n}.com/page" for n in numbers)


def item(keyword, volume, numbers, kind=GUIDE, input_type="main"):
    return Item(keyword=keyword, volume=volume, input_type=input_type, urls=urls(*numbers), kind=kind)


def heads(placements):
    return {keyword: placement.head for keyword, placement in placements.items()}


def test_the_plan_example_groups_only_the_keywords_that_share_a_serp_and_a_format():
    items = [
        item("فضل سورة الملك", 5000, range(1, 11)),
        item("فضل قراءة سورة الملك قبل النوم", 800, [1, 2, 3, 4, 5, 6, 7, 21, 22, 23], input_type="secondary"),
        item("سورة الملك مكتوبة", 9000, [1, 2, 3, 4, 5, 31, 32, 33, 34, 35], kind=TEXT),
        item("تفسير سورة الملك", 3000, [1, 41, 42, 43, 44, 45, 46, 47, 48, 49]),
    ]
    placements = group.group_keywords(items, min_shared=4)
    assert heads(placements) == {
        "فضل سورة الملك": "فضل سورة الملك",
        "فضل قراءة سورة الملك قبل النوم": "فضل سورة الملك",
        "سورة الملك مكتوبة": "سورة الملك مكتوبة",
        "تفسير سورة الملك": "تفسير سورة الملك",
    }
    assert placements["فضل قراءة سورة الملك قبل النوم"].shared_with_head == 7
    assert placements["فضل سورة الملك"].shared_with_head == 10


def test_the_threshold_is_inclusive():
    a = item("a", 100, [1, 2, 3, 4, 5])
    three = item("b", 50, [1, 2, 3, 11, 12])
    four = item("c", 40, [1, 2, 3, 4, 13])
    placements = group.group_keywords([a, three, four], min_shared=4)
    assert heads(placements) == {"a": "a", "b": "b", "c": "a"}


def test_same_urls_but_another_format_stay_apart():
    placements = group.group_keywords(
        [item("a", 100, range(1, 11)), item("b", 50, range(1, 11), kind=HOW_TO)], min_shared=4)
    assert heads(placements) == {"a": "a", "b": "b"}


def test_on_a_volume_tie_the_keyword_the_team_marked_main_leads():
    tie = [item("secondary", 1000, range(1, 11), input_type="secondary"), item("main", 900, range(1, 11))]
    assert heads(group.group_keywords(tie, min_shared=4)) == {"secondary": "main", "main": "main"}
    clear = [item("secondary", 1000, range(1, 11), input_type="secondary"), item("main", 500, range(1, 11))]
    assert heads(group.group_keywords(clear, min_shared=4)) == {"secondary": "secondary", "main": "secondary"}


def test_keywords_without_a_clear_type_are_never_grouped_but_their_neighbour_is_reported():
    items = [item("a", 100, range(1, 11)), item("mixed", 50, range(1, 9), kind=None)]
    assert heads(group.group_keywords(items, min_shared=4)) == {"a": "a", "mixed": "mixed"}
    assert group.nearest(items)["mixed"] == ("a", 8)
    assert group.nearest(items)["a"] == ("mixed", 8)


def test_groups_are_anchored_on_the_head_not_chained():
    items = [
        item("a", 300, [1, 2, 3, 4, 5]),
        item("b", 200, [1, 2, 3, 4, 6, 7, 8, 9]),
        item("c", 100, [1, 6, 7, 8, 9]),
    ]
    assert heads(group.group_keywords(items, min_shared=4)) == {"a": "a", "b": "a", "c": "c"}


def test_existing_pages_stay_heads_even_against_a_bigger_new_keyword():
    items = [item("existing page keyword", 50, range(1, 11)), item("new big keyword", 9000, range(1, 11))]
    placements = group.group_keywords(items, min_shared=4, fixed_heads=("existing page keyword",))
    assert heads(placements) == {
        "existing page keyword": "existing page keyword", "new big keyword": "existing page keyword"}


def test_unknown_volume_counts_as_zero_and_order_is_stable():
    items = [item("b", None, range(1, 11)), item("a", None, range(1, 11))]
    assert heads(group.group_keywords(items, min_shared=4)) == {"a": "a", "b": "a"}


def test_result_urls_ignore_scheme_www_and_trailing_slash():
    from contentlib.serp_parse import OrganicResult, Snapshot

    def snapshot(*links):
        organic = tuple(OrganicResult(position=i + 1, url=u, domain="x", title="t") for i, u in enumerate(links))
        return Snapshot(keyword="k", organic=organic, features=(), paa=(), related=(), featured_snippet=None)

    first = group.result_urls(snapshot("https://www.example.com/a/", "http://example.com/b?utm_source=x"))
    second = group.result_urls(snapshot("http://example.com/a", "https://example.com/b"))
    assert first == second and len(first) == 2
