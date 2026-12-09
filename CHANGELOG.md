# Changelog

## The team's writing guide in the seo-acuity standards (2026-12-09)

- **Keywords in their H2 and under it:** the first paragraph under the first H2 must hold the main
  keyword; every secondary keyword needs an H2 of its own with the keyword in the first paragraph under it.
- **Internal links are required:** on by default for every profile; a seo-acuity brief needs at least one
  while the map has another page. `niche init --writing-standards seo-acuity` no longer turns them off.
  A seo-acuity niche that never set `internal_links` now has links on: `coverage audit` starts to report
  missing links and orphan pages there. Set `internal_links: false` in niche.md to keep the old behaviour.
- **What counts as a competitor source:** the niche's `competitors`, and any site ranking in the page's
  SERP (from the brief or its data.json) except credible public ones (gov, edu, ac, int, mil domains,
  also as a country's second level, and Wikipedia). A strict-template page (`exact_sections`) skips the
  keyword-under-H2 rules, since its headings are the client's own.
- **Length floor per article type:** informational and comparison 1500-2000, how-to 2000-3000,
  commercial-service 800-1200 (never above 1200). Checked by `brief check`; briefs approved before are not
  re-blocked at review.
- **No competitor as a source:** a Sources link to one of the niche's competitors, or to a site in the
  brief's SERP, fails the review; the fact-checker flags it too.
- **The conclusion's Take Away message** is a new reviewer criterion (`conclusion_takeaway`).
- **New niches:** the setup suggests `seo-acuity`.

## Fixes from the full review (2026-12-09)

- **Mastersheet import:** a keyword cell with a link is read as its shown text, never the URL; an
  import that finds no page refuses instead of wiping the last one; own-site URLs without `https://`
  or on a subdomain are recognised; the full Arabic main-keyword header is recognised.
- **Map from the import:** decisions on secondary rows are honoured (separate page, merge); a keyword
  is never both one page's main keyword and another's secondary; page ids stay stable across
  re-imports, and similar Arabic titles no longer share an id.
- **Validation:** a main keyword that is also another page's secondary gets its own review flag; an
  accepted suggested keyword keeps its decision and notes; `validate run --limit N` keeps the other
  keywords' decisions.
- **Export and publish** refuse a draft edited after it passed review, until it passes again. A round
  that fails or escalates clears the old pass, so a page a person accepts by hand can still be exported.
  `publish` no longer fails halfway: a linking page edited after its pass is skipped and named.
- **Map ids that stay the same** no longer carry a brief or draft over to a new main keyword: a
  `briefed` or `written` page whose keyword changed goes back to be briefed again, with a history note.
- **Validation rows:** two pages suggesting the same accepted keyword no longer share one person's row.
- **Clear messages instead of tracebacks** for malformed reviewer judgments; "no" answers in the
  interview mean an empty list; `niche check` warns about unknown keys.
- **Guard:** closes the one-line ways past it that the review found, and refuses when it cannot tell
  where a write lands next to a niche. Its known limits are written in `docs/dev/DESIGN.md` §8.
- **README:** features, install steps, a start guide and the folder map, in plain Arabic.

## 0.1.0 — first version (not released yet)

The whole plan (PLAN.md, draft 2) as one Claude Code plugin, `content-agent`, in this marketplace.

### Pipeline (PLAN.md §4)
- **A. Niche setup** — `niche.md` template and checks (`niche init`, `niche check`), niche types and their format templates.
- **B. Keyword validation** — live SERP (mobile by default), volume and difficulty (DataForSEO Labs, Google Ads as fallback), page type, format and angle per result, weighted decision (§5.4), grouping by shared URLs, suggested decisions, reports, page reading (tier C) for uncertain keywords, agent review queue, calibration against a person's labels (§5.7), keyword ideas from DataForSEO Labs Related Keywords and Keyword Suggestions (`validate ideas`, §9) that join the PAA/related suggestions.
- **C. Topical map** — pillars, clusters, pages, internal links and priorities from the approved decisions; inventory of existing pages; export and publish.
- **D. Content gap** — competitors' keywords the map lacks (Domain Intersection, ranked keywords as fallback), validated like stage B.
- **E. Brief** — SERP reading, the fixed questions to the person, rendered brief.
- **F. Writing** — content-writer agent, format templates, general writing rules.
- **G. Review** — structure, semantic coverage, People Also Ask, links and density checks; blind judgments by content-reviewer; fact-checker agent and the fact-check engine; at most 3 rounds.
- **H. Coverage audit** — written and published share per pillar, missing and orphan pages, intent shift decisions, status dashboard.

### Safety
- Human approval at every gate; person-only commands are refused when the model runs them.
- Cost estimate before any paid run and approval above 50 requests; 30-day SERP cache, 90-day volume cache; every paid call logged in `spend.jsonl`.
- DataForSEO credentials from environment variables only.
- A PreToolUse guard keeps four promises (see `docs/dev/DESIGN.md` §8) and reads shell commands the way the shell runs them.
- Requests to internal addresses and credential-carrying redirects are blocked; CSV cells cannot run as spreadsheet formulas.

### Writing-standards profiles (SEO Acuity)
- `niche.md` gains `writing_standards: default | seo-acuity` and `internal_links: true | false` (off by
  default under seo-acuity); `niche init` and `niche check` know both.
- Under seo-acuity the brief carries the standards' pre-write plan (article type, tone, intent statement,
  information gain items, originality signal, topic and audience terms, one question per section, the
  conversion map) and names the rules file the writer reads.
