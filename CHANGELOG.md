# Changelog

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

### Fixed during the first live run (9 Quran keywords, Egypt, mobile)
- Organic results came back as `google.com/goto` redirects: the SERP request now asks DataForSEO to resolve them.
- Google Ads answers Arabic keywords in its own spelling: answers are matched on the normalized spelling.
- `validate run --refresh` also retries the volumes that were unknown.

### Fixed after the final review
- The guard: a pattern Python 3.9 cannot compile no longer lets a call through; brace lists and `$'...'` strings in command words are read the way the shell expands them; code using the library cannot reach the scripts' files by the library's names; a folder copied over a niche is checked.
- A run that stops partway (no credit left, Ctrl-C) keeps and logs every SERP and volume batch it paid for.
- `approval_request_threshold` can be lowered in niche.md but not raised past 50.
