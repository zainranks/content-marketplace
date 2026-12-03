from contentlib import mapgroup


def plans(*pairs):
    return [{"main_keyword": kw, "search_volume": vol} for kw, vol in pairs]


def test_pages_sharing_a_phrase_form_a_pillar_titled_as_written():
    pages = plans(("فضل سورة الملك", 1000), ("تفسير سورة الملك", 500), ("سورة الملك مكتوبة", 300),
                  ("حكم الصيام", 50))
    groups = mapgroup.group_pages(pages)
    assert [g.title for g in groups] == ["سورة الملك", ""]
    assert groups[0].members == (0, 1, 2) and groups[0].hub is None
    assert groups[1].members == (3,) and groups[1].phrase == ()


def test_a_page_whose_keyword_is_the_phrase_is_the_hub_candidate():
    pages = plans(("surah al mulk", 100), ("fadl surah al mulk", 50), ("tafsir surah al mulk", 40))
    group = mapgroup.group_pages(pages)[0]
    assert group.hub == 0 and group.members == (0, 1, 2)


def test_longer_phrase_wins_ties_and_biggest_coverage_wins_first():
    pages = plans(("best running shoes", 10), ("cheap running shoes", 20), ("running shoes sale", 30),
                  ("trail hiking", 5), ("yoga mat", 1), ("yoga mat sale", 1))
    groups = mapgroup.group_pages(pages)
    assert [g.title for g in groups[:2]] == ["running shoes", "yoga mat"]
    assert groups[0].members == (0, 1, 2)
    assert groups[-1].phrase == () and groups[-1].members == (3,)


def test_title_comes_from_the_highest_volume_keyword_that_contains_the_phrase():
    pages = plans(("The Best Coffee Grinder", 10), ("burr coffee grinder guide", 900))
    assert mapgroup.group_pages(pages)[0].title == "coffee grinder"


def test_title_keeps_stopwords_inside_the_phrase_as_written():
    pages = plans(("ضمان الجودة في البناء", 10), ("ضمان الجودة", 5), ("ضمان الجودة للمصانع", 5))
    assert mapgroup.group_pages(pages)[0].title == "ضمان الجودة"


def test_no_shared_phrase_means_everything_is_general():
    groups = mapgroup.group_pages(plans(("apples", 1), ("oranges", 2)))
    assert len(groups) == 1 and groups[0].phrase == () and groups[0].members == (0, 1)


def test_empty_input_has_no_groups():
    assert mapgroup.group_pages([]) == []


def test_cluster_of_removes_the_phrase_and_uses_the_first_remaining_word():
    phrase = mapgroup.group_pages(plans(("فضل سورة الملك", 1), ("تفسير سورة الملك", 1)))[0].phrase
    assert mapgroup.cluster_of("فضل سورة الملك", phrase)[1] == "فضل"
    assert mapgroup.cluster_of("سورة الملك", phrase) == ("", "")
    assert mapgroup.cluster_of("سورة الملك مكتوبة", phrase)[1] == "مكتوبة"
    assert mapgroup.cluster_of("something else", ())[1] == "something"
