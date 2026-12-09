# The team's writing guide ("إرشادات الكتابة") in the seo-acuity standards

Date: 2026-12-09. Size: a small change to an existing profile (short design).

## Why

The team tried the agent and wrote its review comments into one writing guide (`إرشادات الكتابة`, a
Google Doc: article skeleton, length table, tone, keywords, intro, Take Away, headings, paragraphs,
CTAs, conclusion, FAQ, images, internal and external links, comparison articles, delivery, a master
prompt and seven AI-search rules). That guide becomes the rule set the writer, the content-reviewer and
the fact-checker all work by, next to what they already check.

About 85% of it is already the `seo-acuity` profile (`skills/write-content/references/standards/seo-acuity.md`,
`contentlib/writing_standards.py`, `standards_checks.py`, `standards_judgments.py`, `brief_standards.py`).
This change adds only the differences.

## Decisions (agreed with the person, 2026-12-09)

1. **Intro: the answer first, then the hook.** The guide says to open with a hook (question, statistic,
   story). The agent keeps its 40-60 word direct answer as the first paragraph, then one hook line. The
   guide's own AI rule 1 (define the concept early) supports this. No change to the code.
2. **Length: the guide's table is the floor; the competitors can raise it.**
   | Article type | Floor range |
   |---|---|
   | informational | 1500-2000 |
   | comparison | 1500-2000 |
   | how-to (guide) | 2000-3000 |
   | commercial-service | 800-1200 |
   The brief's `target_length.min_words` is at least the table's minimum. A competitor-based target may
   be longer. A commercial-service page stays at most 1200 words.
3. **Internal links are required.** The seo-acuity profile now has internal links on by default (it was
   off). The review fails a draft with no internal link, unless the map has no other page the draft
   could link to (then the brief says so and the check is skipped with that reason).
4. **Sources: never a competitor.** A link in the Sources section whose domain is one of the niche's
   competitor domains (or a domain that ranks in the brief's SERP for the main keyword) fails the
   review. The writer's rules and the fact-checker say the same: a source is credible (government,
   academic, known organisation) and not a competitor; without one, no source.
5. **The conclusion carries a Take Away message**: what the reader should leave with, plus the main
   keyword again. The content-reviewer judges it with a quote.
6. **The hard CTA stays before the conclusion** (the guide's final tree). No change.
7. **The guide's keyword rules are binding** (as the person restated them): the main keyword in the
   H1, the first H2 and the first lines of the intro; natural distribution without stuffing; with one
   keyword the section headings are H2s; with several keywords each keyword gets its own H2 and its
   headings go under it as H3s; the article answers the search intent.
   **Added by the person after testing (keywords were missing from H2s and from the paragraph under them):**
   - the first H2 (the first section right after the intro) contains the main keyword, and so does the
     first paragraph under that H2 (already checked for the heading; the paragraph is new);
   - every secondary keyword of the brief has its own H2 that contains it, and the first paragraph under
     that H2 contains it too.
   The review fails the draft and names each keyword and the place it is missing from.
8. **Later, not in this change:** delivery as a Google Doc and a plagiarism check.

## My calls (the person can correct them)

- **New niches use seo-acuity by default.** `setup-niche` proposes `writing_standards: seo-acuity`; an
  existing niche keeps what its `niche.md` says.
- The secondary-keyword H2 check matches the keyword or the brief's listed variant in the heading text
  after normalising (same normaliser as the other keyword checks).

## Where it lands

- Writer: `standards/seo-acuity.md` (length table, internal links required, sources rule, conclusion
  Take Away, keyword rules), the format templates under `formats/seo-acuity/` where they name length or
  links, `agents/content-writer.md` if it repeats them.
- Brief: `brief_standards.py` (length floor per article type, internal links on), `content-brief` skill.
- Review: `standards_checks.py` (internal link present, secondary keywords in H2s, competitor source),
  `standards_judgments.py` (conclusion Take Away), `agents/content-reviewer.md`, `agents/fact-checker.md`.
- Setup: `setup-niche` default, `niche-config.md`.
- Docs: CHANGELOG, README feature list.

## Not changing

The answer-first intro, the closing order (hard_cta, conclusion, faq, sources), the paragraph and FAQ
limits, the tones, the banned words, the AI rules already in section 5 of the standards.
