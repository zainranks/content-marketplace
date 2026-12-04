import pytest
from covkit import write_scenario
from support import make_niche

from contentlib import evals, evals_score
from contentlib.errors import UserFixableError
from contentlib.store import read_csv, read_json, write_csv, write_text

REFERENCE = "---\ntitle: x\n---\n# مقال\n\nنص.\n"


def packed(tmp_path, references=2):
    niche = make_niche(tmp_path)
    write_scenario(niche)
    for number in range(references):
        write_text(niche.paths.evals / "reference" / f"human-{number}.md", REFERENCE + f"\n{number}\n")
    evals.blind_pack(niche, seed=1)
    return niche


def sources(niche) -> dict[str, str]:
    return {item: info["source"] for item, info in read_json(evals.key_path(niche))["items"].items()}


def rate(niche, by_source: dict[str, tuple], overrides: dict[str, dict] | None = None) -> None:
    kinds = sources(niche)
    rows = read_csv(evals.sheet_path(niche))
    for row in rows:
        values = by_source.get(kinds[row["item"]])
        if values:
            row.update(dict(zip(evals.RATING_COLUMNS, values, strict=True)))
        row.update((overrides or {}).get(row["item"], {}))
    write_csv(evals.sheet_path(niche), rows, evals.SHEET_COLUMNS)


def test_scores_per_source_and_the_gap(tmp_path):
    niche = packed(tmp_path)
    rate(niche, {"agent": ("4", "3", "5", "yes"), "human": ("5", "5", "5", "yes")})
    result = evals_score.blind_score(niche)
    agent, human = result["sources"]["agent"], result["sources"]["human"]
    assert agent == {"items": 2, "rated": 2, "accuracy": 4.0, "usefulness": 3.0, "natural_language": 5.0,
                     "publish_rate": 1.0}
    assert human["accuracy"] == 5.0
    assert result["gap"] == {"accuracy": -1.0, "usefulness": -2.0, "natural_language": 0.0, "publish_rate": 0.0}
    assert result["rated"] == 4 and result["unrated"] == []
    assert read_json(niche.paths.runs / "evals" / "result.json")["sources"]["agent"]["rated"] == 2


def test_means_and_publish_rate_mix_ratings(tmp_path):
    niche = packed(tmp_path)
    first = next(i for i, s in sources(niche).items() if s == "agent")
    rate(niche, {"agent": ("2", "2", "2", "no"), "human": ("4", "4", "4", "yes")},
         {first: {"accuracy_1_5": "5", "would_publish": "YES"}})
    agent = evals_score.blind_score(niche)["sources"]["agent"]
    assert agent["accuracy"] == 3.5 and agent["publish_rate"] == 0.5


def test_no_gap_without_human_articles(tmp_path):
    niche = packed(tmp_path, references=0)
    rate(niche, {"agent": ("4", "4", "4", "no")})
    result = evals_score.blind_score(niche)
    assert result["gap"] is None and "human" not in result["sources"]
    assert result["sources"]["agent"]["publish_rate"] == 0


def test_wrong_cells_are_listed_by_item_and_column(tmp_path):
    niche = packed(tmp_path)
    kinds = sources(niche)
    agents = [i for i, s in kinds.items() if s == "agent"]
    rate(niche, {"agent": ("4", "4", "4", "yes"), "human": ("4", "4", "4", "yes")},
         {agents[0]: {"accuracy_1_5": "7"}, agents[1]: {"would_publish": "maybe", "usefulness_1_5": ""}})
    with pytest.raises(UserFixableError) as caught:
        evals_score.blind_score(niche)
    message = str(caught.value)
    assert f"{agents[0]}: accuracy_1_5 '7'" in message
    assert f"{agents[1]}: would_publish 'maybe'" in message and "usefulness_1_5 is empty" in message


def test_empty_rows_are_reported_but_do_not_block_when_others_are_rated(tmp_path):
    niche = packed(tmp_path)
    rate(niche, {"agent": ("4", "4", "4", "yes")})
    result = evals_score.blind_score(niche)
    humans = sorted(i for i, s in sources(niche).items() if s == "human")
    assert result["unrated"] == humans and result["sources"]["human"]["rated"] == 0
    assert result["sources"]["human"]["accuracy"] is None and result["gap"] is None


def test_nothing_rated_fails(tmp_path):
    niche = packed(tmp_path)
    with pytest.raises(UserFixableError, match="decisions/blind-eval.csv"):
        evals_score.blind_score(niche)


def test_missing_key_says_to_pack_first(tmp_path):
    niche = make_niche(tmp_path)
    with pytest.raises(UserFixableError, match="blind-pack"):
        evals_score.blind_score(niche)


def test_an_item_that_is_not_in_the_key_is_an_error(tmp_path):
    niche = packed(tmp_path)
    rate(niche, {"agent": ("4", "4", "4", "yes")})
    rows = read_csv(evals.sheet_path(niche))
    write_csv(evals.sheet_path(niche), [*rows, {"item": "item-99", "accuracy_1_5": "3"}], evals.SHEET_COLUMNS)
    with pytest.raises(UserFixableError, match="item-99"):
        evals_score.blind_score(niche)


def test_report_is_arabic_and_reveals_sources_after_scoring(tmp_path):
    niche = packed(tmp_path)
    rate(niche, {"agent": ("4", "3", "5", "yes"), "human": ("5", "5", "5", "no")})
    evals_score.blind_score(niche)
    report = (niche.paths.reports / "blind-eval.md").read_text(encoding="utf-8")
    assert "# التقييم الأعمى" in report and "agent" in report and "human" in report
    assert "accuracy_1_5" in report and "fadl" in report and "human-0.md" in report
