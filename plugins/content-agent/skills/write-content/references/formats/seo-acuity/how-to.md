---
id: how_to
label: هاو تو (طريقة / خطوات)
snippet_target: list
sections:
  - id: requirements
    label: المتطلبات قبل البدء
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
Format: how-to, written for the SEO Acuity blueprint. Article type: how-to. The reader wants to do
something and needs the shortest reliable path.

Blueprint order: H1, short intro (1-4 paragraphs, first paragraph a 40-60 word direct answer with the main keyword, then a hook line; say the outcome
and how long it takes or how hard it is when the source supports it), the Take Away (bold label line
plus 3-5 bullets), then: requirements, steps, common_mistakes, hard_cta, conclusion, faq, and sources
only when the brief says so. The first H2 contains the main keyword.

Requirements (first H2): what the reader needs before starting: tools, access, knowledge, time or
cost where the source supports a figure. A short list or two sentences. Do not repeat the steps.

Steps: an ordered sequence of at least three steps, numbered. In an Arabic niche number them by
hand as text lines starting `1- `, `2- `, `3- ` (never a markdown `1. ` list); in an English niche a
normal ordered list is fine. Every step starts with a verb, does one thing and says how the reader
knows it worked. Keep the order strictly chronological and split anything that does two things. If a
step needs more than a few lines, make it an H3 under the steps H2 and put a bridge paragraph before
the first H3. This section is the featured-snippet candidate: the numbered sequence must read as a
clean list.

Common mistakes: the errors people actually make and how to avoid or undo each one, each tied to a
step number. Practitioner knowledge is welcome; invented anecdotes are not.

Soft CTAs: two or three light mentions of the client's offer in the requirements, steps or mistakes
(for example where a step is easier with the client's service), written as help, not an ad.

Hard CTA, conclusion, FAQ and sources: follow the closing sections of the writing rules exactly: a
command-verb H2 naming the value, one short sales paragraph, the brief's button verbatim and the
marketing image marker; a recap with the main keyword again; 3-6 FAQ questions as H3 with the direct
answer first (at most four lines); sources last and only when the brief's sources_section is true.

Common failures: steps that bundle several actions; steps without a result; requirements the reader
only discovers at step four; markdown `1. ` numbering in Arabic; a how-to that is really an essay
about why; a hard CTA placed after the conclusion.

Mark each section with `<!-- section: id -->` on the line before its heading.
