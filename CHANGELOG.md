# Changelog

## blog-images 0.1.0: a second plugin for article images (2026-12-16)

A new plugin, `blog-images`, makes the full image set for an article from the client's brand kit. That means
one featured image with an Open Graph copy, plus 2–4 inline images, all non-photographic and on-brand.

- **One pipeline, one kit per client.** `brand.yaml` holds the palette, fonts, illustration styles,
  characters, the featured template's colours and the brand's don'ts. It is validated on every run, and every
  problem is listed at once. Kits hold client assets, so they live in the client's folder and never in the
  plugin.
- **No generated text.** Headlines, pills, Arabic letter badges and the wordmark are set in the brand font
  by code. The image model (or Claude, drawing SVG) only paints the picture.
- **Two routes per image, chosen up front.** Flat images can be drawn as SVG by Claude (`blog-images draw`).
  3D characters and rich scenes go to an image model from `prompts.md`. A delivery missing any image
  says "X of Y" in its first line.
- **Compose and QA** (`blog-images compose`): the featured layout fits any ratio. The art's background is
  removed by flood fill from the edges, so light areas inside the subject survive. Output is WebP within a
  size budget. The checks cover size, weight, palette share, background removal and headline overflow. A
  `manifest.json` carries the alt text and placements, and `review.png` puts the whole set on one sheet.
- **Hardened against untrusted input:**
  - Kit paths can't leave the kit folder, even through a symlink.
  - A plan's `pick` must be one of its own slot's variants.
  - A plan's badges, the kit's language and its Arabic font name are validated before they reach HTML or CSS.
  - Every page renders with its own scripts off and the network blocked, so a `<script>` in a drawn SVG never runs.
- **Tests:** 23 `node --test` tests, run in CI by a new `blog-images` job.

## Fewer tokens per article, same checks (2026-12-15)

A batch of about 50 articles was heading for 7+ hours and past the account's limit (per page: writer 53%,
brief 23%, reviewer 11%, fact-checker 10%; 2-3 review rounds). The checks, thresholds and verdict rules
are unchanged; the agents read less, less often.

- **Packs:** `content-agent pack <page> --for writer|brief|reviewer|fact-checker` writes one file (in parts
  under the Read limit, long lines wrapped) with everything that agent reads, so it reads in one turn instead
  of one turn per file. The writer's pack drops the rendered brief (it repeated the JSON); the brief's pack
  drops the research's copy of niche.md. Packs live in `packs/`, written by the scripts only.
- **Scripted pre-check:** `review run` lists `scripted_failures`, the failures no judgment can pass. The
  writer fixes them once before the reviewer and the fact-checker are dispatched.
- **Focused later rounds:** `review finalize` keeps the judged draft (`reviews/<page>.reviewed.md`). From the
  second round the reviewer's and fact-checker's packs name the parts that changed and mark each previous
  judgment keep or judge again; finalize still verifies every quote.
- **A brief-writer agent:** the autopilot writes each brief in its own agent from its pack, so the main
  conversation no longer grows with every page's research. The brief rules moved to
  `skills/content-brief/references/writing-the-brief.md`, shared by the skill and the agent.
- **Every fix is a new writer with a new pack, its Edits sent in one message.** A measured run showed a
  continued writer costing more: it carries its first draft and every earlier edit into each turn.
- **`review run --pack` and `review finalize --pack`** build the next agents' packs and, with `--json`,
  print a short summary instead of every check: fewer turns and a smaller context for the session that
  runs the pages.
- **Every agent keeps the session's model.** A Sonnet fact-checker was tried and dropped: on a measured
  run a fact-checker accepted a wrong spelling claim from memory. From the second round, wording rewritten
  to fix an issue is confirmed against an approved source or reported as a warning.
- **Measured on two Scholar pages (same model, same briefs):** 576 s → 303 s, $6.35 → $4.09 at list
  prices, about 9.4M → 5.7M tokens; both pages passed in round 2 (before: one pass in round 3, one
  escalation).
- **The autopilot keeps up to 4 pages in flight.**
- **Arabic articles are always Modern Standard Arabic (الفصحى).** A Watches Prime test came out in Egyptian
  colloquial: the sheet's titles were in dialect and the H1 had to match them word for word. Now a new
  scripted check, `arabic_register`, fails colloquial words (عشان، إزاي، اللي، مش، كده، بكام ...) in the
  headings, body, FAQ and meta, leaving the page's own keywords and the client's video labels alone. It is a
  scripted failure, so the writer fixes it before the reviewers run. A sheet title in dialect keeps its
  meaning and keyword with its colloquial words written in Standard Arabic, and the writing rules, the
  agents and the working rules say so.

## Article requests go through the plugin (2026-12-13)

A session took "write the articles in this sheet and upload them to Drive" as a job of its own: it wrote a
brief in /tmp and sent general agents to write the articles, so no niche rule, no writing standard and no
review applied. Three changes keep such requests on the plugin's path.

