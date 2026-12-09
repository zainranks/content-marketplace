import pytest
from support import make_niche

from contentlib import writing_standards as ws
from contentlib.errors import UserFixableError


def test_a_niche_without_the_settings_keeps_the_default_rules_and_internal_links(tmp_path):
    niche = make_niche(tmp_path)
    assert niche.writing_standards == ws.DEFAULT
    assert niche.internal_links is True
    assert not ws.is_seo_acuity(niche)


def test_the_seo_acuity_profile_keeps_internal_links_on_by_default(tmp_path):
    """The team's writing guide (2026-12-09): an article is not accepted without internal links."""
    niche = make_niche(tmp_path, writing_standards="seo-acuity")
    assert ws.is_seo_acuity(niche)
    assert niche.internal_links is True


@pytest.mark.parametrize(("article_type", "floor"), [
    ("informational", (1500, 2000)), ("comparison", (1500, 2000)), ("how-to", (2000, 3000)),
    ("commercial-service", (800, 1200)),
])
def test_the_length_floor_of_each_article_type(article_type, floor):
    assert ws.LENGTH_FLOOR[article_type] == floor


def test_an_explicit_internal_links_value_wins_over_the_profile_default(tmp_path):
    assert make_niche(tmp_path / "a", writing_standards="seo-acuity", internal_links=True).internal_links is True
    assert make_niche(tmp_path / "b", internal_links=False).internal_links is False


def test_an_unknown_profile_is_refused_with_the_known_ones(tmp_path):
    with pytest.raises(UserFixableError, match="default, seo-acuity"):
        make_niche(tmp_path, writing_standards="acuity")


def test_internal_links_must_be_true_or_false(tmp_path):
    with pytest.raises(UserFixableError, match="internal_links"):
        make_niche(tmp_path, internal_links="no")


def test_every_plugin_format_has_an_article_type():
    assert set(ws.FORMAT_ARTICLE_TYPE) == {"guide", "comparison", "how_to", "hub", "review", "listicle",
                                           "what_is", "service_page"}
    assert set(ws.FORMAT_ARTICLE_TYPE.values()) == set(ws.ARTICLE_TYPES)


def test_article_type_for_an_unknown_format_is_none():
    assert ws.article_type_for("text_page") is None
    assert ws.article_type_for("how_to") == ws.HOW_TO


def test_criteria_are_either_presence_or_violation_judgments():
    assert ws.CRITERIA
    assert {kind for kind, _ in ws.CRITERIA.values()} == {ws.PRESENCE, ws.VIOLATION}


def test_line_limits_are_expressed_in_words():
    assert ws.PARAGRAPH_MAX_WORDS == ws.PARAGRAPH_MAX_LINES * ws.WORDS_PER_LINE
    assert ws.FAQ_ANSWER_MAX_WORDS == ws.FAQ_ANSWER_MAX_LINES * ws.WORDS_PER_LINE
    assert ws.DEFINITION_MAX_WORDS <= ws.PARAGRAPH_MAX_WORDS


def test_the_answer_and_padding_criteria_are_defined():
    assert ws.CRITERIA["answers_directly"][0] == ws.PRESENCE
    assert ws.CRITERIA["no_padding"][0] == ws.VIOLATION


def test_the_conclusion_take_away_message_is_a_criterion_the_reviewer_quotes():
    kind, text = ws.CRITERIA["conclusion_takeaway"]
    assert kind == ws.PRESENCE and "conclusion" in text
