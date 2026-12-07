---
id: comparison
label: مقارنة
snippet_target: table
sections:
  - id: comparison_table
    label: جدول مقارنة
    required: true
    placement: body
    checks:
      - {type: has_table}
  - id: point_by_point
    label: مقارنة نقطة بنقطة
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 3}
  - id: which_to_choose
    label: تختار إيه إمتى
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
    label: الخلاصة (2-3 فقرات تلخص الفروق)
    required: true
    placement: body
    checks:
      - {type: min_words, value: 60}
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
Format: comparison, written for the SEO Acuity blueprint. Article type: comparison. Two or more
options judged on the same axes so the reader can decide.

Blueprint order: H1, short intro, the Take Away (bold label line plus 3-5 bullets), then:
comparison_table, point_by_point, which_to_choose, hard_cta, conclusion, faq, and sources only when
the brief says so. The first H2 contains the main keyword.

Intro: the first paragraph is a 40-60 word direct answer that states the core difference in one go ("The
difference between X and Y is ..."), with the main keyword in it; any hook comes after. Name the verdict for whom: no neutral "both have
advantages" without saying for whom. The intro stays shorter than the conclusion.

Comparison table (first H2): a markdown table, one column per option and one row per criterion, with
the same criteria the point-by-point section discusses. Keep cells short and factual. A one-sentence
bridge paragraph comes before the table. The table is the featured-snippet candidate.

Point by point: one H3 per criterion, each comparing all options on that single axis and ending with
a clear winner or "tie", in the table's criteria order, with a bridge paragraph before the first H3.
Support claims with the client's source content or a credible citation, never with adjectives or
invented figures.

Which to choose when: concrete "choose A if ..., choose B if ..." statements for the main reader
situations. This is the natural place for a soft mention of the client's offer, when it is one of the
options or fits a situation. Two or three soft mentions in the body in total.

Hard CTA, conclusion, FAQ and sources: follow the closing sections of the writing rules exactly: a
command-verb H2 naming the value, one short sales paragraph, the brief's button verbatim and the
marketing image marker. The conclusion is two or three paragraphs that summarize the main
differences, longer than the intro, with the main keyword again. 3-6 FAQ questions as H3 with the
direct answer first; sources last and only when the brief's sources_section is true.

Common failures: criteria that favour one option by design; a table whose rows do not match the
sections below it; no verdict; options compared on different axes; a one-line conclusion; a missing
table; promotional tone.

Mark each section with `<!-- section: id -->` on the line before its heading.
