# content-agent — design contract

This is the working contract for everyone (human or agent) who writes code in this repo.
`PLAN.md` is the product spec (what and why). This file is the engineering contract (how):
layout, conventions, data formats, the CLI, and who owns which module. If code and this file
disagree, fix one of them in the same change.

## 1. Layout

```
content-marketplace/
├── .claude-plugin/marketplace.json
├── PLAN.md                      product spec
├── docs/                        team docs (Arabic: fact-check.md, ...) + docs/dev (this file)
├── examples/<niche>/            demo niche folders (data only)
├── pyproject.toml               dev environment: uv, pytest, ruff
└── plugins/content-agent/
    ├── .claude-plugin/plugin.json
    ├── .mcp.json                DataForSEO MCP server, pinned version; DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD from env
    ├── bin/content-agent        launcher: uv run --script scripts/content.py "$@" (python3 fallback)
    ├── hooks/                   hooks.json, run-guard.sh, guard.py + guard_shell.py + guard_globs.py (section 8)
    ├── agents/                  seo-researcher, content-writer, content-reviewer, fact-checker
    ├── references/working-rules.md   the rules every skill and agent follows
    ├── skills/<skill>/SKILL.md  (+ scripts/, references/): setup-niche, validate-keywords,
    │                            build-topical-map, gap-analysis, content-brief, write-content,
    │                            review-content, coverage-audit, content-status
    ├── templates/               niche.md, brief.md, topical-map.schema.json
    └── scripts/
        ├── content.py           CLI entry (PEP 723 inline deps)
        ├── contentlib/          the library (all logic lives here)
        │   └── cli/<group>_cmd.py   one file per command group, `register(subparsers)`
        └── tests/test_*.py
```

Rule from the plan: **nothing niche-specific inside the plugin.** Niche words, patterns,
corpora and custom page types live in the niche folder (`niche.md`, `formats/`, `sources/`).

## 2. Conventions (binding)

- Python ≥ 3.10, `from __future__ import annotations`, type hints on every signature.
- Value objects are frozen dataclasses. JSON documents are plain dicts; functions return a
  **new** dict/list, they never mutate their inputs.
- Functions < 50 lines, files 200–400 lines (800 max), nesting ≤ 4. No magic numbers: shared
  constants go in `contentlib/config.py`, module-local ones at the top of the module.
- **No `print()`**. CLI output goes through `contentlib.cli.common.emit / emit_json / warn`.
- **Static imports only.** Never load a module by a computed name at runtime; write a normal
  `import` statement at the top of the file.
- Errors: raise `UserFixableError` (exit 2) with a message that says how to fix the input;
  `ApprovalRequired` (3) for paid runs above the threshold; `AccountError` (4);
  `GateNotApproved` (5). Never swallow exceptions silently. `cli/main.py` turns any
  `ContentError` into `ERROR: <message>` on stderr + its exit code.
- External data (CSV rows, JSON files, API responses, YAML) is validated where it enters.
- No network in tests. DataForSEO goes through `DfsClient(transport)`; tests pass a fake
  transport or a fake client object. Page fetches go through an injectable callable.
- No secrets in the repo. Credentials come from env vars (`dfs.load_credentials`); when those are not
  set, from the `env` of the `dataforseo` MCP server in the member's own `~/.claude.json` (the same
  account that member's MCP already uses). They are never printed or written anywhere.
- TDD: write the test, watch it fail, implement, watch it pass. Tests live in
  `plugins/content-agent/scripts/tests/test_<module>.py`. Run with `uv run pytest <file>`;
  lint with `uv run ruff check <files>` (line length 120).
- Languages: CLI messages (stdout/stderr) are English — agents relay them. Human-facing
  files (`reports/*.md`, `briefs/<id>.md`, `reviews/<id>.review.md`) are Arabic in the style
  of PLAN.md, keeping technical tokens in English (decision values, type/format ids, column
  names). CSV headers are English.
- CSV files are written with `store.write_csv` (UTF-8 with BOM so Excel opens Arabic right).

## 3. Core library (already written — read the source before using it)

| Module | What it gives you |
| --- | --- |
| `errors` | `ContentError`, `UserFixableError`, `ApprovalRequired`, `AccountError`, `GateNotApproved` |
| `taxonomy` | `INTENTS`, `CONTENT_TYPES`, `OBSERVED_ONLY_TYPES`, `CONTENT_FORMATS`, `DEFAULT_FORMAT`, `TYPES_WITH_FORMATS`, `STATUSES`, `STATUS_TRANSITIONS`, `PAGE_ROLES`, `intent_for()`, `page_kind()` (`type/format`, or the bare type for types without formats) |
| `config` | shared constants + `Thresholds` (frozen; overridable from `niche.md`) |
| `store` | `now_iso`, `today_iso`, `days_since`, `read_text/write_text` (atomic), `read_json/write_json`, `read_csv/write_csv`, `append_jsonl/read_jsonl`, `split_front_matter` |
| `textutils` | `normalize_text`, `tokens`, `content_tokens`, `stem`, `word_count`, `phrase_match` (`exact`/`partial`/`none`), `similarity`, `slugify_ascii`, `normalize_url`, `host_of`, `registered_domain`, `is_arabic` |
| `niche` | `load_niche(root) -> Niche`, `find_niche_root`, `NichePaths` (every file location) |
| `dfs` | `DfsClient` (serp, keyword_overview, ads_search_volume, ranked_keywords, domain_gap, content_parsing, balance, labs_languages), `default_client()` |
| `cache` | `Cache(root).get/put/key` with TTL (kinds: serp, overview, onpage, labs) |
| `spend` | `record()`, `summary()` on `spend.jsonl` |
| `costs` | `CostPlan`, `estimate_*`, `ensure_approved(plan, approved, threshold)` |
| `mapio` | `load_map`, `save_map`, `validate_map`, `iter_pages`, `find_page`, `update_page`, `set_status` (transition machine + history), `add_note` (a history entry that keeps the status) |
| `reading` | a stored classification against a fresh SERP reading: `compare()` → `same / changed / unsettled / unclear`, `stamped()`, `snapshot()`, `never_measured()`, `observed_before()`, `observed_now()`, `kind_of()` (see 5.3) |
| `applied` | `record(niche, step)`, `is_due(niche, step)` for `map_draft`, `map_build`, `gap_promote`: which approved file a step last ran on (`runs/applied.json`) |
| `gates` | `approve`, `approval`, `require`, `all_approvals`, `register_precheck`, `run_precheck` |
| `decisions` | decision tokens, validation CSV parsing, `approved_pages(niche)`, `approved_plan(niche, gate, existing)` |
| `draftfmt` | draft conventions: `page:` links and section markers |
| `cli.common` | `emit`, `emit_json`, `warn`, `niche_from_args`, `split_csv_arg` |

