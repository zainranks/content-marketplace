# Writing guide in the seo-acuity standards — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the team's writing guide becomes binding in the seo-acuity profile: keyword placement in H2s and
the paragraph under them, required internal links, a length floor per article type, no competitor as a
source, a Take Away message in the conclusion, and seo-acuity as the default for new niches.

**Architecture:** new deterministic review rules live in a new module `contentlib/standards_guide.py`, wired
into the existing `standards_structure` / `standards_style` checks of `standards_checks.py`. New brief rules
run only in `brief.check` (not in `review run`), so briefs approved before this change are not re-blocked.
The Take Away message is one new reviewer criterion in `writing_standards.CRITERIA`.

**Tech Stack:** Python 3.11+, pytest, ruff, run through `uv run` from `plugins/content-agent/scripts`.

**Spec:** `docs/superpowers/specs/2026-12-09-writing-guide-design.md`

## Global Constraints

- Applies only to niches with `writing_standards: seo-acuity`; the `default` profile is unchanged.
- Review messages are Arabic with technical tokens in English and say what to change (same style as `standards_checks.py`).
- Length floor table (min-max words): informational 1500-2000, comparison 1500-2000, how-to 2000-3000, commercial-service 800-1200; commercial `max_words` ≤ 1200.
- Closing order stays hard_cta, conclusion, faq, sources. The intro stays answer-first.
- Functions < 50 lines, files ≤ 800 lines, named constants, TDD, no new dependency.
- Commit format `<type>: <description>`, no Co-Authored-By or "Generated with" lines.

## Review Focus

- A secondary keyword equal to the main keyword (normalised): checked once, as the main keyword.
- A draft whose first H2 is followed directly by an H3: the bridge paragraph is the "first paragraph".
- A brief with no `secondary_keywords`: the secondary rule passes.
- A Sources link written as a bare URL or a markdown link, with `www.` or a subdomain of a competitor: refused.
- A map with only this page: no internal link is required, and the brief check says why.

---

### Task 1: Keyword placement rules

**Files:** Create `contentlib/standards_guide.py`; modify `contentlib/standards_checks.py` (add the rules to
`STRUCTURE_RULES`); test `tests/test_standards_guide.py`; update fixtures (`COMPLIANT` in
`tests/test_standards_checks.py`, and any seo-acuity fixture that then fails) so the paragraph under each
keyword H2 carries its keyword.

**Interfaces — Produces:** `main_keyword_in_first_paragraph(draft, brief) -> list[str]`,
`secondary_keywords_in_h2(draft, brief) -> list[str]` (both `Rule`s: `(Draft, dict) -> list[str]`).

- [ ] Tests: main keyword missing from the first paragraph under the first H2 fails, naming the H2; a
  secondary keyword with no H2 containing it fails, naming the keyword; a secondary keyword in an H2 but not
  in the first paragraph under it fails, naming both; a secondary equal to the main keyword is skipped; no
  `secondary_keywords` passes; the compliant draft passes.
- [ ] Run, see them fail; implement (first paragraph = first `paragraph` block after the H2, in the section
  body, before any H3 text; match with `textutils.phrase_match(...) in ("exact", "partial")`); run, pass.
- [ ] Commit `feat: require each keyword in its H2 and in the paragraph under it`.

### Task 2: No competitor in the Sources section

**Files:** `contentlib/standards_guide.py` (`competitor_sources(niche, draft, brief) -> list[str]`),
`contentlib/standards_checks.py` (add to the fatal list of `standards_style`), test in `tests/test_standards_guide.py`.

Competitor domains = `niche.competitors` plus the hosts of the brief's `serp_references[].url`, minus the
niche's own domain. A source link's host is refused when it equals a competitor host or ends with `.` + it.

- [ ] Tests: a Sources link to a competitor (markdown link and bare URL, `www.` and a subdomain) fails,
  naming the domain; a government source passes; the niche's own domain is never a competitor; no Sources
  section passes.
- [ ] Fail, implement, pass. Commit `feat: refuse a competitor's site as a source`.

### Task 3: Brief rules: length floor and required internal links; links on by default

**Files:** `contentlib/writing_standards.py` (`LENGTH_FLOOR: dict[str, tuple[int, int]]`,
`internal_links_default` returns True for every profile), `contentlib/brief_standards.py`
(`guide_problems(brief, format_id, other_pages: int) -> list[str]`), `contentlib/brief.py` (`check` calls it
for seo-acuity niches with the count of map pages other than this one), tests in `tests/test_brief_standards.py`
and `tests/test_brief*.py` as needed; `tests/test_writing_standards.py` for the default.

- [ ] Tests: `min_words` below the type's floor fails naming the floor; a commercial `max_words` above 1200
  fails; a brief with no `internal_links` while the map has other pages fails; with no other page it passes;
  the seo-acuity niche without an `internal_links` key now has links on; `review run` on a brief approved
  before (low target) is not blocked.
- [ ] Fail, implement, pass. Commit `feat: length floor per article type and required internal links`.

### Task 4: Take Away message in the conclusion

**Files:** `contentlib/writing_standards.py` (`CRITERIA["conclusion_takeaway"] = (PRESENCE, "the conclusion
states what the reader should leave with (the Take Away message)")`), tests and fixtures that list every
criterion (`tests/test_standards_judgments.py`, review fixtures).

- [ ] Test that the criterion exists and a judgments file without it is incomplete; fail, implement, pass.
- [ ] Commit `feat: judge the conclusion's Take Away message`.

### Task 5: Docs and setup default

**Files:** `skills/write-content/references/standards/seo-acuity.md` (length table, keyword placement rule,
internal links required, sources rule, conclusion Take Away; remove "the length table" from the left-out
table), `agents/content-writer.md`, `agents/content-reviewer.md` (new criterion), `agents/fact-checker.md`
(source must be credible and not a competitor), `skills/content-brief/SKILL.md` and
`references/brief-json.md` (length floor, links required), `skills/setup-niche/SKILL.md` and
`references/niche-config.md` (propose `seo-acuity` for new niches; links default), `templates/niche.md` if it
holds a default, `CHANGELOG.md`, `README.md` feature list.

- [ ] Edit, run the full suite, ruff and `claude plugin validate .`.
- [ ] Commit `docs: the writing guide in the writer, reviewer, fact-checker and setup docs`.
