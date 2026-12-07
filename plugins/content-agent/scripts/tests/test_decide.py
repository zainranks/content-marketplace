import pytest

from contentlib import decide
from contentlib.classify import ResultClass
from contentlib.config import Thresholds
from contentlib.serp_parse import OrganicResult, Snapshot

T = Thresholds()
BLOG = ("blog_post", "guide", "strong")
WHAT = ("blog_post", "what_is", "strong")
LIST = ("blog_post", "listicle", "strong")
HOW = ("blog_post", "how_to", "strong")
SERVICE = ("service_page", None, "strong")
VIDEO = ("video", None, "strong")
FORUM = ("forum", None, "strong")
HOME = ("homepage", None, "strong")
WEAK = ("blog_post", "guide", "weak")
UNKNOWN = ("unknown", None, "none")


def serp(labels, features=(), snippet=None, titles=None, keyword="كلمة"):
    organic = tuple(
        OrganicResult(position=i + 1, url=f"https://s{i}.com/p", domain=f"s{i}.com",
                      title=titles[i] if titles else "عنوان")
        for i in range(len(labels))
    )
    classes = [ResultClass(t, f, evidence, ("test signal",)) for t, f, evidence in labels]
    snapshot = Snapshot(keyword=keyword, organic=organic, features=tuple(features), paa=(), related=(),
                        featured_snippet=snippet)
    return snapshot, classes


def run(labels, **kwargs):
    snapshot, classes = serp(labels, **kwargs)
    return decide.decide(snapshot, classes, T, today="2026-12-03")


def test_a_type_with_sixty_percent_of_the_weight_wins_and_confidence_is_its_share():
    found = run([BLOG] * 8 + [VIDEO] * 2)
    assert found["status"] == "clear"
    assert (found["content_type"], found["content_format"], found["intent"]) == ("blog_post", "guide", "informational")
    assert found["confidence"] == pytest.approx(17 / 19, abs=0.01)
    assert found["type_shares"] == {"blog_post": 0.89, "video": 0.11}
    assert found["classified_at"] == "2026-12-03" and found["source"] == "script"
    assert any("blog_post" in reason and "89%" in reason for reason in found["reasons"])


def test_rank_weights_are_three_two_one():
    # one service page in position 1 outweighs two blog posts in positions 9 and 10
    found = run([SERVICE] + [VIDEO] * 7 + [BLOG] * 2)
    assert found["type_shares"]["service_page"] == pytest.approx(3 / 19, abs=0.01)
    assert found["type_shares"]["blog_post"] == pytest.approx(2 / 19, abs=0.01)


def test_two_types_that_together_pass_eighty_percent_go_to_a_human_with_the_top_three_type():
    found = run([SERVICE] * 3 + [BLOG] * 4 + [VIDEO] * 3)
    assert found["status"] == "mixed_two"
    assert found["alternatives"] == ["service_page", "blog_post"]
    assert found["top3_type"] == "service_page"
    assert found["content_type"] == "service_page"


def test_three_way_split_is_mixed():
    found = run([BLOG, SERVICE, VIDEO, BLOG, SERVICE, VIDEO, BLOG, SERVICE, VIDEO, BLOG])
    assert found["status"] == "mixed"
    assert set(found["alternatives"]) == {"blog_post", "service_page", "video"}


def test_too_much_weak_evidence_means_the_script_is_not_sure():
    found = run([WEAK] * 10)
    assert found["status"] == "uncertain"
    assert found["low_evidence_share"] == 1.0
    assert found["content_type"] == "blog_post"


def test_unknown_results_do_not_count_in_the_shares_but_lower_the_evidence():
    found = run([BLOG, UNKNOWN] * 5)
    assert found["type_shares"] == {"blog_post": 1.0}
    assert found["status"] == "uncertain"
    assert found["low_evidence_share"] == pytest.approx(9 / 19, abs=0.01)


def test_no_organic_results_is_its_own_status():
    found = run([])
    assert found["status"] == "no_serp" and found["content_type"] == "unknown" and found["confidence"] == 0


def test_a_local_pack_votes_for_a_service_page():
    labels = [SERVICE] * 4 + [BLOG] * 6
    assert run(labels)["status"] == "mixed_two"
    with_pack = run(labels, features=("local_pack",))
    assert with_pack["status"] == "clear" and with_pack["content_type"] == "service_page"
    assert any("local_pack" in reason for reason in with_pack["reasons"])


def test_the_snippet_shape_can_tip_the_article_format():
    labels = [WHAT, WHAT, BLOG, WHAT, BLOG, BLOG, WHAT, BLOG, BLOG, BLOG]
    assert run(labels)["content_format"] == "guide"
    tipped = run(labels, features=("featured_snippet_paragraph",), snippet="paragraph")
    assert tipped["content_format"] == "what_is"
    assert tipped["featured_snippet"] == "paragraph"
    assert tipped["serp_features"] == ["featured_snippet_paragraph"]


def test_a_list_snippet_backs_the_stronger_of_how_to_and_listicle():
    labels = [HOW, LIST, BLOG, HOW, BLOG, BLOG, BLOG, BLOG, BLOG, BLOG]
    found = run(labels, features=("featured_snippet_list",), snippet="list")
    assert found["format_shares"]["how_to"] > found["format_shares"]["listicle"]


def test_a_split_format_is_flagged():
    found = run([BLOG, LIST, HOW, BLOG, LIST, HOW, BLOG, LIST, HOW, LIST])
    assert found["status"] == "clear" and found["format_split"] is True
    assert run([BLOG] * 10)["format_split"] is False


def test_an_exact_tie_between_two_formats_is_a_split_not_an_alphabetical_pick():
    # weights 3,3,3,2,2,2,1,1,1: how_to 3+2+2+1+1 = 9, guide 3+3+2+1 = 9
    found = run([HOW, BLOG, BLOG, HOW, HOW, BLOG, HOW, HOW, BLOG])
    assert found["format_shares"] == {"guide": 0.5, "how_to": 0.5}
    assert found["format_split"] is True
    assert any("split" in reason for reason in found["reasons"])


def test_commercial_formats_and_observed_types_set_the_intent():
    assert run([LIST] * 10)["intent"] == "commercial"
    assert run([HOME] * 10)["intent"] == "navigational"
    assert run([SERVICE] * 10)["intent"] == "transactional"


def test_custom_type_intent_comes_from_the_niche():
    snapshot, classes = serp([("text_page", None, "strong")] * 10)
    found = decide.decide(snapshot, classes, T, custom_intents={"text_page": "navigational"}, today="2026-12-03")
    assert (found["content_type"], found["content_format"], found["intent"]) == ("text_page", None, "navigational")


def test_the_angle_comes_from_the_titles():
    titles = ["حفظ القرآن للمبتدئين"] * 4 + ["حفظ القرآن"] * 6
    assert run([BLOG] * 10, titles=titles, keyword="حفظ القرآن")["content_angle"] == "للمبتدئين"
    assert run([BLOG] * 10)["content_angle"] is None


def test_thresholds_from_the_niche_change_the_verdict():
    snapshot, classes = serp([SERVICE] * 4 + [BLOG] * 6)
    strict = decide.decide(snapshot, classes, Thresholds.from_mapping({"type_dominance_share": 0.5}))
    assert strict["status"] == "clear"
