import pytest
from briefkit import PAGE_ID, setup

from contentlib import fanout, mdparse
from contentlib.checkresult import FAIL, PASS
from contentlib.config import Thresholds
from contentlib.errors import UserFixableError
from contentlib.store import write_json, write_text

TYPES = fanout.FANOUT_TYPES
QUERIES = ["فضل سورة الملك", "سورة الملك مقابل سورة يس", "قراءة سورة الملك قبل النوم", "تفسير سورة الملك للأطفال",
           "سورة الملك في رمضان", "ثواب قراءة سورة الملك", "حكم قراءة سورة الملك", "أين تقرأ سورة الملك"]


@pytest.fixture()
def niche(tmp_path):
    return setup(tmp_path)[0]


def write_fanout(niche, items, keyword="x"):
    write_json(niche.paths.fanout_json(PAGE_ID), {"main_keyword": keyword, "items": items})


def entry(n: int, **changes) -> dict:
    return {"id": f"fo{n}", "type": TYPES[n % len(TYPES)], "query": QUERIES[n], "terms": [QUERIES[n]], **changes}


def brief_of(items: list[dict]) -> dict:
    return {"page_id": "p", "must_cover": {"subtopics": [], "fanout": items}}


def draft_with(*covered: str) -> mdparse.Draft:
    return mdparse.parse_draft("---\ntitle: T\n---\n# T\n\n## A\n" + "\n\n".join(covered))


def test_there_are_eight_types():
    assert len(TYPES) == 8 and "follow-up" in TYPES


def test_path_helper_sits_next_to_the_other_brief_files(niche):
    assert niche.paths.fanout_json(PAGE_ID) == niche.paths.briefs / f"{PAGE_ID}.fanout.json"


def test_load_returns_empty_when_there_is_no_file(niche):
    assert fanout.load(niche, PAGE_ID) == []


def test_load_returns_valid_items(niche):
    write_fanout(niche, [{"type": "temporal", "query": "سورة الملك 2026"}])
    assert fanout.load(niche, PAGE_ID) == [{"type": "temporal", "query": "سورة الملك 2026"}]


@pytest.mark.parametrize("payload,word", [
    ([1], "JSON object"),
    ({"items": "x"}, "items"),
    ({"items": [3]}, "items[1]"),
    ({"items": [{"type": "nope", "query": "q"}]}, "type"),
    ({"items": [{"type": "local", "query": " "}]}, "query"),
])
def test_load_names_the_bad_field(niche, payload, word):
    write_json(niche.paths.fanout_json(PAGE_ID), payload)
    with pytest.raises(UserFixableError, match="fanout.json") as exc:
        fanout.load(niche, PAGE_ID)
    assert word in str(exc.value)


def test_load_rejects_invalid_json(niche):
    write_text(niche.paths.fanout_json(PAGE_ID), "{oops")
    with pytest.raises(UserFixableError, match="not valid JSON"):
        fanout.load(niche, PAGE_ID)


def test_load_drops_items_that_duplicate_a_paa_question(niche):
    write_json(niche.paths.brief_data(PAGE_ID), {"serp": {"paa": ["ما هو فضل قراءة سورة الملك كل ليلة؟"]}})
    write_fanout(niche, [{"type": "reformulation", "query": "فضل قراءة سورة الملك كل ليلة"},
                         {"type": "local", "query": "مدارس تحفيظ في الرياض"}])
    assert [i["type"] for i in fanout.load(niche, PAGE_ID)] == ["local"]


def test_coverage_fails_at_five_of_eight_and_lists_the_missing_queries():
    items = [entry(n) for n in range(8)]
    draft = draft_with(*QUERIES[:5])
    accepted = frozenset()
    result = fanout.coverage_check(draft, brief_of(items), accepted, Thresholds())
    assert result["id"] == "fanout_coverage" and result["status"] == FAIL
    assert result["score"] == 0.625 and result["threshold"] == 0.8
    assert len(result["missing"]) == 3 and QUERIES[7] in " ".join(result["missing"])


def test_coverage_counts_judged_ids_and_passes_at_the_threshold():
    items = [entry(n) for n in range(5)]
    result = fanout.coverage_check(draft_with(*QUERIES[:3]), brief_of(items), frozenset({"fo3", "fo4"}), Thresholds())
    assert result["status"] == PASS and result["score"] == 1.0
    result = fanout.coverage_check(draft_with(*QUERIES[:3]), brief_of(items), frozenset({"fo3"}), Thresholds())
    assert result["status"] == PASS and result["score"] == 0.8
    result = fanout.coverage_check(draft_with(*QUERIES[:3]), brief_of(items), frozenset(), Thresholds())
    assert result["status"] == FAIL and result["score"] == 0.6


def test_skipped_items_leave_the_denominator():
    items = [entry(0), entry(1, skipped="لا صلة بالموقع", terms=[])]
    result = fanout.coverage_check(draft_with(QUERIES[0]), brief_of(items), frozenset(), Thresholds())
    assert result["status"] == PASS and result["score"] == 1.0


def test_has_items_is_false_without_fanout_or_when_all_are_skipped():
    assert not fanout.has_items({"must_cover": {}})
    assert not fanout.has_items(brief_of([entry(0, skipped="x")]))
    assert fanout.has_items(brief_of([entry(0)]))


def test_threshold_is_a_niche_tunable():
    assert Thresholds.from_mapping({"fanout_coverage": 0.5}).fanout_coverage == 0.5
    assert Thresholds().fanout_coverage == 0.8