- **A new entry skill, `write-articles`:** the way in for any request to write a site's articles, from a
  sheet, a list of titles or a topic. It finds the site's own niche folder (or sets one up, one per
  language, never reusing another site's folder), imports the sheet, runs the autopilot and delivers only
  pages whose review passed. The other skills' descriptions point to it for new requests.
- **Hooks:** a request to write a site's articles gets a note naming the skill (`UserPromptSubmit`, never
  blocking), and a general agent (general-purpose, claude, a fork) asked to write an article inside a niche
  folder is refused: articles are written by `content-agent:content-writer`.
- **A team's content plan imports:** a title (H1) column, the keywords in one cell (the main keyword first,
  search volumes in brackets ignored), a keywords cell that starts with a dash read as none, and a language
  column that keeps only the rows in the niche's language. A sheet with a main-keyword column reads exactly as
  before: none of this applies to it. The sheet's row reaches the brief as
  `facts.sheet`: its title is the H1, word for word, and its other columns (CTA text, brand, notes) are facts.
- **Delivery to Google Docs:** `content-agent export <id> --docs` also writes `exports/<id>.docs.md` (the
  editor's table of H1, meta title, meta description and main keyword above the article, each CTA box as HTML
  code to copy) and prints its Drive file reference. The skill uploads it with the Google Drive connector as
  a Google Doc and writes the link into the page's row of the sheet.

## Reference links, two videos and two CTA boxes (2026-12-13)

Switched on per niche by new niche.md settings; a niche without them behaves as before.

- **Reference links (`fact_check.reference_links`):** every verse, hadith or other unit a draft cites links
  once to its exact page (for example `https://quran.com/54/17`, `https://sunnah.com/bukhari:5027`). The fact
  check reads each citation, looks for a link to the same unit anywhere in the draft, and reports a
  `missing_link` with the right URL when there is none or the link points to another unit. These links stay
  when internal links are off, and their sites count as credible sources, not competitors.
- **The CTA map (`cta_box`, `videos`), a new check `standards_media` under `seo-acuity`:** an article carries
  two CTA boxes and two videos: video 1 and the line `[CTA box]` at the end of body H2 number k (half the
  body H2s, rounded up), then `[CTA box]` and video 2 at the end of the hard CTA block. The review fails a
  missing, extra, misplaced or repeated box or video, a video that is not in the niche's library file, and a
  video URL that does not stand alone on its line; it warns when the mid-article pair is more than one H2
  from H2 number k. Hubs, commercial-service pages and strict client templates are left out. The writer
  picks the two videos that fit the page best and, when none fits, frames a general one as a promotion tied
  to the page, never claiming the video shows what its title does not.
- **The export puts the client's HTML box** (the `cta_box` file) in place of every `[CTA box]` line, so the
  exported page carries the box twice, ready to paste.
- **Word caps measure the writing:** a section's `max_words` no longer counts a CTA box or a video (its label,
  description and link), so the hard CTA block keeps its 120-word cap with the second box and video in it.
- `[CTA box]` is an allowed marker, and the heading rules treat it like the CTA box placeholder.

## Heading rules from the team's review (2026-12-13)

Under `seo-acuity` only; the `default` profile and strict client templates are unchanged.

- **A new review check, `standards_headings`:** no colon and no dash that splits a heading (compounds such
  as Step-by-Step and verse references such as 56:79 are fine), numbers written `1.` with no "Step 1" label,
  no heading above a video or a CTA box, the conclusion named "Conclusion" ("الخاتمة"), the FAQ named
  "Frequently Asked Questions About …" with the topic ("الأسئلة الشائعة حول …"), 6 to 9 body H2s (more
  when they are numbered steps; hubs keep their own count), and a warning for an H2 with more than 5 H3s.
  A heading that opens with a question word (How, What …; كيف، ما، هل …) is a real question or worded
  otherwise, in English and Arabic. English niches add Title Case; a non-Arabic niche names Arabic letters.
  Steps written as H3s keep the CTA box and the video out from between them.
- **A how-to's steps are numbered H2s:** `## 1. …`, `## 2. …` from the first H2 after the intro; the CTA
  box and the videos sit at their usual places, even between two step H2s. The format
  check reads the run of steps as one section (`numbered_h2: true`, `min_numbered_h2`), and a run of three
  numbered H2s counts as the featured-snippet list. In such an article a secondary keyword that fits no
  H2 may sit in an H3 or an FAQ question.
- **`brief check`** applies the same text rules to the brief's title, outline and hard CTA heading, and
  asks a how-to outline for its steps as numbered level-2 items. Briefs approved before are not re-checked;
  the writer follows the new rules where an older outline differs. Drafts still in review are sent back
  when a heading breaks a rule.
- **English headings are Title Case** (was sentence case).
- **A question keyword counts without its frame:** the keyword-placement checks (H1, intro, first H2 and the
  paragraph under it, secondary keywords, conclusion, answer-first, the snippet paragraph) also accept the
  keyword without a leading "how to", "what is", "can you", "كيف", "ما هو" and the like, so a step heading
  can read naturally. This only widens what passes.
- **Heading rules beat niche.md and the outline's wording**: the writer keeps the meaning and fixes the form.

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
