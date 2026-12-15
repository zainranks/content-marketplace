"""`content-agent pack`: one file per agent with everything it reads, and later rounds that look only at
what changed."""
import json

import pytest
from review_fixtures import DRAFT, NICHE_MD, PAGE_ID, make_niche, setup_page
from test_review import judge

from contentlib import factcheck, packs, review
from contentlib.cli.main import main
from contentlib.errors import UserFixableError
from contentlib.store import read_json, write_json, write_text

NO_LINK_DRAFT = DRAFT.replace("[تفسير سورة الملك](page:tafsir-surah-al-mulk)", "تفسير سورة الملك")
EDITED_DRAFT = DRAFT.replace("وتسمى أيضا سورة تبارك.", "وتسمى أيضا سورة تبارك والمانعة.")
GAIN_QUOTE = "نص عام يشرح الفكرة بوضوح"


@pytest.fixture(autouse=True)
def quiet_factcheck(monkeypatch):
    monkeypatch.setattr(factcheck, "run_factcheck", lambda niche, text: [])


@pytest.fixture()
def niche(tmp_path):
    found = make_niche(tmp_path)
    setup_page(found)
    return found


def pack_text(niche, role: str) -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in packs.build_pack(niche, PAGE_ID, role))


# ------------------------------------------------------------------ writer

def test_the_writer_pack_holds_the_brief_the_template_the_niche_and_the_rules(niche):
    paths = packs.build_pack(niche, PAGE_ID, "writer")
    assert [path.name for path in paths] == [f"{PAGE_ID}.writer.md"]
    assert paths[0].parent == niche.paths.packs
    text = paths[0].read_text(encoding="utf-8")
    assert f'source="briefs/{PAGE_ID}.brief.json"' in text and '"main_keyword": "فضل سورة الملك"' in text
    assert 'source="plugin: skills/write-content/references/formats/guide.md"' in text
    assert 'source="niche.md"' in text and "لا تنسب حديثًا بلا مصدر" in text
    assert 'source="plugin: skills/write-content/references/general-rules.md"' in text
    assert '<section title="What to fix"' not in text


def test_the_writer_pack_leaves_out_the_rendered_brief_and_the_draft(niche):
    write_text(niche.paths.brief_md(PAGE_ID), "RENDERED BRIEF COPY")
    text = pack_text(niche, "writer")
    assert "RENDERED BRIEF COPY" not in text and "يشرح الفكرة بوضوح للقارئ" not in text


def test_the_writer_pack_adds_the_live_page_and_the_video_library(tmp_path):
    with_videos = NICHE_MD.replace("domain: example.com", "domain: example.com\nvideos: sources/videos.md")
    niche = make_niche(tmp_path, with_videos)
    setup_page(niche)
    write_text(niche.root / "sources" / "videos.md", "- [Video one](https://youtu.be/abc)")
    write_text(niche.paths.brief_current(PAGE_ID), "The page as it is live today.")
    text = pack_text(niche, "writer")
    assert 'source="sources/videos.md"' in text and "https://youtu.be/abc" in text
    assert f'source="briefs/{PAGE_ID}.current.md"' in text and "as it is live today" in text


def test_the_writer_pack_lists_the_scripted_failures_of_the_current_draft(tmp_path):
    niche = make_niche(tmp_path)
    setup_page(niche, draft=NO_LINK_DRAFT)
    review.run_review(niche, PAGE_ID)
    text = pack_text(niche, "writer")
    assert '<section title="What to fix"' in text and "internal_links" in text
    assert f"Read drafts/{PAGE_ID}.md" in text


def test_the_writer_pack_carries_the_review_of_a_draft_sent_back(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche, information_gain={"present": False, "evidence": ""})
    assert review.finalize_review(niche, PAGE_ID)["verdict"] == "revise"
    text = pack_text(niche, "writer")
    assert '<section title="What to fix"' in text and f'source="reviews/{PAGE_ID}.review.md"' in text
    assert "information_gain" in text


