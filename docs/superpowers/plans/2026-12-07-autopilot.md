# Autopilot (Mastersheet → Article, two human touches) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn content-agent into a pipeline that starts from a keyword mastersheet, validates it against the SERP, asks the person once per page, and then briefs, writes and reviews on its own — producing answer-first, competitor-length, AIO-ready articles and template-exact money pages, for new and existing pages.

**Architecture:** Everything lands inside `plugins/content-agent` (approach 1 of the spec). New logic goes in focused `contentlib` modules with thin CLI wrappers in `contentlib/cli/`, following the existing pattern (`register(subparsers)`, `UserFixableError`, `make_result`, script-owned JSON files, gates tied to file hashes). Agents and skills are Markdown; the new `autopilot` skill orchestrates existing commands and agents.

**Tech Stack:** Python 3.10+ (scripts), Python 3.9 (guard hook only), pytest, ruff, uv, `openpyxl` (new dependency), DataForSEO through the plugin's existing fetcher/cache/spend.

**Spec:** `docs/superpowers/specs/2026-12-07-autopilot-design.md` (Arabic). Read it fully before any task; section numbers below (§6.x) refer to it. Section 10 lists decisions that are binding.

## Global Constraints

- Run every command from the repo root of the worktree: `<repo root of the worktree>`. Tests: `uv run pytest plugins/content-agent/scripts/tests -q`; lint: `uv run ruff check plugins`.
- Functions < 50 lines, files ≤ 800 lines (aim 200–400), nesting ≤ 4, named constants for every threshold (in `config.py` or the module's top), no `print` debugging.
- Every user-facing error is a `UserFixableError` with the fix in the message; Arabic for report/check text (match neighbors), English for CLI errors (match neighbors).
- TDD: failing test first, then code. Reuse fixtures/kits in `scripts/tests/` (`support.py`, `briefkit.py`, `review_fixtures.py`, `netfakes.py`, `guardkit.py`, `mapkit.py`).
- Thresholds a niche may tune are fields on `config.Thresholds` (so `niche.md` `thresholds:` overrides work and unknown keys fail fast).
- New niche settings are parsed in `niche.py` with the same fail-fast style as `_writing_settings`, stored on `Niche`, and documented in `templates/niche.md`.
- The guard (`hooks/guard.py`) must keep running on Python 3.9; any new human-only command is added to `HUMAN_ONLY`. `approve <anything>` is already human-only.
- Never spend in tests: use `netfakes.py` fakes. Paid commands go through `costs.ensure_approved` with the 50-request rule unchanged.
- The niche-level field for money/informational is `page_role` (values `money`, `informational`) — never `page_kind` (collides with `taxonomy.page_kind()`).
- Commit after each task: `git add <task files>` (never `git add -A`; the worktree has unrelated untracked files) and `git commit -m "<type>: <description>"`. No Co-Authored-By or "Generated with" trailer lines (user rule).

## Review Focus

1. A mastersheet tab whose URL column is shifted (URL under the wrong header, as in the client sample `Memorize`/`Dua`) or whose secondaries mix `|`, `,` and newlines — import must still map every row correctly (Task 6 tests).
2. A person edits `answers.json` after `approve interview:<id>` — `brief finalize` and `review run` must refuse until re-approved (Task 14 tests).
3. A money page whose captured template has a section the draft omits, adds, or reorders — review must FAIL with the section named, and competitor-length / answer-first must not run on it (Tasks 2, 11 tests).
4. A SERP where fewer than 4 pages could be read, or one page is 10× longer than the rest — length target must not collapse or explode (Task 1 tests).
5. A Google Sheet URL that is not shared by link — import must fail with "download it as .xlsx and pass the file", not a stack trace (Task 6 test).

---

## Phase A — Article quality (fixes the two reported problems first)

### Task 1: Length target from the top 10, outliers removed, failing below the median

**Files:**
- Modify: `plugins/content-agent/scripts/contentlib/briefdata.py` (`length_stats`, constants), `plugins/content-agent/scripts/contentlib/config.py` (`Thresholds.brief_top_pages` default 10), `plugins/content-agent/scripts/contentlib/checks.py` (`length_check`)
- Modify: `plugins/content-agent/scripts/contentlib/costs.py` only if the estimate text hardcodes 5
- Test: `plugins/content-agent/scripts/tests/test_briefdata_analysis.py`, `plugins/content-agent/scripts/tests/test_checks.py`

**Interfaces:**
- Produces: `length_stats(word_counts: list[int]) -> dict` with keys `pages, median, min, max, p75, outliers_removed, suggested: {"min_words", "max_words"}`; `checks.length_check(draft, brief, *, enforce_min: bool = True) -> dict`.

- [ ] **Step 1: Write failing tests**

```python
def test_length_min_is_median_after_dropping_outliers():
    stats = length_stats([1000, 1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800, 15000])
    assert stats["outliers_removed"] == 1
    assert stats["median"] == 1400
    assert stats["suggested"]["min_words"] == 1400
    assert stats["suggested"]["max_words"] == 1800  # max(p75=1600, 1400*1.3=1820) → 1820 rounded to 50

def test_length_with_few_pages_keeps_all():
    stats = length_stats([800, 1200])
    assert stats["outliers_removed"] == 0 and stats["suggested"]["min_words"] == 1000

def test_length_check_fails_below_min_and_warns_above_max():
    assert length_check(draft_with_words(900), brief_len(1000, 1300))["status"] == FAIL
    assert length_check(draft_with_words(1400), brief_len(1000, 1300))["status"] == WARN
    assert length_check(draft_with_words(900), brief_len(1000, 1300), enforce_min=False)["status"] == WARN
```

- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_briefdata_analysis.py plugins/content-agent/scripts/tests/test_checks.py -q`
- [ ] **Step 3: Implement.** Constants: `LENGTH_OUTLIER_IQR = 1.5`, `LENGTH_MIN_PAGES_FOR_OUTLIERS = 4`, `LENGTH_HIGH_FACTOR = 1.3`, `LENGTH_STEP = 50`; remove `LENGTH_LOW_RATIO/LENGTH_HIGH_RATIO`. Outliers = outside `[Q1 − 1.5·IQR, Q3 + 1.5·IQR]` (`statistics.quantiles(n=4, method="inclusive")`), only when ≥ 4 pages. `min_words = round_to_step(median)`, `max_words = max(round_to_step(max(p75, median*1.3)), min_words + 50)`. `brief_top_pages` default 10. `length_check`: FAIL below `min_words` when `enforce_min`, WARN above `max_words`, PASS inside; keep Arabic detail `"{words} كلمة"` and add `"الحد الأدنى {min}"` on failure. Update existing tests that asserted the old ratios.
- [ ] **Step 4: Run, expect PASS** (same command, then the full suite).
- [ ] **Step 5: Commit** — `fix: length target from the top 10 without outliers, failing below the median`

### Task 2: Answer-first rule, check and judgment criteria

**Files:**
- Create: `plugins/content-agent/scripts/contentlib/answer_first.py`
- Modify: `contentlib/review.py` (`_run_checks`), `contentlib/checkresult.py` (label), `contentlib/writing_standards.py` (criteria), `contentlib/formats.py` (`FormatSpec.strict: bool = False`, parsed from frontmatter `strict`)
- Modify (text): `skills/write-content/references/standards/seo-acuity.md` §8 + checklist, `skills/write-content/references/general-rules.md` "Answer first", every file in `skills/write-content/references/formats/` and `formats/seo-acuity/` (remove "shortest article that fully answers the intent: never pad" and the "Common failures: an intro that warms up" stays; `guide`: answer paragraph in the intro, steps list stays the first H2), `agents/content-reviewer.md` (the two new criteria)
- Test: `scripts/tests/test_answer_first.py`, `scripts/tests/test_standards_judgments.py`, `scripts/tests/test_formats.py`, `scripts/tests/test_plugin_docs.py` if it pins template text

**Interfaces:**
- Produces: `answer_first.check(draft: Draft, brief: dict) -> dict` (check id `answer_first`); constants `ANSWER_MIN_WORDS = 25`, `ANSWER_MAX_WORDS = 90`; `FormatSpec.strict`.
- Criteria added to `writing_standards` criteria dict: `"answers_directly": (PRESENCE, "the intro's first paragraph answers the main question directly, before any hook")`, `"no_padding": (VIOLATION, "no paragraph repeats a point or fills space without new information")`.

- [ ] **Step 1: Failing tests** (`test_answer_first.py`)

```python
def test_passes_when_first_intro_paragraph_answers_with_keyword():
    md = "# T\n\nTajweed is the set of rules ... (40 words incl. 'what is tajweed')\n\n**What you'll learn**\n- a\n- b\n- c\n\n## ..."
    assert check(parse_draft(md), {"main_keyword": "what is tajweed"})["status"] == PASS

def test_fails_when_intro_opens_with_a_question_hook():
    md = "# T\n\nEver wondered why reciters sound so beautiful?\n\nTajweed is ...\n\n## ..."
    result = check(parse_draft(md), {"main_keyword": "what is tajweed"})
    assert result["status"] == FAIL and "سؤال" in " ".join(result["details"])

def test_fails_when_first_paragraph_too_short_or_without_keyword(): ...
def test_take_away_label_and_list_are_not_the_answer_paragraph(): ...
def test_arabic_keyword_matches_normalized_forms(): ...  # أ/إ/آ, ة/ه, ى/ي
```

Plus in `test_review.py`: a brief whose format is `strict` does not get an `answer_first` result; a non-strict one does.

- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_answer_first.py -q`
- [ ] **Step 3: Implement.** First intro paragraph = first `paragraph` block of `draft.intro` that is not a bold label (`mdparse.is_bold_label`) and not inside the Take Away; reuse the keyword matcher used by `checks.main_keyword_placement` (`_matches`). Fail reasons (Arabic, one per failure): starts with a question (ends with `?`/`؟` or starts with an interrogative from `briefdata.INTERROGATIVES_*`), < 25 or > 90 words, keyword missing. `_run_checks` appends it only when `not spec.strict`. Edit the Markdown rules as listed: the intro **starts** with a 40–60 word direct answer containing the main keyword, then an optional one-line hook/context, then the Take Away.
- [ ] **Step 4: Run, expect PASS** (file, then full suite + ruff).
- [ ] **Step 5: Commit** — `fix: put the answer first and check it in the review`

### Task 3: AIO checks (lead density, sentence length, fact density, structure)

**Files:**
- Create: `plugins/content-agent/scripts/contentlib/aio_checks.py`
- Modify: `contentlib/config.py` (Thresholds fields), `contentlib/review.py` (`_run_checks`, non-strict formats only), `contentlib/checkresult.py` (labels)
- Test: `scripts/tests/test_aio_checks.py`

**Interfaces:**
- Produces: `aio_checks.run(draft: Draft, language_code: str, thresholds: Thresholds) -> list[dict]` → check ids `lead_density` (FAIL/PASS), `sentence_length`, `fact_density`, `structure` (WARN/PASS).
- Thresholds fields: `lead_max_words: int = 60`, `lead_density_min: float = 0.8`, `sentence_words_max_en: int = 20`, `sentence_words_max_ar: int = 25`, `fact_density_min: float = 0.5` (facts per 100 words; a fact = a token with a digit, or a capitalised multi-word name in English).

- [ ] **Step 1: Failing tests**

```python
def test_lead_density_fails_when_fewer_than_80_percent_of_h2_open_short():
    # 5 H2, 3 open with ≤60-word paragraph → 0.6 → FAIL listing the 2 headings
def test_lead_density_ignores_cta_conclusion_faq_sections(): ...  # section markers hard_cta/conclusion/faq/sources
def test_sentence_length_uses_arabic_limit_for_ar(): ...
def test_fact_density_warns_below_threshold(): ...
def test_structure_warns_without_list_or_table(): ...
```

- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_aio_checks.py -q`
- [ ] **Step 3: Implement** with `mdparse.parse_blocks`, `mdparse.has_table`, `mdparse.has_unordered_list`; sentences split on `.?!؟` and Arabic full stop; language from `niche.language_code`.
- [ ] **Step 4: Run, expect PASS** (file, full suite, ruff).
- [ ] **Step 5: Commit** — `feat: add AI-citability checks to the review`

### Task 4: Query fan-out in the brief and its coverage check

**Files:**
- Create: `plugins/content-agent/scripts/contentlib/fanout.py`
- Modify: `contentlib/brief.py` (`_must_cover_problems` accepts `fanout`; error when `briefs/<id>.fanout.json` exists and an entry is missing from the brief), `contentlib/semantic.py` (`fanout` items: judgeable kind, excluded from the existing coverage ratio), `contentlib/review.py` (append `fanout.coverage_check`), `contentlib/config.py` (`fanout_coverage: float = 0.8`), `contentlib/brief_render.py` (render a "أسئلة الـ Fan-out" list), `agents/seo-researcher.md` (after `brief data`, write `briefs/<id>.fanout.json`), `skills/content-brief/references/brief-json.md`
- Test: `scripts/tests/test_fanout.py`, `scripts/tests/test_brief_check.py`, `scripts/tests/test_review.py`

**Interfaces:**
- File `briefs/<page-id>.fanout.json` (agent-written): `{"main_keyword": str, "items": [{"type": one of FANOUT_TYPES, "query": str}]}`.
- `FANOUT_TYPES = ("reformulation", "entity-expansion", "comparative", "temporal", "intent-shifted", "attribute", "local", "follow-up")`.
- `fanout.load(niche, page_id) -> list[dict]` (validates shape; drops items duplicating a PAA question by `textutils.normalize_text` similarity ≥ `briefdata.QUESTION_DUPLICATE_SIMILARITY`); `fanout.coverage_check(draft, brief, accepted: frozenset[str], thresholds) -> dict` (id `fanout_coverage`).
- Brief field: `must_cover.fanout: [{"id": "fo1", "type": str, "query": str, "terms": [str]}]`. `local` may be omitted when the niche has no location relevance (the researcher writes it, the brief may drop it with `"skipped": "reason"`).

- [ ] **Step 1: Failing tests** — shape validation errors name the bad field; PAA duplicates dropped; `brief check` errors when a fanout query has no brief entry; `fanout_coverage` FAILs at 5/8 accepted with threshold 0.8 and lists the missing queries; fanout ids appear in `needs_judgment`.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_fanout.py -q`
- [ ] **Step 3: Implement** as specified; reviewer judgments for fanout ids use the existing `items` array in `judgments.json` (no new judgment shape).
- [ ] **Step 4: Run, expect PASS** (file, full suite, ruff).
- [ ] **Step 5: Commit** — `feat: add query fan-out to the brief and check its coverage`

### Task 5: Snippet and AI Overview facts in `data.json`

**Files:**
- Modify: `contentlib/serp_parse.py` (`Snapshot.featured_snippet_domain`, `featured_snippet_text` from the slim item's `description`; keep cache-compatible defaults), `contentlib/briefdata.py` (`_serp_section` adds `snippet: {"owner", "shape", "text", "ai_overview": bool}`), `contentlib/brief_render.py`
- Test: `scripts/tests/test_serp_parse.py`, `scripts/tests/test_briefdata_analysis.py`

**Interfaces:** Produces `data["serp"]["snippet"]` exactly as above (`owner` without `www.`; `None` values when absent).

- [ ] **Step 1: Failing tests** — parse a fixture with a featured snippet item → owner/shape/text; a cached slim result written before this change still parses (defaults); `ai_overview` true when `"ai_overview"` in features.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_serp_parse.py -q`
- [ ] **Step 3: Implement**; make sure `_slim_item` keeps `description` for `featured_snippet`.
- [ ] **Step 4: Run, expect PASS**.
- [ ] **Step 5: Commit** — `feat: record the featured snippet owner and AI Overview in the brief data`

---

## Phase B — Mastersheet import and validation

### Task 6: Mastersheet reader

**Files:**
- Create: `plugins/content-agent/scripts/contentlib/mastersheet.py`
- Modify: `pyproject.toml` and the inline `# /// script` dependencies at the top of `plugins/content-agent/scripts/content.py` (add `openpyxl>=3.1`); `bin/content-agent` readiness check string (add `openpyxl`)
- Create: `scripts/tests/fixtures/mastersheet/` (small `.xlsx` built in a conftest helper with openpyxl — do not commit the the client sample file)
- Test: `scripts/tests/test_mastersheet.py`

**Interfaces:**
- `@dataclass(frozen=True) class SheetRow: tab: str; row: int; main_keyword: str; secondary: tuple[str, ...]; cluster: str; url: str; client_doc: str; references: tuple[str, ...]; marked_existing: bool; notes: dict[str, str]`
- `read_mastersheet(source: str, domain: str, *, tabs: tuple[str, ...] = (), skip_tabs: tuple[str, ...] = DEFAULT_SKIP_TABS, existing_marker: tuple[str, ...] = DEFAULT_EXISTING_MARKER, fetch: Callable[[str], bytes] | None = None) -> tuple[list[SheetRow], list[str]]` (rows, report lines).
- `DEFAULT_SKIP_TABS = ("redirection", "All old Urls", "Template", "Sheet2", "Writer")`; `DEFAULT_EXISTING_MARKER = ("existing", "existing page", "صفحة موجودة")` (case-insensitive, whole-cell match after strip).

- [ ] **Step 1: Failing tests** (fixture tabs modelled on the client sample):

```python
def test_headers_vary_but_columns_are_found(): # Topic/KW/URLs vs Page/KWs/Live Url
def test_cluster_is_filled_down_until_next_value():
def test_secondaries_split_on_pipe_comma_newline_deduped_without_main():
def test_url_found_in_a_column_other_than_its_header():  # Memorize/Dua shape
def test_google_doc_link_is_client_doc_not_url():
def test_reference_column_urls_are_references():
def test_existing_marker_cell_sets_marked_existing():
def test_rows_without_main_keyword_are_skipped_and_reported():
def test_duplicate_main_keywords_merge_and_are_reported():
def test_csv_input_works():
def test_unshared_google_sheet_url_gives_download_instruction():  # fetch raises / returns HTML login page
```

- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_mastersheet.py -q`
- [ ] **Step 3: Implement.** Header row = first row with ≥ 2 non-empty cells. Main keyword column: header in `("topic", "page", "main keyword", "الكلمة المفتاحية")` (case-insensitive); cluster: `("main", "parent", "main topic")`; secondaries: `("kw", "kws", "keywords")`; references: header starting with `reference`. URL = first cell in the row whose host equals `domain` (strip `www.`), regardless of column. Client doc = first cell containing `docs.google.com/document`. Every other non-empty cell → `notes[header]`. Google Sheet URL → `https://docs.google.com/spreadsheets/d/<id>/export?format=xlsx` via `fetch` (default: `safefetch`), and a non-xlsx response raises `UserFixableError("The Google Sheet is not shared by link. Download it as .xlsx (File → Download) and pass the file path.")`. Split into helpers to respect the 50-line limit.
- [ ] **Step 4: Run, expect PASS** (file, full suite, ruff).
- [ ] **Step 5: Commit** — `feat: read keyword mastersheets with uneven columns`

### Task 7: `content-agent import mastersheet` and the niche settings it uses

**Files:**
- Create: `plugins/content-agent/scripts/contentlib/importer.py`, `plugins/content-agent/scripts/contentlib/cli/import_cmd.py`
- Modify: `contentlib/cli/main.py` (register module), `contentlib/niche.py` (+ `NichePaths.imports`, `NichePaths.import_json`), `templates/niche.md`, `contentlib/validate.py` (`INPUT_COLUMNS` gains optional columns; `read_inputs` keeps working on old files)
- Test: `scripts/tests/test_importer.py`, `scripts/tests/test_niche.py`

**Interfaces:**
- Niche settings (YAML): `page_roles: {money: ["/courses/"], informational: ["/blog/"]}`, `tab_roles: {Courses: money}`, `existing_marker: [..]` (default `DEFAULT_EXISTING_MARKER`), `skip_tabs: [..]`, `skip_urls: ["/"]` (homepage excluded), `page_templates: {"/courses/": "<template-name>"}` (used in Task 11), `cta_codes: {default: "<code>"}`. Fields on `Niche`: `page_roles: dict[str, tuple[str, ...]]`, `tab_roles: dict[str, str]`, `existing_marker: tuple[str, ...]`, `skip_tabs: tuple[str, ...]`, `skip_urls: tuple[str, ...]`, `page_templates: dict[str, str]`, `cta_codes: dict[str, str]`.
- `importer.page_role(row: SheetRow, niche: Niche) -> str | None` (URL path prefix first, then tab, else `None`).
- `importer.run(niche: Niche, source: str, tabs: tuple[str, ...] = ()) -> dict` writes:
  - `keywords-input.csv`: one `main` row per page and `secondary` rows, columns `keyword,type,notes,page_ref` (`page_ref` = `<tab>#<row>`);
  - `imports/mastersheet.json`: `{"source": str, "imported_at": iso, "pages": [{"page_ref", "tab", "row", "main_keyword", "secondary", "cluster", "pillar": tab, "page_role", "url", "url_kind": "existing"|"planned"|null, "client_doc", "references", "notes"}]}`;
  - `reports/import.md` (Arabic: counts per tab, skipped and why, merged, unknown roles).
- CLI: `content-agent import mastersheet <source> [--tabs "A,B"] [--json]` (free; not in guard's PAID list).

- [ ] **Step 1: Failing tests** — niche settings parse + fail fast on wrong types; role by URL beats tab; homepage URL skipped; marked row → `url_kind: existing`, unmarked with URL → `planned`; re-import is idempotent (same output bytes); old `keywords-input.csv` without `page_ref` still reads.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_importer.py -q`
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run, expect PASS** (file, full suite, ruff, `claude plugin validate .` if available).
- [ ] **Step 5: Commit** — `feat: import a keyword mastersheet into the niche`

### Task 8: Main-keyword candidates from outside the sheet

**Files:**
- Create: `plugins/content-agent/scripts/contentlib/candidates.py` (port of `~/Desktop/skills/serp-intent-analysis/scripts/mainkw.py` logic; read that file and its tests first)
- Modify: `contentlib/validate.py` (`run` / `estimate` include candidate SERPs; record field `main_keyword_candidate`), `contentlib/costs.py` (estimate line for candidates)
- Test: `scripts/tests/test_candidates.py`, `scripts/tests/test_validate_cmd.py`

**Interfaces:**
- `candidates.propose(record: dict, limit: int = CANDIDATES_PER_KEYWORD) -> list[str]` — phrases shared by ≥ `ANGLE_MIN_TITLES` top-10 titles plus related searches, normalized, not equal to the keyword; `CANDIDATES_PER_KEYWORD = 2`.
- `candidates.decide(keyword: dict, candidate: dict, min_shared: int, tie_ratio: float) -> dict` → `{"candidate", "shared_urls", "volume", "keyword_volume", "title_usage", "replace": bool, "reason": str}`; replace when `shared_urls >= min_shared` (default `Thresholds.min_shared_urls` = 4) and (volume higher, or within `group.VOLUME_TIE_RATIO` and title usage higher). The sheet keyword wins a full tie.
- Record field: `main_keyword_candidate: dict | None` (best replacing candidate or `None`).

- [ ] **Step 1: Failing tests** — replace on overlap 5 + higher volume; keep on overlap 3; tie → title usage; full tie → keep; estimate counts 2 extra SERPs per keyword only for imported rows of type `main`; cached candidate SERPs are not re-bought.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_candidates.py -q`
- [ ] **Step 3: Implement** using the plugin's `Fetcher` (`missing_serps`, `serp_entry`), volumes through the existing metrics path, overlap through `group.result_urls`.
- [ ] **Step 4: Run, expect PASS**.
- [ ] **Step 5: Commit** — `feat: propose a better main keyword when the SERP is built around another`

### Task 9: Validation decisions — exceptions only

**Files:**
- Modify: `contentlib/decisions.py` (`VALIDATION_COLUMNS` + `needs_review`, `review_reason`), `contentlib/validate_report.py` (fill both; pre-fill `decision` with the suggestion for rows that do not need review **only when the niche has `imports/mastersheet.json`**; report starts with the exceptions table), `contentlib/validate.py` (`finalize` passes the import page to the flags)
- Test: `scripts/tests/test_decisions.py`, `scripts/tests/test_validate_cmd.py`

**Interfaces:**
- `decisions.review_reasons(row: dict, import_page: dict | None) -> list[str]` returning any of `REVIEW_KEYWORD_CHANGED = "main_keyword_changed"`, `REVIEW_ROLE_MISMATCH = "role_vs_serp"` (money vs informational SERP intent, or the reverse), `REVIEW_MERGE = "shares_serp_with"`, `REVIEW_MIXED = "mixed_serp"`, `REVIEW_ROLE_UNKNOWN = "role_unknown"`.

- [ ] **Step 1: Failing tests** — each reason triggers alone; a clean imported row gets `needs_review=no` and a filled `decision`; without an import file nothing is pre-filled (old behaviour); the approved-plan reader accepts pre-filled decisions.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_decisions.py -q`
- [ ] **Step 3: Implement**. Money ↔ intent: `money` expects `commercial`/`transactional`, `informational` expects `informational`.
- [ ] **Step 4: Run, expect PASS**.
- [ ] **Step 5: Commit** — `feat: show only the validation rows a person must decide`

### Task 10: `content-agent map from-import`

**Files:**
- Create: `plugins/content-agent/scripts/contentlib/mapimport.py`
- Modify: `contentlib/cli/map_cmd.py` (subcommand), `contentlib/gates.py` (`record_auto(paths, gate, by_reason) -> dict` writing the same record shape with `"auto": true`), `contentlib/maprows.py` (`MAP_COLUMNS` + `page_role`, `planned_url`, `client_doc`), `contentlib/mapbuild.py` (carry the new fields; marked rows → status `needs_rewrite`), `templates/topical-map.schema.json` (`page_role`, `planned_url`, `client_doc`, `references`), `hooks/guard.py` only if a test shows `map from-import` is blocked
- Test: `scripts/tests/test_mapimport.py`, `scripts/tests/test_mapbuild.py`, `scripts/tests/test_guard_shell.py`

**Interfaces:**
- `mapimport.rows_from_import(niche: Niche) -> list[dict]` — map.csv rows: pillar = tab, cluster = sheet cluster (slugged ids via `mapdraft.unique_id`), main keyword = approved (possibly replaced) keyword, merged pages dropped with the survivor keeping `references` of the loser; survivor = the page whose URL ranks best in its SERP, else the first in the sheet.
- `mapimport.run(niche: Niche) -> dict` — requires gate `validation` and `imports/mastersheet.json`; writes `decisions/map.csv`; calls `gates.record_auto(paths, "map", "auto (validation approved by <name>)")`; then `mapbuild.build_map(niche)` and saves; returns summary incl. `redirects: [{"from", "to"}]` for merged live pages.
- CLI: `content-agent map from-import [--json]`.

- [ ] **Step 1: Failing tests** — refuses without validation approval; marked page → `needs_rewrite` + `existing_url`; unmarked URL → `planned_url`; merge produces one page + one redirect suggestion; the auto map record is invalidated (like any approval) if `map.csv` is edited afterwards; the guard allows `content-agent map from-import` and still denies `approve map`.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_mapimport.py -q`
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run, expect PASS** (file, full suite incl. guard tests on the system `python3`).
- [ ] **Step 5: Commit** — `feat: build the topical map straight from an approved mastersheet`

---

## Phase C — Money templates and updating live pages

### Task 11: Page templates for money pages

**Files:**
- Create: `plugins/content-agent/scripts/contentlib/pagetemplate.py`, `plugins/content-agent/scripts/contentlib/cli/template_cmd.py`
- Modify: `contentlib/gates.py` (`template:<name>` → file `formats/<name>.md`), `contentlib/formats.py` (resolve a money page's format from `niche.page_templates` by URL prefix; parse `strict`, section `min_items`/`max_items`), `contentlib/sectioncheck.py` (`min_items`, `max_items` check types), `contentlib/checks.py` (`exact_sections(draft, spec) -> dict`), `contentlib/review.py` (strict formats: add `exact_sections`, `length_check(enforce_min=False)` skipped entirely, no `answer_first`/AIO), `contentlib/briefdata.py` (money page without a mapped template → warning `no_template`), `contentlib/cli/main.py`
- Test: `scripts/tests/test_pagetemplate.py`, `scripts/tests/test_checks.py`, `scripts/tests/test_formats.py`, `scripts/tests/test_gates.py`

**Interfaces:**
- `pagetemplate.capture(html: str, name: str, margin: float = TEMPLATE_WORD_MARGIN) -> str` returns the Markdown of `formats/<name>.md`: frontmatter `id`, `label`, `snippet_target: none`, `strict: true`, `sections` (each: `id` slug, `label` = heading text, `required: true`, `placement: body`, `checks: [{type: max_words, value}, {type: min_items, value}, {type: max_items, value}]`), plus a body listing each section's purpose placeholder for the person to edit. `TEMPLATE_WORD_MARGIN = 0.2`.
- Section extraction: each H2 (or, when the page has < 3 H2, each element with an H3 that starts a visual block per `htmlscan.scan`) starts a section; items = H3/`li`/card headings inside it.
- `checks.exact_sections(draft: Draft, spec: FormatSpec) -> dict` (id `exact_sections`): compares the draft's `<!-- section: id -->` markers in order with `spec.sections`; details name missing, extra and out-of-order ids.
- CLI: `content-agent template capture <url> --name <name> [--approve-cost]` (one paid page via the fetcher; add to guard `PAID` if the guard tracks paid commands by name), `content-agent template list`.
- Human: `! content-agent approve template:<name> --by "<name>"`; `formats.load_format` refuses an unapproved template with the approve command in the message.

- [ ] **Step 1: Failing tests** — capture from an HTML fixture of a course page (hero, features with 3 cards, pricing, FAQ) yields 4 sections with item counts and word limits; `exact_sections` FAILs on missing/extra/reordered markers and PASSes on exact; strict review has no `answer_first`, `lead_density`, `length`; unapproved template refused; URL-prefix mapping picks the template; template gate invalidated when the file changes.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_pagetemplate.py -q`
- [ ] **Step 3: Implement**; the draft for a template page uses the existing marker syntax (spec §10): marker line + H2 per section, items as H3 or bullets.
- [ ] **Step 4: Run, expect PASS** (file, full suite, ruff).
- [ ] **Step 5: Commit** — `feat: capture money-page templates and hold drafts to their sections`

### Task 12: Updating a live page

**Files:**
- Modify: `contentlib/briefdata.py` (`current_page` for pages with `existing_url`: one extra paid read, cached; included in `_plan` cost), `contentlib/brief.py` (for `needs_rewrite` pages every outline item has `action` in `("keep", "rewrite", "new")`), `contentlib/brief_render.py`, `contentlib/export.py` (header line "تحديث للصفحة: <url>"), `agents/content-writer.md` (read `current_page.text_path`, keep slug/URL, honour `action`), `agents/seo-researcher.md`
- Test: `scripts/tests/test_briefdata_analysis.py`, `scripts/tests/test_brief_check.py`, `scripts/tests/test_export.py`

**Interfaces:**
- `data["current_page"] = {"url", "words", "median_gap": int (median − words), "answer_first": bool, "headings": [...], "missing_must_cover": [...], "text_path": "briefs/<id>.current.md"}` — `briefs/<id>.current.md` is written by `brief data` (script-owned) with the page's text as Markdown; `answer_first` reuses `answer_first.check` on that text; `missing_must_cover` is filled by `brief check` once the brief exists (store in check output, not data.json).
- Brief outline item: `{"action": "keep" | "rewrite" | "new", ...}` required only when the page status is `needs_rewrite`.

- [ ] **Step 1: Failing tests** — data for a `needs_rewrite` page includes `current_page` with the computed fields (fake fetcher); planned pages do not; brief check errors on a missing `action`; export of a rewrite carries the URL line; cost estimate counts the extra page.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_briefdata_analysis.py -q -k current_page`
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run, expect PASS**.
- [ ] **Step 5: Commit** — `feat: brief and rewrite live pages on their own URL`

---

## Phase D — One question round, then autopilot

### Task 13: `content-agent brief questions`

**Files:**
- Create: `plugins/content-agent/scripts/contentlib/questions.py`
- Modify: `contentlib/cli/brief_cmd.py` (subcommand `questions`)
- Test: `scripts/tests/test_questions.py`

**Interfaces:**
- `questions.for_page(niche: Niche, page: dict, data: dict | None) -> dict` → `{"page_id", "page_role", "update": bool, "facts": {"length", "format", "outline_from", "paa", "fanout", "snippet", "current_page"}, "questions": [{"id", "ask_ar", "suggestion_source", "prefill": str | None}]}`.
- Question ids — informational: `angle`, `information_gain`, `cta`, `sources`, `forbidden`, plus `tone` under seo-acuity, plus `classification_choice` when `data["classification_check"]` needs a person. Money: `template` (prefill: mapped template name or `"wait"` when none), `offer`, `pricing_proof`, `objections`, `source_content` (prefill: the page's `client_doc`), `cta_code` (prefill: `niche.cta_codes["default"]`), plus `tone` under seo-acuity.
- CLI: `content-agent brief questions <page-id> [<page-id> ...] --json` (free; needs `brief data` done for each page, else a clear error naming the page).

- [ ] **Step 1: Failing tests** — informational vs money sets; `classification_choice` only when needed; prefills from niche/map; facts never appear as questions; several page ids → one JSON list in input order.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_questions.py -q`
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run, expect PASS**.
- [ ] **Step 5: Commit** — `feat: list every question for a page in one set`

### Task 14: Interview gate and automatic brief approval

**Files:**
- Create: `plugins/content-agent/scripts/contentlib/interview.py`
- Modify: `contentlib/gates.py` (`interview:<id>` → `briefs/<id>.answers.json`; `interview:all-pending` expands to every page with an answers file and no valid approval), `contentlib/cli/gates_cmd.py` (on `approve interview:<id>`: apply `classification_choice` = `reclassify`/`keep` through the same code `brief reclassify`/`brief keep` use), `contentlib/cli/brief_cmd.py` (`finalize` subcommand), `contentlib/review.py` (`gates.require` for `brief:` already covers it), `hooks/guard.py` (assert `brief finalize` allowed, `approve interview:*` denied — add tests; code change only if a test fails)
- Test: `scripts/tests/test_interview.py`, `scripts/tests/test_gates.py`, `scripts/tests/test_guard_shell.py`

**Interfaces:**
- `briefs/<id>.answers.json` (agent-writable): `{"page_id", "answers": {<question id>: str}, "asked_at", "answered_by_message": str}`; `interview.check_shape(niche, page_id) -> list[str]` (precheck registered for gate `interview`: every question id from `questions.for_page` answered).
- `interview.finalize(niche: Niche, page_id: str) -> dict` — requires a valid `interview:<id>` approval; runs `brief.check`; refuses on errors; compares human fields to answers (`information_gain`, `angle`, `cta`, `tone`, `conversion.offer`, `conversion.cta_button`, `conversion.objections`, `source_content`, `sources`, `forbidden`) — each brief value must contain the answer text (normalized) — and lists mismatches; on success `gates.record_auto(paths, f"brief:{page_id}", f"auto (interview approved by {name})")`, renders the brief, and moves the page to `briefed` like `_mark_briefed`.
- CLI: `content-agent brief finalize <page-id> [--json]`.

- [ ] **Step 1: Failing tests** — finalize refuses without interview approval; refuses when answers changed after approval; refuses on a brief mismatch naming the field; succeeds and `review run` then accepts the brief; `approve interview:all-pending` approves exactly the pending ones; reclassify choice applied on approval; guard denies the model `approve interview:x` and allows `brief finalize`.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_interview.py -q`
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run, expect PASS** (file, full suite incl. guard on system `python3`).
- [ ] **Step 5: Commit** — `feat: approve the interview once and let a passing brief approve itself`

### Task 15: The `autopilot` skill, agent updates and docs

**Files:**
- Create: `plugins/content-agent/skills/autopilot/SKILL.md`, `plugins/content-agent/skills/import-mastersheet/SKILL.md`
- Modify: `agents/seo-researcher.md` (fanout file, current page), `agents/content-writer.md` (answer first, depth over brevity, template pages, rewrite actions), `agents/content-reviewer.md` (fanout items, new criteria), `skills/content-brief/SKILL.md` (point to `brief questions` / one message), `skills/setup-niche/SKILL.md` (new settings; offer to add `"Bash(content-agent *)"` to the project's `.claude/settings.json` with the person's OK), `README.md` (workflow table + autopilot), `CHANGELOG.md`, `docs/dev/DESIGN.md` (new contracts: import json, answers json, fanout json, template formats, auto gates)
- Test: `scripts/tests/test_plugin_docs.py`, `scripts/tests/test_plugin_files.py` (extend for the new skills: frontmatter, every `content-agent` command named in skills exists in the CLI)

**Interfaces (skill behaviour, binding):**
- `autopilot` input: page ids, `--tab <tab>`, `--cluster <id>`, or `--next N` (planned + needs_rewrite by map priority).
- Order per batch: researcher (`brief data` + fanout) for each page → `brief questions` → **one** message with all pages' questions, each with its suggested answer and the facts as statements → wait → write `answers.json` per page → ask the person for the single line `! content-agent approve interview:all-pending --by "<name>"` → per page: write brief JSON, `brief check` (fix and retry ≤ 2), `brief finalize` → dispatch writer → `review run` → reviewer + fact-checker in one message → `review finalize` → on `revise` loop until `max_review_rounds` → `export` → final report table (status, words vs median, failing checks, dropped claims, export path).
- Allowed stops only: the questions message, a cost approval above the request limit, an unfixable error. `escalate` is reported, not a stop.
- `import-mastersheet` skill: `import mastersheet` → `validate run --estimate` → (cost approval if needed) → `validate run` → `validate report` → show exceptions → person runs `! content-agent approve validation --by "<name>"` → `map from-import` → report redirects and next step (autopilot).

- [ ] **Step 1: Failing tests** — plugin docs tests list `autopilot` and `import-mastersheet`; every command string in the new skills resolves in `build_parser()`.
- [ ] **Step 2: Run, expect FAIL** — `uv run pytest plugins/content-agent/scripts/tests/test_plugin_docs.py plugins/content-agent/scripts/tests/test_plugin_files.py -q`
- [ ] **Step 3: Write the skills and doc changes**.
- [ ] **Step 4: Run, expect PASS**; `claude plugin validate .` if available.
- [ ] **Step 5: Commit** — `feat: add the autopilot and mastersheet skills`

### Task 16: End-to-end on a the client sample sample (verification, small real spend)

**Files:**
- Create: `examples/client-sample/niche.md` (en, US location unless the person says otherwise, `writing_standards: seo-acuity`, `page_roles`/`tab_roles` per spec), a 6-row `.xlsx` cut from `~/Downloads/the client sample Master Sheet.xlsx` (2 Courses rows, 4 blog rows; mark one blog row and one course row `existing`)
- Output: `.superpowers/e2e/client-report.md` (not committed)

- [ ] **Step 1:** Run the import-mastersheet flow with `--estimate` first; report the estimate to the controller and stop for the person's cost OK if above the limit.
- [ ] **Step 2:** Capture one course template; the person approves it.
- [ ] **Step 3:** Autopilot on 3 informational pages (2 new, 1 existing) and 1 money page (existing).
- [ ] **Step 4:** Verify and record: human touches = validation, template, one interview line, final read; every informational draft ≥ brief `min_words`; `answer_first` PASS; money draft `exact_sections` PASS; total spend from `content-agent status`.
- [ ] **Step 5:** Commit only the example niche config and sample sheet — `test: add a the client sample sample niche for the autopilot flow`
