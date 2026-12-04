import copy

import pytest

from contentlib import mapio
from contentlib.errors import UserFixableError


def page(page_id, keyword, links=(), status="planned", url=None, content_type="blog_post", content_format="guide"):
    return {
        "id": page_id,
        "main_keyword": keyword,
        "secondary_keywords": [],
        "search_volume": 100,
        "classification": {
            "intent": "informational", "content_type": content_type, "content_format": content_format,
            "content_angle": None, "confidence": 0.72,
            "serp_features": ["people_also_ask"], "classified_at": "2026-12-03",
        },
        "priority": 1,
        "links_to": list(links),
        "status": status,
        "url": url,
    }


def sample_map():
    return {
        "niche": "quran",
        "updated_at": "2026-12-03",
        "pillars": [{
            "id": "surah-al-mulk",
            "title": "سورة الملك",
            "hub_page": "surah-al-mulk-hub",
            "clusters": [{
                "id": "mulk-virtues",
                "pages": [
                    page("surah-al-mulk-hub", "سورة الملك", ["fadl-surah-al-mulk"],
                         content_type="hub", content_format=None),
                    page("fadl-surah-al-mulk", "فضل سورة الملك", ["surah-al-mulk-hub"]),
                ],
            }],
        }],
    }


def test_validate_map_accepts_a_well_formed_map():
    assert mapio.validate_map(sample_map()) == []


def test_validate_map_reports_duplicate_page_ids():
    data = sample_map()
    data["pillars"][0]["clusters"][0]["pages"].append(page("fadl-surah-al-mulk", "مكرر"))
    assert any("fadl-surah-al-mulk" in p and "duplicate" in p.lower() for p in mapio.validate_map(data))


def test_validate_map_reports_a_hub_page_that_is_not_in_its_pillar():
    data = sample_map()
    data["pillars"][0]["hub_page"] = "missing-hub"
    assert any("missing-hub" in p for p in mapio.validate_map(data))


def test_validate_map_reports_links_to_unknown_pages():
    data = sample_map()
    data["pillars"][0]["clusters"][0]["pages"][1]["links_to"].append("ghost-page")
    assert any("ghost-page" in p for p in mapio.validate_map(data))


def test_validate_map_requires_a_url_for_published_pages():
    data = sample_map()
    data["pillars"][0]["clusters"][0]["pages"][1]["status"] = "published"
    assert any("url" in p for p in mapio.validate_map(data))


def test_validate_map_rejects_invalid_status_and_bad_ids():
    data = sample_map()
    data["pillars"][0]["clusters"][0]["pages"][1]["status"] = "done"
    data["pillars"][0]["clusters"][0]["pages"][1]["id"] = "فضل"
    problems = " ".join(mapio.validate_map(data))
    assert "done" in problems and "فضل" in problems


def test_validate_map_checks_content_types_when_known_types_are_given():
    problems = mapio.validate_map(sample_map(), known_types={"hub"})
    assert any("blog_post" in p for p in problems)


def test_save_map_refuses_an_invalid_map_and_writes_nothing(tmp_path):
    data = sample_map()
    data["pillars"][0]["hub_page"] = "missing-hub"
    with pytest.raises(UserFixableError, match="missing-hub"):
        mapio.save_map(tmp_path / "topical-map.json", data)
    assert not (tmp_path / "topical-map.json").exists()


def test_save_then_load_round_trips_and_stamps_updated_at(tmp_path):
    path = tmp_path / "topical-map.json"
    mapio.save_map(path, sample_map(), today="2026-12-10")
    loaded = mapio.load_map(path)
    assert loaded["updated_at"] == "2026-12-10"
    assert mapio.find_page(loaded, "fadl-surah-al-mulk")["main_keyword"] == "فضل سورة الملك"


def test_load_map_explains_what_to_do_when_the_map_is_missing(tmp_path):
    with pytest.raises(UserFixableError, match="build-topical-map"):
        mapio.load_map(tmp_path / "topical-map.json")