def test_a_passed_or_older_review_adds_nothing_to_fix(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche)
    review.finalize_review(niche, PAGE_ID)
    assert '<section title="What to fix"' not in pack_text(niche, "writer")
    write_text(niche.paths.draft(PAGE_ID), NO_LINK_DRAFT)  # a new draft no review has seen
    assert '<section title="What to fix"' not in pack_text(niche, "writer")


def test_a_pack_needs_the_brief(tmp_path):
    niche = make_niche(tmp_path)
    with pytest.raises(UserFixableError, match="brief"):
        packs.build_pack(niche, PAGE_ID, "writer")


def test_an_unknown_role_is_refused(niche):
    with pytest.raises(UserFixableError, match="writer, brief, reviewer, fact-checker"):
        packs.build_pack(niche, PAGE_ID, "editor")


# ------------------------------------------------------------------ brief

def research() -> dict:
    return {"page_id": PAGE_ID, "main_keyword": "فضل سورة الملك",
            "format": {"id": "guide", "label": "Guide", "body": "## Template body line"},
            "niche_sections": {"قواعد صارمة": "DUPLICATE OF NICHE MD"}, "terms": [{"term": "تبارك"}]}


def test_the_brief_pack_holds_the_rules_the_research_and_the_answers(niche):
    write_json(niche.paths.brief_data(PAGE_ID), research())
    write_json(niche.paths.answers(PAGE_ID), {"page_id": PAGE_ID, "answers": {"angle": "زاوية الأطفال"}})
    write_json(niche.paths.fanout_json(PAGE_ID), {"main_keyword": "x", "items": [{"type": "t", "query": "q1"}]})
    text = pack_text(niche, "brief")
    assert 'source="plugin: skills/content-brief/references/writing-the-brief.md"' in text
    assert 'source="plugin: skills/content-brief/references/brief-json.md"' in text
    assert f'source="briefs/{PAGE_ID}.data.json"' in text and '"term": "تبارك"' in text
    assert "DUPLICATE OF NICHE MD" not in text and "لا تنسب حديثًا بلا مصدر" in text
    assert '<section title="Format template body"' in text and "## Template body line" in text
    assert "زاوية الأطفال" in text and '"query": "q1"' in text


def test_the_brief_pack_needs_the_research_first(niche):
    with pytest.raises(UserFixableError, match="brief data"):
        packs.build_pack(niche, PAGE_ID, "brief")


# ------------------------------------------------------------------ reviewer and fact-checker

def test_the_reviewer_pack_holds_the_round_the_brief_the_niche_body_and_the_draft(niche):
    result = review.run_review(niche, PAGE_ID)
    text = pack_text(niche, "reviewer")
    assert result["draft_sha256"] in text and "round: 1" in text
    assert "- niche_rules: needs_judgment" in text and "- meta: pass" in text
    assert "لا تنسب حديثًا بلا مصدر" in text and "domain: example.com" not in text
    assert '"information_gain": "زاوية جديدة"' in text
    assert f'source="drafts/{PAGE_ID}.md"' in text and "وتسمى أيضا سورة تبارك" in text
    assert "general-rules.md" not in text and '<section title="Focus for this round"' not in text


def test_the_fact_checker_pack_holds_the_scripts_fact_check_and_the_source_files(niche):
    write_text(niche.root / "sources" / "quran.txt", "آية " * 100)
    result = review.run_review(niche, PAGE_ID)
    text = pack_text(niche, "fact-checker")
    assert result["draft_sha256"] in text and '"id": "fact_check"' in text
    assert "- sources/quran.txt (" in text and "KB)" in text
    assert "وتسمى أيضا سورة تبارك" in text and '<section title="Focus for this round"' not in text


