---
id: review
label: مراجعة / تقييم
snippet_target: paragraph
sections:
  - id: experience
    label: التجربة والتقييم
    required: true
    placement: body
    checks:
      - {type: min_words, value: 80}
  - id: pros_cons
    label: المميزات / العيوب
    required: true
    placement: body
    checks:
      - {type: has_list}
  - id: alternatives
    label: البدائل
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
    label: الخلاصة والحكم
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
Format: review, written for the SEO Acuity blueprint. Article type: informational. An evaluation of
one product, service or work, grounded in the client's source content. No comparison table.

Blueprint order: H1, short intro (1-4 paragraphs, first paragraph a 40-60 word direct answer with the main keyword, then a hook line; give the one-line
judgment, who it suits and who should skip it), the Take Away (bold label line plus 3-5 bullets),
then: experience, pros_cons, alternatives, hard_cta, conclusion, faq, and sources only when the brief
says so. The first H2 contains the main keyword.

Experience (first H2): lead with a 40-55 word paragraph that says what the thing is and the verdict
(the snippet candidate), then what was actually done or observed, specific enough to be checkable.
Use only what the source content supports. Never invent first-hand experience, dates, test results,
ratings or credentials; if the source has no first-hand material, describe how it works and what the
client's material says, and report the gap to the editor instead of writing around it. Say what could
not be tested.

Pros and cons: two lists, each item a concrete checkable statement of at most about 1.5 lines. Every
review has real downsides; an empty cons list fails it. A short bridge paragraph comes before any H3.

Alternatives: two to four options for readers the verdict does not fit, with one sentence on when
each is the better choice. The client's own offer is a soft mention here only when it truly fits.

Hard CTA, conclusion, FAQ and sources: follow the closing sections of the writing rules exactly: a
command-verb H2 naming the value, one short sales paragraph, the brief's button verbatim and the
marketing image marker; a conclusion with the verdict and the main keyword again; 3-6 FAQ questions as
H3 with the direct answer first; sources last and only when the brief's sources_section is true.

Common failures: marketing language instead of observations; a verdict that appears only at the end;
generic pros and cons ("easy to use"); invented testimonials or scores; alternatives that are not
really alternatives.

Mark each section with `<!-- section: id -->` on the line before its heading.