`NichePaths` is the only place that knows file locations. Add a property there instead of
building paths by hand.

## 4. The niche folder (data)

```
<niche>/
  niche.md                       config (YAML front matter) + writing rules (markdown sections)
  keywords-input.csv             keyword,type(main|secondary),notes
  inventory.csv                  existing site pages: url,slug,title,lastmod
  topical-map.json               written ONLY by the CLI (see "Who writes the map" below)
  spend.jsonl                    one line per paid API call
  serp-cache/<kind>/<key>.json
  formats/<id>.md                niche-specific format templates (same file format as the plugin's)
  sources/                       fact-check corpora
  decisions/validation.csv       human gate "validation"
  decisions/suggestions.csv      PAA / related suggestions
  decisions/map.csv              human gate "map"
  decisions/gap.csv              human gate "gap"
  decisions/calibration.csv      manual labels for the calibration (plan §5.7)
  decisions/blind-eval.csv       a person's blind ratings (`eval blind-pack` writes the empty sheet)
  decisions/approvals.json       written ONLY by `approve` (run by a human)
  runs/validation/records.json   machine state of the last validation run
  runs/validation/overrides.json agent/human classification overrides
  runs/gap/records.json          machine state of the last gap run (same shape + anchors, found, competitors)
  runs/gap/overrides.json        agent/human classification overrides for gap keywords
  runs/gap/placements.json       who gave each new page its pillar/cluster, and why (`gap place`)
  runs/gap/dismissed.json        gap keywords a person dropped: never proposed again
  runs/calibration/result.json
  runs/applied.json              which approved file `map draft`, `map build`, `gap promote` last ran on
  runs/coverage/audit.json       the last coverage audit (5.9); keeps the last SERP re-check's findings
  runs/evals/key.json            which blind item is which draft, sealed (base64): nobody opens it before scoring
  runs/evals/result.json         the blind eval's score
  reports/validation.md · classification.md · calibration.md · gap.md · coverage.md · blind-eval.md
  briefs/<id>.data.json · <id>.brief.json · <id>.md
  drafts/<id>.md
  reviews/<id>.review.json · <id>.judgments.json · <id>.review.md
  exports/<id>.md
  evals/reference/*.md           articles written by people, the yardstick of the blind eval
  evals/blind/item-NN.md         the shuffled, unlabeled pack a person rates
```

**Who writes the map.** Only `mapio.save_map`, reached from: `map build`, `map set-status`, `gap promote`, `approve brief:<id>` (planned / needs_rewrite → briefed), `brief data` (records a SERP reading that needs no decision), `brief reclassify`, `brief keep`, `review finalize` (briefed ↔ written), `publish`, `coverage audit --recheck-serp` (readings, published → needs_rewrite) and `coverage keep`.

## 5. Data contracts

### 5.1 Validation record (`runs/validation/records.json`)

```json
{"generated_at": "2026-12-03T10:00:00", "location_code": 2818, "language_code": "ar", "device": "mobile",
 "records": [{
   "keyword": "فضل سورة الملك", "input_type": "main", "notes": "",
   "search_volume": 5400, "keyword_difficulty": 12, "dfs_intent": "informational",
   "classification": {
     "intent": "informational", "content_type": "blog_post", "content_format": "guide",
     "content_angle": null, "confidence": 0.72,
     "status": "clear",
     "type_shares": {"blog_post": 0.72, "video": 0.16}, "format_shares": {"guide": 0.8},
     "alternatives": [], "top3_type": "blog_post", "low_evidence_share": 0.1,
     "serp_features": ["people_also_ask", "featured_snippet_paragraph"],
     "featured_snippet": "paragraph", "classified_at": "2026-12-03",
     "source": "script", "reasons": ["blog_post holds 72% of the weighted top 10"]},
   "results": [{"position": 1, "url": "https://…", "domain": "…", "title": "…",
                "content_type": "blog_post", "content_format": "guide", "evidence": "strong",
                "signals": ["url:/blog/", "title:دليل"]}],
   "paa": ["…"], "related": ["…"],
   "group": "فضل سورة الملك", "shared_urls_with_head": 10,
   "nearest": {"keyword": "…", "shared_urls": 7},
   "fit": true, "flags": [], "suggested_decision": "keep"}]}
```

- `input_type`: `main` | `secondary` | `paa` | `related` | `gap` | `manual`.
- `classification.status`: `clear` (a type holds ≥ `type_dominance_share`) · `mixed_two` (no
  winner, top two types together > `two_type_mixed_share`) · `mixed` · `uncertain` (too much
  low-evidence weight) · `no_serp`.
- `classification.source`: `script` | `onpage` | `agent` | `human`.
- `featured_snippet`: `paragraph` | `list` | `table` | `null`.

### 5.2 Decisions (`decisions/validation.csv`, `decisions/gap.csv`)

