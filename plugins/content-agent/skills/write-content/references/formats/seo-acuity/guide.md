---
id: guide
label: دليل شامل
snippet_target: list
sections:
  - id: steps
    label: المسار خطوة بخطوة (مرقم) مع المتطلبات
    required: true
    placement: body
    checks:
      - {type: min_numbered_items, value: 3}
  - id: subtopics
    label: Sub-topics كاملة
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 3}
  - id: common_mistakes
    label: أخطاء شائعة
    required: true
    placement: body
    checks:
      - {type: min_words, value: 30}
  - id: hard_cta
    label: بلوك الـ CTA (عنوان بفعل أمر)
    required: true
    placement: body
    checks:
      - {type: max_words, value: 120}
  - id: conclusion
    label: الخلاصة
    required: true
    placement: body
    checks:
      - {type: max_words, value: 160}
  - id: faq
    label: الأسئلة الشائعة
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 3}
  - id: sources
    label: المصادر (فقط عند الحاجة)
    required: false
    placement: body
document_checks:
  - {type: min_h2, value: 6}
---
Format: guide, written for the SEO Acuity blueprint. Article type: how-to guide. A complete answer to
one topic that also walks the reader through it in order.

Blueprint order: H1, short intro (1-4 paragraphs; the first is a 40-60 word direct answer to the main
question with the main keyword), the Take Away (bold label line plus 3-5 bullets), then: steps, subtopics,
common_mistakes, hard_cta, conclusion, faq, and sources only when the brief says so. The first H2
contains the main keyword. The guide can be long: cover the topic in depth, matching or exceeding the
competitors' length in the brief, without filler.

Steps (first H2): state what the reader needs first (prerequisites, and time or cost where the source
supports a figure), then give the whole path as an ordered sequence of at least three steps. In an
Arabic niche number the steps by hand as text lines `1- `, `2- `, `3- ` (never a markdown `1. ` list).
One action per step, each starting with a verb. This is the featured-snippet candidate, so keep each
step to a short imperative line and put the detail in the subtopics below.

Subtopics: one H3 per major angle of the brief's outline that is not a step, under the subtopics H2,
each opened by a direct statement, with a bridge paragraph before the first H3. Cover every question
the brief lists with a real explanation, not a passing mention. Each section answers one question and
then stops; each heading names the topic and explains itself.

Common mistakes: the errors people make and how to avoid them, each concrete and tied to a step or
subtopic. This is where the information gain from the brief usually lives: make it specific.

Soft CTAs: two or three light mentions of the client's offer inside the steps or subtopics where it
helps the reader, written as useful information.

Hard CTA, conclusion, FAQ and sources: follow the closing sections of the writing rules exactly: a
command-verb H2 naming the value, one short sales paragraph, the brief's button verbatim and the
marketing image marker; a recap with the main keyword again; 3-6 FAQ questions as H3 with the direct
answer first; sources last and only when the brief's sources_section is true.

Common failures: an intro that warms up instead of answering; subtopics that repeat the competitors'
headings without adding anything; steps that bundle actions; FAQ answers that start with "it
depends"; keyword stuffed into every heading; markdown `1. ` numbering in Arabic.

Mark each section with `<!-- section: id -->` on the line before its heading.
