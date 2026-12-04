import pytest
from covkit import write_draft, write_scenario
from support import make_niche

from contentlib import evals
from contentlib.errors import UserFixableError
from contentlib.store import read_csv, write_csv, write_json, write_text

REFERENCE = "---\ntitle: مقال بشري\nauthor: Ali\n---\n# مقال بشري\n\nنص كتبه إنسان.\n"


def packed_niche(tmp_path, references=2, **scenario):
    niche = make_niche(tmp_path)
    write_scenario(niche, **scenario)
    for number in range(references):
        text = REFERENCE.replace("بشري", f"بشري{number}")
        write_text(niche.paths.evals / "reference" / f"human-{number + 1}.md", text)
    return niche


def key_of(niche) -> dict:
    return evals.read_key(niche)["items"]


def test_the_key_file_does_not_show_which_item_is_which(tmp_path):
    niche = packed_niche(tmp_path)
    evals.blind_pack(niche)
    raw = (niche.paths.runs / "evals" / "key.json").read_text(encoding="utf-8")
    for giveaway in ("fadl", "tafsir", "human-1.md", "source", "sha256", "items"):
        assert giveaway not in raw
    assert "blind-score" in raw  # the file says which command opens it


def test_a_damaged_key_says_to_pack_again(tmp_path):
    niche = packed_niche(tmp_path)
    evals.blind_pack(niche)
    write_json(niche.paths.runs / "evals" / "key.json", {"sealed": "%%% not base64 %%%"})
    with pytest.raises(UserFixableError, match="blind-pack"):
        evals.read_key(niche)


def test_no_pack_means_an_empty_key(tmp_path):
    assert evals.read_key(packed_niche(tmp_path)) == {}


def test_pack_writes_blind_items_sheet_and_key(tmp_path):
    niche = packed_niche(tmp_path)
    summary = evals.blind_pack(niche, count=10, seed=1)
    assert summary["items"] == 4 and summary["agent"] == 2 and summary["human"] == 2
    key = key_of(niche)
    assert sorted(key) == ["item-01", "item-02", "item-03", "item-04"]
    assert sorted(v["ref"] for v in key.values()) == ["fadl", "human-1.md", "human-2.md", "tafsir"]
    assert {v["source"] for v in key.values()} == {"agent", "human"}
    sheet = read_csv(niche.paths.decisions / "blind-eval.csv")
    assert list(sheet[0]) == evals.SHEET_COLUMNS and [r["item"] for r in sheet] == sorted(key)


def test_items_reveal_nothing_about_their_origin(tmp_path):
    niche = packed_niche(tmp_path)
    evals.blind_pack(niche, seed=1)
    for number in range(1, 5):
        text = (niche.paths.evals / "blind" / f"item-{number:02d}.md").read_text(encoding="utf-8")
        assert "page_id" not in text and "page:" not in text and "<!--" not in text and "author" not in text
        assert not text.startswith("---") and text.lstrip().startswith("# ")


def test_a_page_link_keeps_its_anchor_text(tmp_path):
    niche = packed_niche(tmp_path)
    evals.blind_pack(niche, seed=1)
    fadl = next(k for k, v in key_of(niche).items() if v["ref"] == "fadl")
    assert "رابط mulk-hub" in (niche.paths.evals / "blind" / f"{fadl}.md").read_text(encoding="utf-8")


def test_count_limits_the_agent_drafts_only(tmp_path):
    niche = packed_niche(tmp_path)
    summary = evals.blind_pack(niche, count=1, seed=1)
    assert summary["agent"] == 1 and summary["human"] == 2


def test_only_drafts_of_written_or_published_pages_are_packed(tmp_path):
    niche = packed_niche(tmp_path, references=0)
    write_draft(niche, "sleep", ["mulk-hub"])  # planned: not packed
    summary = evals.blind_pack(niche, seed=1)
    assert summary["agent"] == 2 and "sleep" not in {v["ref"] for v in key_of(niche).values()}


def test_a_written_page_without_a_draft_is_skipped_and_reported(tmp_path):
    niche = packed_niche(tmp_path, references=1)
    niche.paths.draft("tafsir").unlink()
    summary = evals.blind_pack(niche, seed=1)
    assert summary["skipped"] == ["mulk-hub", "tafsir"] and summary["agent"] == 1  # the hub never had a draft


def test_nothing_to_pack_fails_with_a_fix(tmp_path):
    niche = make_niche(tmp_path)
    write_scenario(niche, with_drafts=False)
    with pytest.raises(UserFixableError, match="evals/reference"):
        evals.blind_pack(niche)


def test_same_seed_same_order_and_seeds_can_differ(tmp_path):
    niche = packed_niche(tmp_path)
    evals.blind_pack(niche, seed=3)
    first = key_of(niche)
    evals.blind_pack(niche, seed=3)
    assert key_of(niche) == first
    orders = set()
    for seed in range(8):
        evals.blind_pack(niche, seed=seed)
        orders.add(tuple(v["ref"] for _, v in sorted(key_of(niche).items())))
    assert len(orders) > 1


def test_repacking_keeps_ratings_only_for_unchanged_items(tmp_path):
    niche = packed_niche(tmp_path)
    evals.blind_pack(niche, seed=1)
    sheet = read_csv(niche.paths.decisions / "blind-eval.csv")
    for row in sheet:
        row.update({"accuracy_1_5": "4", "usefulness_1_5": "3", "natural_language_1_5": "5", "would_publish": "yes"})
    write_csv(niche.paths.decisions / "blind-eval.csv", sheet, evals.SHEET_COLUMNS)
    write_draft(niche, "fadl", ["mulk-hub"], body="نص جديد تمامًا.")
    evals.blind_pack(niche, seed=1)
    fadl = next(k for k, v in key_of(niche).items() if v["ref"] == "fadl")
    rows = {r["item"]: r for r in read_csv(niche.paths.decisions / "blind-eval.csv")}
    assert rows[fadl]["accuracy_1_5"] == ""
    assert all(r["accuracy_1_5"] == "4" for item, r in rows.items() if item != fadl)


def test_stale_item_files_are_removed_when_the_set_shrinks(tmp_path):
    niche = packed_niche(tmp_path)
    evals.blind_pack(niche, seed=1)
    evals.blind_pack(niche, count=1, seed=1)
    assert sorted(p.name for p in (niche.paths.evals / "blind").glob("item-*.md")) == ["item-01.md", "item-02.md",
                                                                                      "item-03.md"]