def test_a_reviewer_pack_needs_a_pending_review_of_this_very_draft(niche):
    with pytest.raises(UserFixableError, match="review run"):
        packs.build_pack(niche, PAGE_ID, "reviewer")
    review.run_review(niche, PAGE_ID)
    write_text(niche.paths.draft(PAGE_ID), EDITED_DRAFT)
    with pytest.raises(UserFixableError, match="review run"):
        packs.build_pack(niche, PAGE_ID, "fact-checker")


def second_round(niche) -> None:
    """Round 1 judged DRAFT and sent it back; the writer changed one section; round 2 ran."""
    review.run_review(niche, PAGE_ID)
    judge(niche, information_gain={"present": False, "evidence": ""},
          items=[], niche_rules={"checked": ["قاعدة"], "violations": []})
    write_json(niche.paths.factcheck(PAGE_ID), {
        "draft_sha256": review.draft_digest(DRAFT), "checked": ["claims"],
        "issues": [{"claim": "وتسمى أيضا سورة تبارك", "problem": "needs a source", "severity": "warning"},
                   {"claim": GAIN_QUOTE, "problem": "vague", "severity": "warning"}]})
    assert review.finalize_review(niche, PAGE_ID)["verdict"] == "revise"
    write_text(niche.paths.draft(PAGE_ID), EDITED_DRAFT)
    review.run_review(niche, PAGE_ID)


def test_a_later_reviewer_pack_names_the_changed_parts_and_what_to_judge_again(niche):
    second_round(niche)
    text = pack_text(niche, "reviewer")
    assert '<section title="Focus for this round"' in text
    assert "- changed: subtopics" in text and "faq" in text
    assert "- information_gain: not present or not accepted last round: judge again" in text
    assert f"reviews/{PAGE_ID}.judgments.json, which you read with this pack" in text


def test_a_later_fact_checker_pack_lists_the_previous_issues_and_whether_they_remain(niche):
    second_round(niche)
    text = pack_text(niche, "fact-checker")
    assert '<section title="Focus for this round"' in text and "- changed: subtopics" in text
    assert f"«{GAIN_QUOTE}»: still in the draft" in text
    assert "«وتسمى أيضا سورة تبارك»: still in the draft" in text
    assert "do not check them again" in text
    assert "rewritten to fix a previous issue" in text and "never from memory" in text


def test_a_kept_judgment_needs_its_quote_still_in_the_draft(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche, standards={"criteria": [
        {"id": "entity_definitions", "pass": True, "evidence": "وتسمى أيضا سورة تبارك"},
        {"id": "no_padding", "pass": True},
        {"id": "soft_ctas", "pass": False, "evidence": GAIN_QUOTE, "fix": "add one"}]},
        information_gain={"present": False, "evidence": ""})
    review.finalize_review(niche, PAGE_ID)
    write_text(niche.paths.draft(PAGE_ID), DRAFT.replace("وتسمى أيضا سورة تبارك.", "واسمها الآخر تبارك."))
    review.run_review(niche, PAGE_ID)
    text = pack_text(niche, "reviewer")
    assert "- standards entity_definitions: passed, the quote is gone or no longer accepted: judge again" in text
    assert "- standards no_padding: passed: check the changed and added parts only" in text
    assert "- standards soft_ctas: failed: judge again" in text


def test_no_focus_when_the_kept_copy_is_not_what_the_judgments_judged(niche):
    second_round(niche)
    write_text(niche.paths.reviewed_draft(PAGE_ID), "something else")
    assert '<section title="Focus for this round"' not in pack_text(niche, "reviewer")
    assert '<section title="Focus for this round"' not in pack_text(niche, "fact-checker")


def test_a_judgment_the_scripts_would_reject_is_judged_again_even_with_its_quote_in_place(niche):
    review.run_review(niche, PAGE_ID)
    judge(niche, information_gain={"present": False, "evidence": ""}, items=[
        {"id": "st3", "covered": True, "evidence": "النوم"},  # one word: under the item's minimum
        {"id": "st1", "covered": True, "evidence": "وتسمى أيضا سورة تبارك"}])
    review.finalize_review(niche, PAGE_ID)
    write_text(niche.paths.draft(PAGE_ID), EDITED_DRAFT)
    review.run_review(niche, PAGE_ID)
    text = pack_text(niche, "reviewer")
    assert "- item st3: covered, the quote is gone or no longer accepted: judge again" in text
    assert "- item st1: covered, the scripts still accept it: keep" in text