Columns (`decisions.VALIDATION_COLUMNS`): `keyword, input_type, search_volume,
keyword_difficulty, intent, content_type, content_format, content_angle, confidence, status,
group, shared_urls_with_head, flags, suggested_decision, decision, final_type, final_format,
final_angle, reviewer_notes`. Gap files add `competitors, best_rank, pillar_id, cluster_id`.

The human fills `decision` (prefilled with the suggestion, except for mixed rows) and, when
they disagree with the script, `final_type / final_format / final_angle`.

Decision values (plan §4-B), parsed by `decisions.parse_decision`:

| Token in the CSV | kind | Meaning |
| --- | --- | --- |
| `keep` | `keep` | a page of its own (it was a main keyword) |
| `merge → <keyword>` (also `merge -> x`, `merge: x`) | `merge` | secondary keyword of that page |
| `separate page` | `separate` | came in as secondary, the SERP says it needs its own page |
| `different page type` | `different_type` | own page, but not the niche's default type |
| `not a fit` | `not_fit` | the site cannot build this page type |
| `drop (no volume)` / `drop (wrong intent)` | `drop` | out |
| `new` | `new` | suggestions only: add to `keywords-input.csv` |
| `mixed → ✋` | — | suggestion only; a human must replace it before approval |

Page-creating kinds: `keep`, `separate`, `different_type` (`decisions.PAGE_KINDS`).

`decisions.approved_pages(niche, gate="validation") -> list[dict]` resolves the approved file
into page plans (merges folded into `secondary_keywords`, human `final_*` applied):

```python
{"main_keyword": str, "secondary_keywords": [str], "search_volume": int | None,
 "keyword_difficulty": int | None, "source": "input" | "paa" | "related" | "gap" | "manual",
 "notes": str,
 "classification": {"intent", "content_type", "content_format", "content_angle", "confidence",
                    "serp_features", "featured_snippet", "classified_at"}}
```

It calls `gates.require` first, so it raises `GateNotApproved` when the file is not approved.

`decisions.approved_plan(niche, gate, existing) -> ApprovedPlan(pages, joined, dismissed)` is the
same resolution for a file whose merges may point outside it: `existing` holds the normalized main
keywords of pages that already exist, `joined` maps such a page's main keyword to the keywords
merged into it, and `dismissed` lists the keywords that were dropped or marked `not a fit`.

#### The content gap (`decisions/gap.csv`, plan §4-D)

`validate_report.Target` describes one flavour of validation: its gate, files, extra columns and
the command group that works on it. `VALIDATION` is the team's keywords, `gap.GAP` the competitor
keywords. Everything in `validate` that takes a `target` (state, overrides, on-page, queue, groups,
rebuild) works on either run.

- `gap.fetch` buys each competitor's keywords the site does not rank for (Labs Domain Intersection
  with `intersections: false`; on a failed request, Ranked Keywords plus a warning), drops what the
  team already decided on (the map, `map.csv` kept or dropped rows, the input file, the validation
  run, `dismissed.json`), brand searches (`brand_terms` of `niche.md`) and low volumes, keeps the
  strongest `GAP_MAX_PROPOSALS`, then validates them like any keyword.
- The pages of the map are **anchors**: fixed group heads built from the SERP of each page's main
  keyword. A candidate that shares a page's SERP (≥ `min_shared_urls`) and its page type is
  suggested as `merge → <that page's main keyword>`; the rest are new page proposals.
- One cost approval covers the run and nothing is bought before it: an upper bound while the
  competitor data is not cached, the exact number after.
- Extra columns: `competitors`, `best_rank` (measured) and `pillar_id`, `cluster_id` (a person's
  choice, prefilled when a close page exists, kept on a re-run). A row that becomes a page needs a
  `pillar_id` of the map and a `cluster_id` that belongs to that pillar or is new;
  `gap_promote.precheck` refuses the approval until then, and `gap place` writes a checked place.
- `gap_promote.promote(niche, by)` applies the approved file: new pages enter `topical-map.json`
  as `proposed` (source `gap`, role `supporting`), merged keywords join their page, dismissed
  keywords are remembered. The same change is mirrored into `decisions/map.csv`, which reopens the
  `map` gate; the next approved `map build` moves the kept `proposed` pages to `planned` under the
  approver's name. Promote derives everything from the files, so it can be repeated.

### 5.3 Topical map

`templates/topical-map.schema.json` is the contract (plan §6 + `role`, `priority_score`,
`existing_url`, `source`, `notes`, `history`, `keyword_difficulty`, `title`). Statuses and
allowed moves are in `taxonomy.STATUS_TRANSITIONS`. Only `mapio.save_map` writes the file.

**The SERP reading (`classification.serp_observed`).** The map keeps two things apart: the kind of page the team builds (`content_type` / `content_format`) and the kind a clear SERP showed when it was last read (`serp_observed`: `type`, `type/format`, or null when the SERP was not clear or never read). They may differ: a person's `final_type` in validation.csv, a hub, a kind kept on purpose. `reading.compare` is the one comparison behind the brief re-check (plan 4-E step 1) and the Intent Shift audit (plan 5.6), and it always measures against the reading, never against the team's kind:

| Outcome | Meaning | What the scripts do |
| --- | --- | --- |
| `same` | a clear SERP still shows what it showed | record the reading (`reading.stamped`: date, confidence, features) |
| `changed` | a clear SERP shows another kind | nothing in the classification: a person decides |
| `unsettled` | the SERP showed a kind and shows none now | nothing: a person decides |
| `unclear` | it showed none before and shows none now | record the reading (only the date moves) |

Rule: `serp_observed` moves to another kind only through a person's decision (validation approval, `brief reclassify`, `brief keep`, `coverage keep`). A kind typed by hand (`confidence` 0, no reading: a placeholder hub, a row added in map.csv) is set against the SERP the first time it is read. A map written before the field existed counts a measured page as having shown its own kind. `map build` keeps the newest reading of a page that already exists; the row in map.csv decides the kind.

