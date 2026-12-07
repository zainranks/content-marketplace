---
id: how_to
label: هاو تو (طريقة / خطوات)
snippet_target: list
sections:
  - id: quick_answer
    label: إجابة سريعة
    required: true
    placement: intro
    checks:
      - {type: max_words, value: 90}
  - id: requirements
    label: المتطلبات
    required: true
    placement: body
    checks:
      - {type: min_words, value: 15}
  - id: steps
    label: خطوات مرقمة
    required: true
    placement: body
    checks:
      - {type: min_numbered_items, value: 3}
  - id: common_mistakes
    label: أخطاء شائعة
    required: true
    placement: body
    checks:
      - {type: min_words, value: 30}
  - id: faq
    label: الأسئلة الشائعة
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 2}
document_checks:
  - {type: min_h2, value: 4}
---
Format: how-to. The reader wants to do something and needs the shortest reliable path.

Quick answer (intro): start with a 40-60 word direct answer that states the outcome and the method, with
the main keyword in it; any hook comes after. Say how long it takes or how hard it is when that is known.

Requirements: what the reader needs before starting (tools, access, knowledge, time). A short list
is fine. Do not repeat the steps here.

Steps: a step is an H3 under the steps H2 whose text starts with its number, or an item of an
ordered list. Every step starts with a verb, does one thing, and says how to know it worked. Keep
the order strictly chronological. Use at least three steps; split anything that does two things.

Common mistakes: the errors people actually make and how to avoid or undo each one. Tie every
mistake to a step number.

FAQ: the selected People Also Ask questions as H3 headings, answered in 2-4 sentences.

Snippet target: a numbered list of the steps in the intro or directly under the steps heading, each
item a short imperative sentence.

Common failures: steps that bundle several actions; steps without a result; missing requirements
that the reader only discovers at step four; a how-to that is really an essay about why.

Mark each body section with `<!-- section: id -->` on the line before its heading.