def test_iter_pages_yields_every_page_with_its_pillar_and_cluster():
    rows = [(pillar["id"], cluster["id"], p["id"]) for pillar, cluster, p in mapio.iter_pages(sample_map())]
    assert rows == [
        ("surah-al-mulk", "mulk-virtues", "surah-al-mulk-hub"),
        ("surah-al-mulk", "mulk-virtues", "fadl-surah-al-mulk"),
    ]


def test_find_page_returns_none_for_unknown_id():
    assert mapio.find_page(sample_map(), "nope") is None


def test_set_status_moves_a_page_forward_and_records_history_without_mutating_the_input():
    original = sample_map()
    snapshot = copy.deepcopy(original)
    updated = mapio.set_status(
        original, "fadl-surah-al-mulk", "briefed", by="Khaled", note="brief ok", today="2026-12-04"
    )
    assert original == snapshot
    moved = mapio.find_page(updated, "fadl-surah-al-mulk")
    assert moved["status"] == "briefed"
    assert moved["history"][-1] == {
        "at": "2026-12-04", "from": "planned", "to": "briefed", "by": "Khaled", "note": "brief ok",
    }


def test_set_status_rejects_skipping_a_stage():
    with pytest.raises(UserFixableError, match="planned.*published|briefed"):
        mapio.set_status(sample_map(), "fadl-surah-al-mulk", "published", by="Khaled", url="https://x.com/a")


def test_set_status_needs_a_url_to_publish():
    data = mapio.set_status(sample_map(), "fadl-surah-al-mulk", "briefed", by="k")
    data = mapio.set_status(data, "fadl-surah-al-mulk", "written", by="k")
    with pytest.raises(UserFixableError, match="url"):
        mapio.set_status(data, "fadl-surah-al-mulk", "published", by="k")
    published = mapio.set_status(data, "fadl-surah-al-mulk", "published", by="k", url="https://example.com/fadl")
    assert mapio.find_page(published, "fadl-surah-al-mulk")["url"] == "https://example.com/fadl"


def test_set_status_fails_for_an_unknown_page():
    with pytest.raises(UserFixableError, match="nope"):
        mapio.set_status(sample_map(), "nope", "briefed", by="k")


def test_update_page_returns_a_new_map_with_the_fields_replaced():
    original = sample_map()
    updated = mapio.update_page(original, "fadl-surah-al-mulk", {"priority": 7})
    assert mapio.find_page(updated, "fadl-surah-al-mulk")["priority"] == 7
    assert mapio.find_page(original, "fadl-surah-al-mulk")["priority"] == 1


def test_add_note_records_a_decision_without_moving_the_page():
    data, page_id = sample_map(), "fadl-surah-al-mulk"
    noted = mapio.add_note(data, page_id, by="Sara", note="kept the guide", today="2026-12-04")
    entry = mapio.find_page(noted, page_id)["history"][-1]
    assert entry == {"at": "2026-12-04", "from": "planned", "to": "planned", "by": "Sara", "note": "kept the guide"}
    assert mapio.find_page(noted, page_id)["status"] == "planned"
    assert "history" not in mapio.find_page(data, page_id)  # the input is untouched
    with pytest.raises(UserFixableError, match="not in the topical map"):
        mapio.add_note(data, "ghost", by="Sara", note="x")


def test_a_person_can_put_a_page_back_from_needs_rewrite():
    page_id = "fadl-surah-al-mulk"
    live = mapio.update_page(sample_map(), page_id, {"status": "needs_rewrite", "url": "https://example.com/x"})
    back = mapio.set_status(live, page_id, "published", by="Sara", note="no rewrite needed")
    assert mapio.find_page(back, page_id)["status"] == "published"
    assert mapio.find_page(back, page_id)["history"][-1]["from"] == "needs_rewrite"