`decisions/map.csv` (human gate "map"), one row per page:
`page_id, main_keyword, secondary_keywords, search_volume, keyword_difficulty, content_type,
content_format, content_angle, intent, confidence, pillar_id, pillar_title, cluster_id,
cluster_title, role, related_pages, existing_url, source, notes, decision`.
List cells use ` | ` as the separator. `role` ∈ `hub | core | supporting`; exactly one `hub`
row per pillar. `decision` ∈ `keep | drop`.

### 5.4 Format template (`formats/<id>.md`)

Lookup order for a page: `<niche>/formats/<id>.md`, `<niche>/formats/<id with hyphens>.md`,
then the plugin's `skills/write-content/references/formats/<id with hyphens>.md`.
The id is the page's `content_format` when its type is in `TYPES_WITH_FORMATS` (blog_post),
otherwise its `content_type` (`service_page`, `hub`, a custom type such as `text_page`).

```markdown
---
id: how_to
label: هاو تو (طريقة / خطوات)
snippet_target: list            # paragraph | list | table | none (used when the SERP shows no snippet)
sections:                       # in the required order
  - id: quick_answer
    label: إجابة سريعة
    required: true
    placement: intro            # intro = before the first H2 · body = its own H2 section
    checks:
      - {type: max_words, value: 80}
  - id: steps
    label: خطوات مرقمة
    required: true
    placement: body
    checks:
      - {type: min_numbered_items, value: 3}
document_checks:
  - {type: min_h2, value: 3}
---
Prose for the writer: what each section must do, how the intro is shaped, the snippet target.
```

Check types: `max_words`, `min_words`, `min_numbered_items` (ordered-list items or numbered
sub-headings), `min_subheadings`, `has_table`, `has_list`, `has_ordered_list`, `has_cta`
(a link or one of the niche CTA phrases), `min_h2` (document level), `intro_words`
(`{type: intro_words, min: 40, max: 60}`), `min_items_same_structure`.

### 5.5 Draft (`drafts/<id>.md`)

```markdown
---
page_id: fadl-surah-al-mulk
title: "فضل سورة الملك: …"
meta_title: "…"
meta_description: "…"
---
# فضل سورة الملك: …

Intro (everything before the first H2).

<!-- section: subtopics -->
## Heading
Text with an internal link: [تفسير سورة الملك](page:tafsir-surah-al-mulk)
```

- Internal links to map pages use `page:<page-id>` as the target (`draftfmt.PAGE_LINK`).
  `export` turns them into real URLs once the target is published.
- A body section of the format is marked with `<!-- section: <id> -->` on the line before its
  heading (`draftfmt.SECTION_MARKER`). Markers are invisible when rendered and are removed by
  `export`. A missing marker falls back to matching the brief's outline heading text.

### 5.6 Brief (`briefs/<id>.brief.json` is the source of truth; `<id>.md` is rendered)

```json
{"page_id": "fadl-surah-al-mulk", "title": "…", "meta_title": "…", "meta_description": "…",
 "main_keyword": "…", "secondary_keywords": ["…"],
 "classification": {"intent": "informational", "content_type": "blog_post",
                    "content_format": "guide", "content_angle": null, "confidence": 0.72},
 "format_id": "guide",
 "featured_snippet_target": "paragraph",
 "target_length": {"min_words": 1200, "max_words": 1800},
 "audience": "…", "information_gain": "…", "cta": "…",
 "outline": [{"level": 2, "text": "…", "section": "subtopics", "notes": "…"}],
 "must_cover": {
   "subtopics": [{"id": "st1", "label": "…", "terms": ["…"]}],
   "entities": [{"id": "en1", "label": "…", "terms": ["…", "spelling variant"]}],
   "questions": [{"id": "q1", "text": "…"}]},
 "internal_links": [{"target": "tafsir-surah-al-mulk", "anchor_hint": "…"}],
 "sources": ["…"], "forbidden": ["…"],
 "serp_references": [{"position": 1, "url": "…", "title": "…", "content_type": "…", "content_format": "…"}],
 "answers": [{"question": "…", "answer": "…"}],
 "created_at": "2026-12-03"}
```

`featured_snippet_target` ∈ `paragraph | list | table | none`. `information_gain` is mandatory.
`briefs/<id>.data.json` is the script's research (SERP, headings, terms, links, format
sections) that the agent curates into the brief. The team-facing copy of this contract is
`skills/content-brief/references/brief-json.md`.

`data.json` → `classification_check` is step 1 of the plan's brief stage:
`{checked, reason, checked_at, outcome, changed, needs_human, map_updated, previous, current, resolved?}`.
`reason` ∈ `refresh | needs_rewrite | unmeasured | stale | fresh` (the SERP is bought again only for
`refresh` and `stale`); `outcome` is `reading.compare`. With `needs_human` (changed or unsettled) the map
is left alone and a person answers: `brief reclassify PAGE --by NAME` adopts the SERP's kind (and writes it
into the page's row of `decisions/map.csv`, which reopens the `map` gate so the next build keeps it), or
`brief keep PAGE --by NAME` stays with the planned kind. Both record the reading and write `resolved`.
Until then the open check is a **problem** of `brief check`, so the brief can be neither rendered nor
approved.

### 5.7 Review (`reviews/<id>.review.json`, `reviews/<id>.judgments.json`, `reviews/<id>.factcheck.json`)

`review run` writes the deterministic part and lists what needs a judgment:

```json
{"page_id": "…", "round": 1, "draft_sha256": "…", "ran_at": "…",
 "checks": [{"id": "semantic_coverage", "label": "Semantic Coverage", "status": "fail",
             "score": 0.78, "threshold": 0.85, "details": ["…"], "missing": ["st3: …"]}],
 "needs_judgment": [{"id": "st3", "kind": "subtopic", "label": "…"}],
 "verdict": "pending", "history": []}
```

