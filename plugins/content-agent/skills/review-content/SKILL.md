---
name: review-content
description: "Use when a draft is ready to be checked against its brief before it counts as written: structure of the format, semantic coverage, People Also Ask answers, featured snippet, internal links, niche rules, information gain, keyword placement, facts and over-optimisation; also for the next round after a revision, and to export or publish a page that passed. Arabic cues: راجع المقال، مراجعة الدرافت، المقال عدّى؟، انشر المقال."
argument-hint: "[page-id]"
---

# Review a draft

Three reviewers, none of them the writer: the scripts measure everything that can be counted, the
content-reviewer judges what cannot (with quotes the scripts verify), and the fact-checker checks the
facts. The scripts then give the verdict: `pass`, `revise` (back to the writer with the exact list) or
`escalate` (after the niche's maximum rounds, a person decides).

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/references/working-rules.md` once per session and follow it. In short:

- Talk to the person in their language; command, file and field names stay in English.
- Run `content-agent ...`; if the shell does not find it, use `"${CLAUDE_PLUGIN_ROOT}/bin/content-agent"`.
  For a niche other than the working folder, add `--niche "<folder>"` right after `content-agent`.
- Never add `--approve-cost` on your own, never run a person's command (`approve`, `publish`, ...),
  never edit the files the scripts own (`reviews/*.review.json`, `reviews/*.review.md`).
- You never write the judgments or the fact check yourself, and you never edit the draft between
  `review run` and `review finalize`: the verdict is tied to the draft's hash.

## 1. Run the checks

`content-agent review run <page-id> --json`

It needs the approved brief and a draft. It writes `reviews/<page-id>.review.json` and the readable
`reviews/<page-id>.review.md`, and prints the round, the `draft_sha256`, every check, and
`needs_judgment` (what the scripts leave to the reviewer).

| Check | Pass when |
|-------|-----------|
| format structure | every required section present, in order, each passing its own checks |
| semantic coverage | at least 85% of the Must Cover items (niche threshold) |
| PAA questions | every question of the brief answered |
| featured snippet | the shape the brief targets is in place |
| internal links | every link of the brief present |
| niche rules | no violation (reviewer) |
| information gain | present, with a quote (reviewer) |
| main keyword | in the H1, the first 100 words and an H2 |
| fact check | no `error` (scripts, reviewer, fact-checker) |
| over-optimisation | keyword density at most 2.5% (each occurrence of the keyword ÷ words of the body) |
| length | inside the brief's `target_length` (warning only) |
| meta | title ≤ 60 and description ≤ 155 characters (warning only) |
| standards structure | seo-acuity niches only: heading levels, Take Away, closing order, hard CTA, FAQ, conclusion |
| standards style | seo-acuity niches only: banned phrases, paragraph length, numbering, markers, term usage |
| standards judgment | seo-acuity niches only: every criterion of the standards judged with quotes (reviewer) |

When the niche has `internal_links: false`, the internal links check passes only if the draft has no
`page:` links, and fails listing them otherwise.

## 2. Dispatch both reviewers in one message

First look at `scripted_failures` in the output of `review run`: failures no judgment can pass (a missing
link, the keyword's place, the length, the headings, ...). When there are any, send them to the writer
first (`content-agent pack <page-id> --for writer` holds the list) and run `review run` again: reviewing a
draft that fails anyway costs two agents for nothing. Do this once per round.

Then run `content-agent pack <page-id> --for reviewer` and `content-agent pack <page-id> --for fact-checker`
(`content-agent review run <page-id> --pack` builds both, and the writer's when the scripts failed),
and send `content-agent:content-reviewer` and `content-agent:fact-checker` together, each with: the niche
folder, the page id, the `draft_sha256` and the absolute paths of its pack. The pack holds the draft, the
brief, niche.md and the review's checks, and from the second round what changed since the judged draft.
The reviewer writes `reviews/<page-id>.judgments.json`, the fact-checker `reviews/<page-id>.factcheck.json`.

## 3. The verdict

`content-agent review finalize <page-id> --json`

It refuses when the draft changed after `review run` (run it again) or when a reviewer's file is
missing or made for another hash (dispatch that reviewer again). Judgments whose quotes are not in
the draft are dropped.

- **pass** — the page is `written`. Tell the person, then `content-agent export <page-id>` writes
  `exports/<page-id>.md`, ready to paste: markers removed, internal links turned into live URLs
  (links to unpublished pages become plain text and are listed). With `--docs` it also writes
  `exports/<page-id>.docs.md` for a Google Doc (the write-articles skill delivers it). Once it is live, the person records
  it: `! content-agent publish <page-id> --url <url> --by "<name>"`. A URL on another domain than
  the niche's is refused until the person adds `--other-domain`; running `publish` again on a
  published page corrects its URL. Pages that link to it are exported again: tell the person to paste
  those new exports over the live pages.
- **revise** — send `reviews/<page-id>.review.md` to the write-content skill for a revision, then a
  new round from step 1.
- **escalate** — the niche's maximum rounds were used. Show the person what keeps failing and let
  them choose: change the brief (content-brief skill), fix the draft themselves, or accept the page
  by hand with `! content-agent map set-status <page-id> written --by "<name>"`.

## Common mistakes

| Mistake | Instead |
|---------|---------|
| Writing judgments in the main conversation | dispatch the content-reviewer |
| Dispatching the reviewers one after the other | both in one message |
| "Fixing" the draft before finalize | finalize first; fixes go through a new round |
| Reading `revise` as a failure of the tool | it is the normal loop: writer, then a new round |
| Publishing for the person | they type `publish` with the live URL |
