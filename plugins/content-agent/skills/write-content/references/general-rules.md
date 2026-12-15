# General writing rules (every niche, every format)

The writer reads, in this order: the brief, the format template, the niche's `niche.md`, then these
rules. When they disagree, the earlier one wins: the brief over the template, the template over
niche.md, niche.md over these rules.

## The file

`drafts/<page-id>.md`, nothing else:

```markdown
---
page_id: <page-id>
title: <the brief's title>
meta_title: <the brief's meta_title, at most 60 characters>
meta_description: <the brief's meta_description, at most 155 characters>
---
# <H1: the brief's title>

<intro: before the first H2>

<!-- section: <section id> -->
## <H2 from the brief's outline>
```

- Put `<!-- section: <id> -->` on the line before the heading that starts each section of the format,
  with the section id from the brief's outline. The review finds the sections by these markers.
- Internal links are written `[anchor text](page:<page-id>)`. The export turns them into the real
  URLs. Never write a URL of the site by hand.
- No other HTML, no emoji, no images. Tables and lists in markdown.

## Answer first

- The intro **starts** with a 40–60 word direct answer that contains the main keyword: no question,
  no warm-up before it. Then, optionally, one line of hook or context. The reader who stops after
  the first paragraph has the answer.
- The main keyword appears in the H1, within the first 100 words, and in at least one H2 — in a
  natural sentence, not bolted on.
- The featured-snippet target of the brief decides the shape of that answer:
  - `paragraph`: one paragraph of 40–60 words that contains the main keyword, in the intro or first
    under a heading;
  - `list`: at least three list items in the intro or right under a heading;
  - `table`: a markdown table;
  - `none`: no special shape.

## Cover what the brief asks

- Every Must Cover subtopic, entity and question is in the draft, in words a reader would use.
  The review matches the brief's `terms` word for word: use at least one of them for each item.
- Every People Also Ask question of the brief gets a direct answer (in the FAQ when the format has one).
- Every internal link of the brief is placed, in a sentence where it helps the reader.
- The Information Gain of the brief is the reason the page exists: make it visible, early, and
  specific (a table, a worked example, a checklist, a sourced distinction the others miss).

## Write for a person

- Arabic is always Modern Standard Arabic (الفصحى), simple and clear, never colloquial or Egyptian
  dialect, in the headings, the body, the FAQ and the meta alike. A keyword written in dialect is placed
  exactly as it is; the words around it stay Standard. The review fails colloquial words (عشان، إزاي،
  اللي، مش، كده، دلوقتي ...).
- One idea per paragraph; short paragraphs (2–4 sentences). Headings that say what the section
  answers.
- Concrete over general: examples, numbers with their source, steps that can be followed.
- No filler openings ("في هذا المقال سنتعرف على..."), no empty conclusions, no repetition of the
  question as an answer.
- The keyword is not repeated for its own sake: above 2.5% density (each time the whole keyword
  appears, divided by the words of the body) the review fails the draft.
- Length within the brief's `target_length`: cover the topic in depth (match or exceed the
  competitors' length in the brief) and add only new information, never filler or repetition.

## Truth

- Every fact is either common knowledge or tied to a source the niche accepts. Quotes are copied
  word for word from the source, with the citation the niche asks for.
- No invented statistics, studies, quotes, people or dates. When the brief's sources do not support
  a claim, leave the claim out and say so in your report.
- Do not present a disputed matter as settled: give the positions and their sources.
- What the competitors' pages say is research, not a source to copy: write in your own words.

## Before you hand the draft back

- [ ] Front matter complete; H1 equals the brief's title.
- [ ] Every required section of the format is present, in order, marked with its section id.
- [ ] Main keyword in the H1, the first 100 words and an H2.
- [ ] Featured-snippet shape in place.
- [ ] Every Must Cover item, question and internal link present.
- [ ] Information Gain present and visible.
- [ ] Nothing from the niche's `قواعد صارمة` broken; nothing from `ممنوعات` used.
- [ ] Length within the target.
