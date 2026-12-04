"""A page's stored classification against a fresh SERP reading (plan 5.6 and 4-E step 1)."""
from contentlib import reading
from contentlib import taxonomy as tx

TODAY = "2026-12-04"


def stored(**changes):
    base = {"intent": "informational", "content_type": "blog_post", "content_format": "guide",
            "content_angle": None, "confidence": 0.72, "serp_features": [], "classified_at": "2026-10-01",
            "serp_observed": "blog_post/guide"}
    return {**base, **changes}


def fresh(content_type="blog_post", content_format="guide", status="clear", confidence=0.8):
    return {"status": status, "content_type": content_type, "content_format": content_format,
            "confidence": confidence, "serp_features": ["people_also_ask"], "featured_snippet": "list"}


def test_page_kind_uses_the_format_only_for_types_that_have_formats():
    assert tx.page_kind("blog_post", "how_to") == "blog_post/how_to"
    assert tx.page_kind("service_page", "guide") == "service_page"
    assert tx.page_kind("text_page", None) == "text_page"


def test_the_same_kind_on_a_clear_serp_is_the_same():
    assert reading.compare(stored(), fresh()) == reading.SAME


def test_a_clear_serp_of_another_kind_is_a_change():
    assert reading.compare(stored(), fresh(content_format="how_to")) == reading.CHANGED
    assert reading.compare(stored(), fresh("service_page", None)) == reading.CHANGED


def test_a_kind_a_person_kept_against_the_serp_is_no_change_while_the_serp_stays_put():
    kept = stored(serp_observed="blog_post/how_to")  # the page is a guide; the SERP showed how-to when they decided
    assert reading.compare(kept, fresh(content_format="how_to")) == reading.SAME
    assert reading.compare(kept, fresh(content_format="listicle")) == reading.CHANGED
    assert reading.compare(kept, fresh()) == reading.CHANGED  # even a move towards the page's own kind is news


def test_a_serp_that_stopped_being_clear_is_unsettled_only_if_it_was_clear_before():
    assert reading.compare(stored(), fresh(status="mixed")) == reading.UNSETTLED
    never_clear = stored(serp_observed=None, confidence=0.45)  # a person chose the kind on a mixed SERP
    assert reading.compare(never_clear, fresh(status="mixed")) == reading.UNCLEAR


def test_a_serp_that_could_not_be_read_is_unsettled_once_and_settled_when_a_person_keeps_the_plan():
    unreadable = fresh(status="no_serp", confidence=0)
    assert reading.compare(stored(), unreadable) == reading.UNSETTLED
    kept = reading.stamped(stored(), unreadable, TODAY)
    assert reading.compare(kept, unreadable) == reading.UNCLEAR  # the same state is not reported twice


def test_snapshot_keeps_what_a_later_decision_needs():
    found = reading.snapshot({**fresh("service_page", None), "intent": "transactional", "content_angle": None,
                              "evidence": ["not needed"]})
    assert found == {"intent": "transactional", "content_type": "service_page", "content_format": None,
                     "content_angle": None, "confidence": 0.8, "serp_features": ["people_also_ask"],
                     "featured_snippet": "list", "status": "clear"}


def test_a_kind_set_by_hand_is_compared_with_the_first_clear_reading():
    by_hand = stored(content_type="hub", content_format=None, confidence=0, serp_observed=None)
    assert reading.never_measured(by_hand) and not reading.never_measured(stored())
    assert reading.compare(by_hand, fresh()) == reading.CHANGED
    assert reading.compare(by_hand, fresh("hub", None)) == reading.SAME


def test_a_map_from_before_the_reading_was_stored_counts_its_kind_as_what_the_serp_showed():
    legacy = {key: value for key, value in stored().items() if key != "serp_observed"}
    assert reading.compare(legacy, fresh()) == reading.SAME
    assert reading.compare(legacy, fresh(status="mixed")) == reading.UNSETTLED
    assert reading.compare({**legacy, "confidence": 0}, fresh(status="mixed")) == reading.UNCLEAR


def test_stamped_records_the_fresh_reading_and_leaves_the_kind_alone():
    before = stored(serp_observed="blog_post/how_to")
    after = reading.stamped(before, fresh(content_format="listicle", confidence=0.9), TODAY)
    assert (after["content_type"], after["content_format"]) == ("blog_post", "guide")
    assert after["serp_observed"] == "blog_post/listicle" and after["classified_at"] == TODAY
    assert after["confidence"] == 0.9 and after["serp_features"] == ["people_also_ask"]
    assert after["featured_snippet"] == "list"
    assert before["serp_observed"] == "blog_post/how_to" and before["classified_at"] == "2026-10-01"


def test_stamping_an_unclear_reading_forgets_the_old_clear_one():
    after = reading.stamped(stored(), fresh(status="mixed", confidence=0.4), TODAY)
    assert after["serp_observed"] is None and after["classified_at"] == TODAY and after["confidence"] == 0.4