- Eight seo-acuity format templates and the writer's rules file `standards/seo-acuity.md`.
- Review: `standards_structure`, `standards_style` and `standards_judgment` (16 criteria judged by
  content-reviewer, every quote verified); `internal_links` fails a draft that links when links are off.
- With internal links off, the brief asks for none and the coverage audit reports no missing links or orphans.
- Hardened after review: counted quotes (information gain, soft CTAs, objections) must be separate places
  of the prose, never a repeat, an overlapping window, a heading or an HTML comment, and soft CTAs count
  only before the hard CTA; Arabic banned phrases are caught with a joined و/ف/ب/ل/ك; manual steps count
  only as 1- 2- 3- in order and a step past 60 words warns; `review run` refuses a brief approved before
  the niche moved to seo-acuity; the Take Away no longer passes as the featured-snippet list; an
  unmarked closing section is asked for its marker.

### Fixed during the first live run (9 Quran keywords, Egypt, mobile)
- Organic results came back as `google.com/goto` redirects: the SERP request now asks DataForSEO to resolve them.
- Google Ads answers Arabic keywords in its own spelling: answers are matched on the normalized spelling.
- `validate run --refresh` also retries the volumes that were unknown.

### Fixed after the final review
- The guard: a pattern Python 3.9 cannot compile no longer lets a call through; brace lists and `$'...'` strings in command words are read the way the shell expands them; code using the library cannot reach the scripts' files by the library's names; a folder copied over a niche is checked.
- A run that stops partway (no credit left, Ctrl-C) keeps and logs every SERP and volume batch it paid for.
- `approval_request_threshold` can be lowered in niche.md but not raised past 50.

### Fixed after the end-to-end walk
- `publish` refuses a URL on another domain than the niche's until `--other-domain` is given, and run
  again on a published page it corrects the URL; it now says which re-exported pages need pasting again.
- Keyword density counts each occurrence of the keyword once, so a long keyword's required placements
  cannot fail a draft on their own; a new `length` check warns when the body is outside the brief's
  `target_length`. Review tables show shares to one decimal (2.5%, not 2%).
- An exact tie between two formats is flagged `format_split` for a person instead of being picked by name.
- The rendered brief names the template file that is really used (`formats/how-to.md`, not `how_to.md`).
- `coverage audit` counts a page as due for the intent-shift re-check only when its SERP is 30 days
  old or more, and `--recheck-serp` buys only those.
- The `validate ideas` estimate says how many seeds are already cached.
- Docs: the rewrite path of a `written` page, the plugin MCP's credentials, the guard's limit with other
  DataForSEO MCP servers, and wording that did not match the scripts.

### Autopilot
- `import-mastersheet` skill: mastersheet, validation estimate and run, report, a person's approval, `map from-import`.
- `autopilot` skill: research, one interview round for the whole batch, answers, one approval line, brief
  check and finalize, writing, review rounds up to `max_review_rounds`, export and a final table. Stops only
  for the questions, a cost above the request limit, or an unfixable error.
- Writer: answer first under each H2, depth at or above the top-10 median, strict template pages
  (marker plus H2 per section), keep/rewrite/new actions for existing pages. Reviewer and researcher
  guidance updated to match; `setup-niche` offers `"Bash(content-agent *)"` for `.claude/settings.json`.
- `docs/dev/DESIGN.md` §5.11 documents the import, answers and fan-out JSON, template formats and auto gates.
