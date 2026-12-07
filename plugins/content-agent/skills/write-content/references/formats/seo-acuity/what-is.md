---
id: what_is
label: ما هو (تعريف)
snippet_target: paragraph
sections:
  - id: definition
    label: القسم الرئيسي يبدأ بتعريف في 40-55 كلمة ثم شرح
    required: true
    placement: body
    checks:
      - {type: first_paragraph_words, min: 40, max: 55}
      - {type: min_words, value: 100}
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
Format: what-is, written for the SEO Acuity blueprint. Article type: informational. The reader wants
a clear definition first and understanding second. No comparison table.

Blueprint order: H1, short intro (1-4 paragraphs, main keyword in the first lines), the Take Away
(bold label line plus 3-5 bullets), then the sections below in this order: definition, types,
differences, hard_cta, conclusion, faq, and sources only when the brief says so. The intro opens with
a 40-60 word direct answer containing the main keyword, then one line on what the article delivers. The
full definition belongs to the main section.

Definition (main section, first H2, with the main keyword in the heading): the first paragraph under
the heading is the definition, 40-55 words, in the pattern "X is a [class] that [what it does or is
for]", with the main keyword in the first sentence. No history, no warm-up, no "in this article". It
is the featured-snippet candidate, so it must make sense with nothing around it; the review counts its
words. After it, explain how the thing works or what it consists of, from the simple view to the
detailed one, one idea per paragraph (at most three lines). Define every technical term the first
time with its own "[X] is [Y]" sentence. If H3s follow, a bridge paragraph comes before the first one.

Types or examples: the main kinds or two to four concrete examples, one H3 each, with a sentence on
what makes each one different. Put the client's offer here as a soft mention only when it is one of
the real examples; soft mentions stay light in informational pages.

Difference from close concepts: take the neighbouring terms the reader is likely to confuse with it
(the brief's audience terms and entities help) and state each difference in one clear sentence.

Hard CTA, conclusion, FAQ and sources: follow the closing sections of the writing rules exactly: a
command-verb H2 that names the value, one short sales paragraph, the brief's button verbatim and the
marketing image marker; a conclusion that recaps and uses the main keyword again; 3-6 FAQ questions
as H3 with the direct answer in the first sentence (at most four lines); sources last, only when the
brief's sources_section is true.

Common failures: a definition longer than 55 words or shorter than 40, or one that opens with the
history of the term; a circular definition that reuses the term; the definition pushed down below a
paragraph of warm-up; explanation that never gives an example; a heading with its answer on the same
line; a hard CTA before the last body section instead of after it.

Mark each section with `<!-- section: id -->` on the line before its heading.