Check ids and Arabic labels (the plan's table, in this order):
`format_structure` هيكل الفورمات · `semantic_coverage` Semantic Coverage ·
`paa_questions` أسئلة PAA المختارة · `featured_snippet` استهداف الـ Featured Snippet ·
`internal_links` اللينكات الداخلية · `niche_rules` قواعد النيتش ·
`information_gain` Information Gain موجود ·
`main_keyword_placement` الكيوورد الأساسية في العنوان/المقدمة/H2.
Extra checks: `fact_check` صحة المعلومات · `over_optimization` حشو الكيوورد (occurrences of the whole
keyword ÷ words of the body, so a long keyword's required placements cannot fail it alone) ·
`length` الطول (the body's words against the brief's `target_length`, warning only) · `meta` الميتا
(warning only).
Check `status`: `pass | fail | warn | needs_judgment`. Verdict: `pending | pass | revise | escalate`.

The reviewer agent answers in `reviews/<id>.judgments.json`:

```json
{"draft_sha256": "…",
 "items": [{"id": "st3", "covered": true, "evidence": "an exact quote from the draft"}],
 "niche_rules": {"checked": ["…"], "violations": [{"rule": "…", "evidence": "quote", "fix": "…"}]},
 "information_gain": {"present": true, "evidence": "quote"},
 "language": {"issues": [{"evidence": "quote", "problem": "…", "fix": "…"}]},
 "fact_check": {"issues": [{"claim": "quote", "problem": "…", "severity": "error"}]}}
```

The fact-checker agent answers in its own file, `reviews/<id>.factcheck.json`:

```json
{"draft_sha256": "…", "checked": ["what was checked"],
 "issues": [{"claim": "an exact quote", "problem": "…", "severity": "error | warning", "fix": "…"}]}
```

`review finalize` requires both files, each made for the current draft hash. It trusts a judgment only when its `evidence` quote really is in the draft
(normalized containment, at least `EVIDENCE_MIN_WORDS` words) and the hash matches the draft.
Entities are script-only (a term must match). Sub-topics and questions can be covered by a
verified judgment. Pass → map status `written`. A failed round returns the exact list of
what is missing; after `max_review_rounds` failed rounds the verdict is `escalate`.

### 5.8 Fact check (`niche.md` front matter → `fact_check`)

```yaml
fact_check:
  corpora:
    - id: quran
      file: sources/quran-simple-clean.txt      # one unit per line: <key>|<unit>|<text>
      quote_pattern: "﴿(?P<text>[^﴾]+)﴾"         # how a quote looks in a draft
      citation_pattern: "\\[(?P<name>[^:\\]]+):\\s*(?P<ref>[0-9٠-٩\\-–، ,]+)\\]"
      names_file: sources/surah-names.csv        # name,key
      require_citation: true
  rules:
    - id: hadith-source
      severity: error                            # error | warning
      trigger_patterns: ["قال رسول الله", "في الحديث"]
      require_patterns: ["رواه\\s+\\S+", "متفق عليه"]
      message: "حديث من غير مصدر"
```

`factcheck.run_factcheck(niche, draft_text) -> list[dict]`, each issue
`{"id", "severity", "kind": "misquote|missing_citation|wrong_citation|rule", "message",
"quote", "suggestion"}`. Engine and config are generic; the Quran is only an example.

### 5.9 Coverage audit (`runs/coverage/audit.json`, `reports/coverage.md`)

`{niche, generated_at, summary, coverage, missing_pages, links, stale, intent_shift}`. `intent_shift` is
`{checked: false, due, command}` until a paid re-check has run, then:

```json
{"checked": true, "checked_at": "2026-12-04", "due": 12, "unchanged": 9, "unclear": 1,
 "shifted": [{"id": "…", "keyword": "…", "page_status": "published", "old": "blog_post/guide",
              "new": "service_page", "action": "needs_rewrite", "first_reading": false,
              "reading": {"content_type": "service_page", "status": "clear", "confidence": 0.8, "…": "…"}}],
 "unsettled": [{"id": "…", "keyword": "…", "page_status": "published", "status": "mixed", "reading": {}}],
 "errors": {"keyword": "message"}, "decided": {"page-id": {"decision": "keep", "by": "…", "at": "…"}},
 "command": "…", "estimate": {"requests": 12, "usd": 0.02}}
```

`action`: a published page whose earlier reading changed goes to `needs_rewrite` (plan 5.6); a written
page, or a kind nobody ever set against a SERP (`first_reading`), is `reported` only. A finding is never
recorded as seen by the audit. It is **open** while `reading.compare(page classification, finding.reading)`
is still `changed` or `unsettled` (`coverage_decide.open_findings`), so it closes by itself whichever way
a person answers: `coverage keep PAGE --by NAME` (the page stays as it is; a page the audit moved is
published again), or a new brief with `brief reclassify` / `brief keep`. A free audit (no re-check)
carries the last re-check's section over. Pages are **due** for the re-check when they are written or
published and their reading is `serp_cache_ttl_days` (30) old or more; `--recheck-serp` fetches only those.

### 5.10 Writing-standards profiles (`niche.md` → `writing_standards`, `internal_links`)

`writing_standards: default | seo-acuity` (default `default`) picks the rules every stage uses;
`internal_links: true | false` defaults to `true`, and to `false` under `seo-acuity` (the standards forbid
internal links); an explicit value wins. Both are validated in `niche.load_niche`. Every number, id and
banned phrase lives in `contentlib/writing_standards.py` (`ws`), so brief, templates, checks and reviewer
read one source.

- **Brief** (`brief_standards.py`, `brief_plan.py`): under `seo-acuity` the fields of
  `content-brief/references/brief-json.md` ("Under `writing_standards: seo-acuity`") are validated; the
  render names `plugin: <ws.RULES_FILES[profile]>` and adds the plan, the conversion map and the terms. With
  links off, a non-empty `internal_links` is a problem, the map's planned links are not asked for, `brief
  data` gives `{"enabled": false}` and the coverage audit reports no orphans or missing links.
- **Templates** (`formats.py`): a niche's `formats/<id>.md`, then
  `write-content/references/formats/seo-acuity/<file>`, then the plugin default. The seo-acuity templates
  end with `hard_cta`, `conclusion`, `faq` and an optional `sources`; the writer reads
  `write-content/references/standards/seo-acuity.md`.
- **Checks** (`standards_checks.py`, run by `review._run_checks` after `meta`): `standards_structure`
  (blueprint order, closing sections, bridge paragraphs, Take Away, FAQ, hard CTA, sources rules,
  comparison table, markdown vs manual numbering in Arabic) and `standards_style` (paragraph and FAQ
  answer limits, banned phrases, unknown markers, long bullets, topic and audience terms used); matching
  is on exact normalized phrases. `internal_links` FAILs any `page:` link when links are off.
- **Judgment** (`standards_judgments.py`): `standards_judgment` stays `needs_judgment` until
  `review finalize` reads `judgments.json` → `standards.criteria`, one entry per `ws.CRITERIA` id.
  PRESENCE criteria need a quote to pass; VIOLATION criteria need a quote to fail; counted criteria take
  one quote per item; every quote is verified against the draft; `pass: false` without `fix` is an error.

### 5.11 Autopilot contracts

Workflow: mastersheet → `import mastersheet` → `validate` → `map from-import` → (`brief data`, fan-out file,
`brief questions`, answers, `brief finalize`) → writer → `review run`/`finalize` → `export`. The skills are
`import-mastersheet` and `autopilot`.

- **Import JSON** (`imports/mastersheet.json`, written by `importer.run`): `{"source", "imported_at",
  "pages": [{"page_ref": "<tab>#<row>", "tab", "row", "main_keyword", "secondary": [...], "cluster",
  "pillar", "page_role": "money|informational|null", "url", "url_kind": "existing|planned|null",
  "client_doc", "references": [...], "notes": {...}}]}`. `keywords-input.csv` columns:
  `keyword,type,notes,page_ref`. The same sheet always gives the same files.
- **Fan-out JSON** (`briefs/<id>.fanout.json`, `fanout.py`): `{"main_keyword": "...", "items": [{"type":
  "<one of FANOUT_TYPES>", "query": "..."}]}`. The researcher returns it, the caller saves it; the brief's
  `must_cover.fanout` has one entry per query.
- **Answers JSON** (`briefs/<id>.answers.json`, `interview.py`): `{"page_id", "answers": {"<question id>":
  "<text>"}, "asked_at", "answered_by_message"}`. Question ids come from `questions.for_page`; every asked id
  needs a non-blank answer; `classification_choice` is `reclassify` or `keep`. Compared brief fields per
  role are listed in the `interview.py` docstring.
- **Template formats** (`formats/<name>.md`, `pagetemplate.capture`): the 5.4 format with `strict: true` and
  one section per captured block (`id`, `label`, `required`, `placement: body`, checks `max_words`,
  `min_items`, `max_items`). A person edits the purposes and approves it (`approve template:<name>`).
  On a strict page the draft has, per section, its `<!-- section: <id> -->` marker and its H2, in order;
  `exact_sections` checks that, and the length, answer-first and AIO checks are skipped.
- **Auto gates** (`gates.record_auto`): an approval a script records because a human approval covers it:
  `{"by", "at", "note", "file", "sha256", "auto": true, "requires": {"<gate>": "<sha256 of that approval's
  file>"}}`. `expected_sha256` makes the script refuse if the file changed after it was checked.
  `gates.approval` returns None when the file's hash differs or a required approval is gone or changed.
  `brief finalize` uses it: the brief is approved only while `interview:<id>` is valid, `brief check` is
  clean and the brief matches the answers. Editing the answers afterwards voids both.
- **Validation approval** records input digests; changed inputs mean it must be approved again.

## 6. CLI contract (`content-agent [--niche DIR] <command>`)

Paid commands estimate first; above `approval_request_threshold` (50) requests they exit 3
with the estimate unless `--approve-cost` is passed. Every paid call is cached and recorded
in `spend.jsonl`. `--json` prints machine-readable output for agents.

| Command | Does | Owner |
| --- | --- | --- |
| `niche init` / `niche check` | create / validate a niche folder | core |
| `doctor [--online]` | tools, credentials, account balance, language availability | validate |
| `inventory fetch [--sitemap URL]` · `inventory import FILE` · `inventory match` | existing pages → `inventory.csv`; match to planned pages | map |
| `validate estimate` · `validate run [--approve-cost] [--refresh] [--limit N]` | plan §4-B end to end; `--refresh` buys the SERPs again and retries unknown volumes | validate |
| `validate onpage [--approve-cost]` | tier C signals for uncertain keywords | validate |
| `validate queue [--json]` · `validate set KW --type T [--format F] [--angle A] --by N --reason R` | agent review of uncertain cases | validate |
| `validate classify KW [--refresh] [--json]` · `validate groups [--json]` · `validate report` · `validate promote-suggestions` | single keyword, grouping, rebuild reports, accept suggestions | validate |
| `validate ideas [--seeds N] [--per-seed N] [--estimate] [--approve-cost] [--refresh] [--json]` | plan §9 Labs Related Keywords + Keyword Suggestions around each `main` keyword (2 requests per seed, cached 30 days); ideas at or above `min_search_volume` join `decisions/suggestions.csv` (kept in `runs/validation/ideas.json`) | ideas |
| `validate competitors [--limit N] [--json]` | the domains that rank most often in the stored SERPs (free); stands in for Labs SERP Competitors | validate |
| `calibrate init [--count 50]` · `calibrate score` | plan §5.7 | validate |
| `approve GATE --by NAME [--note T]` · `gates [--json]` | human approvals; GATE is `validation`, `map`, `gap`, `brief:<id>`, `interview:<id>`, `interview:all-pending` or `template:<name>` | core |
| `map draft` · `map build [--allow-remove]` · `map validate` · `map show [--json] [--status S] [--pillar P]` · `map next [--json]` · `map set-status PAGE STATUS --by N [--note T] [--url U]` | plan §4-C | map |
| `export PAGE` · `publish PAGE --url URL --by NAME [--other-domain]` | publish-ready file; record the live URL (another domain only with `--other-domain`; again on a published page corrects the URL) | map |
| `gap estimate` · `gap fetch [--approve-cost] [--refresh] [--limit N]` | plan §4-D: competitor keywords the map lacks, validated against the map | validate |
| `gap onpage` · `gap queue` · `gap set` · `gap groups` · `gap report` | the same review commands as `validate`, on the gap run | validate |
| `gap place KW --pillar P --cluster C --by N --reason R` · `gap promote --by NAME [--json]` | give a new page its place; apply the approved `gap.csv` (pages enter the map as `proposed`) | validate |
| `brief data PAGE [--approve-cost] [--refresh] [--json]` · `brief check PAGE [--json]` · `brief render PAGE` | plan §4-E | brief |
| `brief reclassify PAGE --by NAME [--note T]` · `brief keep PAGE --by NAME [--note T]` | a person's answer to the classification re-check (5.6) | brief |
| `import mastersheet SOURCE [--tabs "A,B"] [--replace] [--json]` | read an agency mastersheet (.xlsx or Google Sheets link) into `keywords-input.csv` and the import files | import |
| `map from-import [--replace] [--json]` | build `decisions/map.csv` from the imported mastersheet and the approved validation (`--replace` overwrites a map.csv a person edited or approved) | map |
| `template capture URL --name NAME` · `template list` | copy the sections of a client service page into a template; a person approves it with `approve template:<name>` | import |
| `brief questions PAGE... [--json]` · `brief finalize PAGE [--json]` | every interview question for the pages (free); check the brief against the approved answers and approve it automatically (§5) | brief |
| `review run PAGE [--json]` · `review finalize PAGE [--by NAME] [--json]` · `review score PAGE [--json]` | plan §4-G | review |
| `factcheck PAGE [--json]` | fact-check a draft | factcheck |
| `coverage audit [--recheck-serp] [--approve-cost] [--json]` | plan §4-H + intent shift (5.9) | coverage |
| `coverage keep PAGE --by NAME [--note T]` | a person's answer to an Intent Shift finding: the page stays as it is | coverage |
| `status [--json]` | dashboard: statuses, gates, spend, next actions | coverage |
| `eval blind-pack [--count N]` · `eval blind-score` | blind rating of drafts | coverage |

Options are written in full: the parser refuses shortened options (`--approve` for `--approve-cost`),
so what the guard reads is what the command does.

Each `cli/<group>_cmd.py` exposes `register(subparsers)` and sets
`set_defaults(handler=fn)`; a handler takes `argparse.Namespace` and returns an int exit code
(or `None` for 0). Handlers stay thin: parse args, call the library, emit.

Commands that record a person's decision under their name are typed by that person and never run by
the model (the plugin's guard hook refuses them): `approve`, `publish`, `map set-status`,
`brief reclassify`, `brief keep`, `coverage keep`.

A module that owns a gate registers its completeness check when it is first loaded:
`gates.register_precheck("map", check)` where `check(niche, gate)` raises `UserFixableError`.

## 7. Module ownership

| Owner | Library modules | CLI file(s) |
| --- | --- | --- |
| validate | `serp_parse`, `signals`, `classify`, `decide`, `group`, `fetcher`, `onpage`, `validate`, `validate_report`, `calibrate`, `gap`, `gap_promote`, `decisions` | `validate_cmd`, `calibrate_cmd`, `doctor_cmd`, `gap_cmd` |
| map | `mapbuild`, `priority`, `links`, `inventory`, `export` | `map_cmd`, `inventory_cmd`, `publish_cmd` |
| review | `mdparse`, `formats`, `checks`, `semantic`, `review` + the format files | `review_cmd` |
| factcheck | `factcheck` | `factcheck_cmd` |
| brief | `briefdata`, `brief`, `brief_recheck`, `brief_render` | `brief_cmd` |
| coverage | `coverage`, `coverage_intent`, `coverage_run`, `coverage_report`, `coverage_decide`, `covmd`, `status`, `status_next`, `evals`, `evals_score`, `evals_report` | `coverage_cmd`, `status_cmd`, `evals_cmd` |
| core | `reading`, `applied` (and the modules of section 3) | `gates_cmd`, `niche_cmd`, `main`, `common` |

Touch only the files you own. If you need something from another owner, use the interface in
this file; if it is missing, say so in your report instead of editing their module.

## 8. The guard (`hooks/`)

A PreToolUse hook (`hooks.json` → `run-guard.sh` → `guard.py`) on Bash, the write tools and the
DataForSEO tools. It keeps four promises:

1. A person's decision is typed by that person: `approve`, `publish`, `map set-status`,
   `brief reclassify`, `brief keep`, `coverage keep` are refused when the model runs them.
2. One agent spends: the DataForSEO tools belong to `seo-researcher`; the paid commands
   (`validate run|onpage|classify`, `gap fetch|onpage`, `brief data`, `coverage audit --recheck-serp`)
   run there or in the main conversation; `--approve-cost` becomes an `ask` to the person.
3. The scripts' files are changed by the scripts: `topical-map.json`, `decisions` (the folder) and
   `decisions/approvals.json`, `spend.jsonl`, `serp-cache/`, `runs/`, `briefs/*.data.json`,
   `reviews/*.review.json`, `reviews/*.review.md`.
4. Nobody grades their own work: content-writer writes `drafts/*.md` only, content-reviewer
   `reviews/*.judgments.json` only, fact-checker `reviews/*.factcheck.json` only, seo-researcher nothing.

`guard_shell.py` reads a command line the way the shell runs it (wrappers, `sh -c`, substitutions,
here-documents, comments, loops, `cd` and subshells, the plugin's wrapper scripts as the commands they
run). `guard_globs.py` expands brace lists and patterns against the files that exist, bounded. A file
counts as named when the line spells it, when a pattern or a brace list reaches it, when it lies below
a folder handed to `rm -r`, `mv`, `ln` or a `find` that changes things, when
a copy lands on its name, or when a folder option (`git -C DIR`) leads to it. Where a content-agent
call cannot be read word for word, the line may not name a person's command. A failure of the reader
or of the matcher judges the line by its words; any other failure of the guard lets the call through
(exit 1), so a broken guard never stops a session.

Limits (documented in `guard.py`): not a sandbox; a command prepared over several steps, a name built
when the line runs, whole-folder work of other programs (`git checkout .`, `git clean`, unpacking an
archive) and patterns beyond the bounds are not seen. Only the plugin's own DataForSEO MCP server
(`mcp__plugin_content-agent_dataforseo__*`) is matched: another DataForSEO MCP server a member installed
can spend without the guard and outside `spend.jsonl`. Matching every DataForSEO server would also block
that member's other projects while the plugin is enabled, so the rule stays with the instructions. That
plugin server also reads its credentials from the environment only (the `~/.claude.json` fallback is the
scripts'). The guard is Python 3.9 and standard library only, because it runs with the machine's own
`python3`.

A content-agent call with a word the line fills in (a variable, `$(...)`, backticks, a pattern, the
input of `xargs`) is refused when that word decides the command, or when the call could be a gated one
(a person's command, a command that takes `--approve-cost`, `map from-import`). The guard does not
evaluate the shell: it asks for the call written plainly. The value of `--niche` is the one exception,
and only when every expansion in the text it stands in is quoted (`--niche "$NICHE"`): an unquoted
`$n` may split into several words, one of them a command.

The guard never works out the value of a variable or a substitution. A file word that holds one, and a
relative file word after a `cd` into one (or into a pattern that does not match exactly one folder),
is refused in two cases:

- The line starts in a niche folder, inside one, or in a folder that holds one.
- The folder its fixed start leads to is a niche folder, lies inside one, or may hold one below it. That
  folder is the word's working folder for `$f`, `/srv/site` for `/srv/site/$f`, and the home folder for
  `$HOME/...` or `~/...`.

The word is also refused when its fixed start holds a pattern, or uses `$HOME` or `~` on a line that
sets HOME. "May hold one below" means the bounded search finds a niche, meets a link to a folder or a
folder it cannot read, or runs out of entries. A folder with more subfolders than the guard looks at
counts as holding a niche. Away from niche folders such words are judged by the names they spell. `xargs` running a program that writes is judged by what a `find`
or `ls` earlier in its pipe lists. When something else feeds it, or when it runs behind a program the
guard does not know, everything below the working folder counts as reached.

### Known limits

The guard blocks the normal and the accidental ways of doing what the workflow keeps for a person or
for the scripts. A model that sets out to hide what it does in shell or in code can still get around
it. The approvals, the cost question and the protected files are a process control that keeps an
honest workflow honest. They are not a security boundary, and the approval records are plain JSON
that anything able to write to the niche folder can forge. Some ways that are known to get through:

- Code in another language that builds a name (`open('topical-' + 'map.json', 'w')`) or globs for it
  (`glob.glob('decisions/a*')`, `Dir.glob("*.json")`). Code that names `runs/` or a protected file is
  refused. Code that names `decisions/` is not, because editing `decisions/*.csv` from code is
  ordinary work.
- A working folder the line computes, from a folder that neither is nor holds a niche
  (`cd $(echo quran/runs) && echo x > state.json` run from the folder above the workspace).
- A variable that climbs out of its word's fixed start: `rm /srv/empty/$f`, with `f` holding
  `../../workspace/quran/topical-map.json`, run from a folder away from any niche. Refusing this too
  would mean refusing every file word with a variable in every project, because the hook runs on all
  Bash calls while the plugin is enabled.
- `xargs` fed by a file list kept elsewhere (`cat list.txt | xargs rm` where the list names files outside
  the working folder), and the output of a command used as a path (`> $(echo topical-map.json)`).
- Whether the expansions of a line are quoted is judged for the whole text, not word by word: one
  unquoted `$x` anywhere makes a `--niche "$NICHE"` in the same text count as unquoted (refused).
- A link whose relative target is counted from the link's folder rather than the working folder, a
  pattern that matches more files than the bounds look at, and work prepared over several tool calls
  (a script written first and run later, a link or a hard link made in one call and written through
  in the next). A hard link to a protected file is refused when it is made in plain words, but the
  Write tool does not check a file's link count.
- `tar -x`, `unzip`, `git checkout .`, `git clean` and other programs that rewrite whole folders.
- `$HOME` and `~` are filled in from the guard's own environment. A line that changes HOME in a way
  the plain-text check misses (an indirect name, `printf -v`, `read`), or a tilde form other than `~/`
  (`~-`, `~+`, `~N`, `~user`), can point a write somewhere the guard did not judge.
- Spending: each paid run is held to the niche's request limit, but nothing adds the runs up. A loop
  of runs each under the limit, with `--refresh`, buys the same results again without a question.
  `spend.jsonl` records every request, so the spend is visible after the fact.
- When the guard itself fails or runs past the hook's time limit, the call goes through: a broken
  guard must not stop a session. The hook prints a one-line note saying why it skipped.
