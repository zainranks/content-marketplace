# Cut the token use of a batch, keep the quality (design)

## Why

A batch of about 50 Scholar articles was heading for 7+ hours and more tokens than the account's limit.
On the other machine the per-page spend split roughly: writer 53%, brief 23%, reviewer 11%,
fact-checker 10%, scripts 4%; pages took 2-3 review rounds. The person asked for a faster, cheaper run
with no loss of quality.

## What the code showed

- Every agent reads its inputs one file at a time. Each read is a turn, and each turn sends the whole
  conversation again. The writer reads the brief twice (`brief.json` and the rendered `brief.md`,
  about 22K characters each on Scholar), then the template, niche.md (11K) and the rules (24K).
- A revision dispatches a fresh writer that reads everything again.
- `review run` already knows most failures (length, headings, keyword placement, ...) before any
  agent judges, but the reviewer and the fact-checker still run on a draft that cannot pass.
- Round 2 and 3 re-judge and re-check the whole article, even the sections that did not change.
- Under the autopilot, the main session writes every brief itself, so its context grows page by page,
  and each brief reads the full research file (35-49K characters, indented JSON).
- No agent sets a model; all run on the session's (most expensive) model.
- Agents re-reading a file they must overwrite (judgments, fact check, brief) is forced by the Write
  tool and costs a turn when it is not planned.

## Goals

- Fewer turns and fewer characters per agent, fewer agent runs per page.
- Same inputs reach every agent (nothing an agent used to read is dropped, except exact duplicates).
- Same checks, same verdict rules, same verification of every quote by the scripts.

## Non-goals and anti-goals

- No change to the review thresholds, the checks, or what counts as a pass.
- No cheaper model for the writer, the brief or the content reviewer.
- A pack never replaces a file the agent writes or edits (the Edit/Write tools need a real Read).

## Approaches considered

1. **Instructions only** (tell agents to read in one message, skip duplicates): no code, but the
   duplicate brief, the indented research file and the round-2 scope stay, and nothing is testable.
2. **Packs built by a script, plus a scripted pre-check and focused later rounds** (chosen): one command
   assembles each agent's inputs into one file (split in parts under the Read limit); the scripts
   decide which failures are final before any agent runs and which sections changed since the last
   round. Testable, and the verification at finalize is unchanged.
3. **Merge judgments in finalize** (the reviewer writes only new judgments, the script merges the old
   ones): saves more output, but changes finalize's contract. Left for later.

## Design

### `content-agent pack <page> --for writer|brief|reviewer|fact-checker [--json]`

Writes `packs/<page>.<role>.md` (or `.<role>.1.md`, `.2.md`, ... when it exceeds the part size) and
prints the paths. Each part starts with a header naming the role, the page and "part i of n"; part 1
says to read every part in one message. Each input is a `##` section with its source path. JSON is
written with one-space indentation; a string longer than the long-string limit is lifted out of the
JSON into its own text block (the Read tool cuts lines over 2000 characters).

- **writer**: the writing rules file, the format template, niche.md, the video library when niche.md
  sets `videos`, the brief JSON (not the rendered duplicate), the live page's text for a rewrite, and
  "what to fix": the scripted failures when the current draft's review is pending, or `review.md`
  when it was sent back (`revise`).
- **brief**: the content-brief reference files (`writing-the-brief.md`, `brief-json.md`), niche.md,
  the research file without `niche_sections` (niche.md is already there) and without the format's
  template body (added as the format template itself), the person's answers, the fan-out, the sheet
  row (`facts.sheet`), the live page's text for a rewrite.
- **reviewer**: the draft hash and round, the writing rules (only when the review has a standards
  judgment), niche.md's body, the brief JSON, the review's checks as `id: status` and its
  `needs_judgment` list, the draft; from round 2, the focus block below.
- **fact-checker**: the draft hash and round, niche.md, the brief JSON, the scripts' `fact_check`
  result, the list of files under `sources/` with their sizes (grep the big ones), the draft; from
  round 2, the focus block below.

Packs live in `packs/`, written by the scripts only (guard).

### Scripted pre-check

`review run` returns `scripted_failures`: every failing check that `review finalize` does not
recompute from the agents' judgments (all except semantic coverage, PAA, fan-out, niche rules,
information gain and the standards judgment). Such a failure makes the round fail whatever the
reviewers say. The autopilot sends these to the writer once per round, runs `review run` again, and
only then dispatches the reviewer and the fact-checker.

### Focused later rounds

`review finalize` keeps a copy of the judged draft: `reviews/<page>.reviewed.md` (scripts only).
From round 2 the reviewer and fact-checker packs carry a focus block, built when that copy matches
the hash of the previous judgments:

- the sections that changed, were added or removed (by section marker, else by heading; also the
  title, front matter and intro);
- for every previous judgment: failed, evidence still in the draft, or evidence gone;
- the rule: keep a judgment whose evidence is still in the draft; judge again what failed, what lost
  its evidence, and every "violation" criterion, niche rule, language and fact issue inside the changed
  sections only; re-check every previous fact-check issue.

The reviewer still writes the full judgments file; finalize verifies every quote as before.

### Agents and skills

- New agent `content-agent:brief-writer` (Read, Grep, Glob, Write, Edit; may write only
  `briefs/*.brief.json`): writes one brief from its pack. The autopilot dispatches one per page in one
  message, runs `brief check` and `brief finalize` itself, and sends problems back to the same agent.
- Writer, reviewer and fact-checker read their pack in one message; they read a file they must
  overwrite or edit in that same message.
- Every fix is a fresh writer with a new pack, which already holds what to fix; its Edits go out in one
  message. (Revised after measuring: a writer continued with SendMessage cost 55% more writer tokens.)
- Every agent keeps the session's model. (Revised after measuring: a Sonnet fact-checker was planned;
  a fact-checker accepted a wrong spelling claim from memory, so no agent moves to a smaller model.)
- `review run --pack` and `review finalize --pack` build the next packs and print a short summary, so
  the session running the pages takes fewer turns with a smaller context. (Added after measuring: that
  session was about 75% of the tokens.)
- The autopilot keeps several pages in flight at once.

## Measured (2026-12-15)

Two Scholar pages, same briefs, same model, headless: 0.5.0 took 576 s, $6.35 at list prices and about
9.4M tokens (one pass in round 3, one escalation); the final version took 303 s, $4.09 and about 5.7M
tokens (both passed in round 2). A blind judge preferred the new toddlers draft (low confidence) and the
old Uthmani draft (medium), the latter for a wrong spelling claim a writer introduced while fixing a
round-1 fact-check error and the round-2 fact-checker accepted; that led to the rule for rewritten
wording and to keeping every agent on the session's model.

## How we know quality held

Re-run trial pages of the Scholar niche (saved research, no DataForSEO spend) with 0.5.0 and with the
new version, from the same approved brief inputs. Compare: total tokens and time per page, review
rounds, the final review result, and the plugin's blind quality check between the two drafts. Release
only if no quality signal is worse.

## Left to the builder

File and function names inside the new modules, the exact part size (under the Read tool's 25K-token
limit for Arabic text) and the long-string limit.
