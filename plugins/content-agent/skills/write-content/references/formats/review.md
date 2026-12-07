---
id: review
label: مراجعة / تقييم
snippet_target: paragraph
sections:
  - id: verdict
    label: الخلاصة والتقييم
    required: true
    placement: intro
    checks:
      - {type: min_words, value: 30}
      - {type: max_words, value: 120}
  - id: experience
    label: التجربة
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
document_checks:
  - {type: min_h2, value: 4}
---
Format: review. An evaluation of one product, service or work, from real use.

Verdict (intro): start with a 40-60 word direct answer: the rating or judgment, who it suits and who
should skip it, with the main keyword in it; any hook comes after. Give the score on the scale the brief names, if it names one.
A paragraph of 40-60 words that summarizes the verdict is the snippet candidate.

Experience: what was actually done or observed, specific enough that the reader can tell it was
first-hand (dates, settings, results, screenshots described in words). Say what could not be
tested. Do not invent experience; if the brief has no first-hand material, flag it to the editor
instead of writing around it.

Pros and cons: two lists, each item a concrete, checkable statement. Every review has real
downsides; an empty cons list fails the review.

Alternatives: two to four options for readers the verdict does not fit, with one sentence on when
each is the better choice and an internal link where the brief provides one.

Snippet target: the verdict paragraph.

Common failures: marketing language instead of observations; a verdict that appears only at the
end; pros and cons that are generic ("easy to use"); alternatives that are not really alternatives.

Mark each body section with `<!-- section: id -->` on the line before its heading.