@pytest.mark.parametrize("changed", ["brief", "niche"])
def test_no_focus_when_the_brief_or_the_niche_changed_since_the_judged_round(niche, changed):
    second_round(niche)
    if changed == "brief":
        write_json(niche.paths.brief_json(PAGE_ID), {**read_json(niche.paths.brief_json(PAGE_ID)), "cta": "جديد"})
    else:
        write_text(niche.paths.niche_file, NICHE_MD + "\n- قاعدة جديدة\n")
    assert '<section title="Focus for this round"' not in pack_text(niche, "reviewer")
    assert '<section title="Focus for this round"' not in pack_text(niche, "fact-checker")


def test_the_reviewer_pack_shows_what_an_open_check_found(tmp_path):
    niche = make_niche(tmp_path)
    setup_page(niche, draft=NO_LINK_DRAFT)
    review.run_review(niche, PAGE_ID)
    text = pack_text(niche, "reviewer")
    assert "- internal_links: fail\n    " in text and "niche language: ar" in text


# ------------------------------------------------------------------ what only the research holds

RANKING = {"position": 1, "url": "https://rival.example/a", "title": "Rival guide", "content_type": "blog_post",
           "content_format": "guide"}


def with_research(niche) -> None:
    write_json(niche.paths.brief_data(PAGE_ID), {**research(), "serp_references": [RANKING],
                                                  "length": {"pages": 3, "median": 1500, "min": 900, "max": 2100}})


def test_the_writer_and_fact_checker_packs_show_the_pages_that_rank_and_the_evidence(niche):
    with_research(niche)
    text = pack_text(niche, "writer")
    assert '<section title="From the research"' in text and "https://rival.example/a" in text
    assert "median 1500" in text
    review.run_review(niche, PAGE_ID)
    assert "https://rival.example/a" in pack_text(niche, "fact-checker")


def test_pages_that_rank_are_not_repeated_when_the_brief_lists_them(niche):
    with_research(niche)
    write_json(niche.paths.brief_json(PAGE_ID), {**read_json(niche.paths.brief_json(PAGE_ID)),
                                                 "serp_references": [RANKING]})
    text = pack_text(niche, "writer")
    assert "Pages that rank" not in text and "median 1500" in text


def test_the_brief_pack_needs_the_persons_answers(niche):
    write_json(niche.paths.brief_data(PAGE_ID), research())
    with pytest.raises(UserFixableError, match="interview answers"):
        packs.build_pack(niche, PAGE_ID, "brief")


def test_the_brief_pack_shows_the_pages_of_the_same_pillar(niche):
    write_json(niche.paths.brief_data(PAGE_ID), research())
    write_json(niche.paths.answers(PAGE_ID), {"page_id": PAGE_ID, "answers": {"angle": "x"}})
    text = pack_text(niche, "brief")
    assert '<section title="Map pages" source="topical-map.json">' in text
    assert f'"hub_page": "{PAGE_ID}"' in text


# ------------------------------------------------------------------ command

def test_the_pack_command_prints_the_paths(niche, capsys):
    code = main(["--niche", str(niche.root), "pack", PAGE_ID, "--for", "writer", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert code == 0 and data["role"] == "writer" and data["page_id"] == PAGE_ID
    assert data["paths"] == [str(niche.paths.packs / f"{PAGE_ID}.writer.md")] and data["chars"] > 0


def test_the_pack_command_says_to_read_every_part_at_once(niche, capsys):
    main(["--niche", str(niche.root), "pack", PAGE_ID, "--for", "writer"])
    out = capsys.readouterr().out
    assert f"{PAGE_ID}.writer.md" in out and "in one message" in out
