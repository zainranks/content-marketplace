---
id: listicle
label: ليستيكل (قائمة ترشيحات)
snippet_target: list
sections:
  - id: criteria
    label: معايير الاختيار
    required: true
    placement: body
    checks:
      - {type: min_words, value: 30}
  - id: items
    label: العناصر (نفس الهيكل لكل عنصر)
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 3}
      - {type: min_items_same_structure, value: 3}
  - id: recommendation
    label: الترشيح حسب الحالة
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
Format: listicle, written for the SEO Acuity blueprint. Article type: informational. A ranked or
grouped set of options, judged by stated criteria. No comparison table: the informational module
forbids it, so the options are compared in the items themselves.

Blueprint order: H1, short intro (1-4 paragraphs, first paragraph a 40-60 word direct answer with the main keyword, then a hook line; say what is listed
and for whom, and name the top pick in one sentence), the Take Away (bold label line plus 3-5
bullets), then: criteria, items, recommendation, hard_cta, conclusion, faq, and sources only when the
brief says so. The first H2 contains the main keyword.

Criteria (first H2): the three to six things that decided the ranking, each with one line on why it
matters. Be honest about how the items were assessed; never claim testing that did not happen.

Items: one H3 per item under the items H2, with a bridge paragraph before the first H3. Every item
follows the same structure (for example: a "[X] is [Y]" line, who it fits, strengths, weaknesses,
price or cost only if the source gives it), the same sub-parts in the same order, which the review
checks. Include a real weakness for each item. Where the client's offer is one of the items or fits
one, mention it as a soft mention with the benefit first; two or three soft mentions in the body in
total. The list of item names is the featured-snippet candidate.

Recommendation by case: "if you need X, choose Y" statements that cover the main reader situations.

Hard CTA, conclusion, FAQ and sources: follow the closing sections of the writing rules exactly: a
command-verb H2 naming the value, one short sales paragraph, the brief's button verbatim and the
marketing image marker; a recap with the main keyword again; 3-6 FAQ questions as H3 with the direct
answer first; sources last and only when the brief's sources_section is true.

Common failures: items with different shapes; praise without any downside; criteria never used in the
ranking; invented prices or ratings; a comparison table added where the module forbids it.

Mark each section with `<!-- section: id -->` on the line before its heading.
