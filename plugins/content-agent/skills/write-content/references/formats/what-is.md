---
id: what_is
label: ما هو (تعريف)
snippet_target: paragraph
sections:
  - id: definition
    label: تعريف في 40-60 كلمة
    required: true
    placement: intro
    checks:
      - {type: intro_words, min: 40, max: 60}
  - id: explanation
    label: شرح
    required: true
    placement: body
    checks:
      - {type: min_words, value: 80}
  - id: types
    label: أنواع / أمثلة
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 2}
  - id: differences
    label: الفرق عن المفاهيم القريبة
    required: true
    placement: body
    checks:
      - {type: min_words, value: 40}
  - id: faq
    label: الأسئلة الشائعة
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 2}
document_checks:
  - {type: min_h2, value: 4}
---
Format: what-is. The reader wants a clear definition first and understanding second.

Definition (intro): the whole intro is one paragraph of 40-60 words that defines the term in the
pattern "X is a [class] that [what it does or is for]". Put the main keyword in it; the definition is the direct answer, before any hook.
No history, no warm-up, no "in this article". This paragraph is the featured-snippet candidate, so
it must make sense with nothing else around it.

Explanation: how it works or what it consists of, from the simple view to the detailed one. Define
every technical word the first time it appears.

Types or examples: the main kinds or two to four concrete examples, one H3 each, with a sentence on
what makes each one different.

Difference from close concepts: take the neighbouring terms the reader is likely to confuse with it
(the brief's entities help here) and state the difference in one clear sentence each.

FAQ: the selected People Also Ask questions as H3 headings, answered in 2-4 sentences.

Snippet target: the definition paragraph itself, 40-60 words.

Common failures: a definition that is longer than 60 words or starts with the history of the term;
a circular definition that reuses the term; explanation that never gives an example; confusing
neighbouring concepts instead of separating them.

Mark each body section with `<!-- section: id -->` on the line before its heading.
