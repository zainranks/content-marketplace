---
id: guide
label: دليل شامل
snippet_target: paragraph
sections:
  - id: intro_answer
    label: مقدمة تجاوب على السؤال الأساسي
    required: true
    placement: intro
    checks:
      - {type: min_words, value: 30}
      - {type: max_words, value: 150}
  - id: subtopics
    label: Sub-topics كاملة
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 3}
  - id: faq
    label: الأسئلة الشائعة
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 3}
  - id: conclusion
    label: خلاصة
    required: true
    placement: body
    checks:
      - {type: max_words, value: 160}
document_checks:
  - {type: min_h2, value: 4}
---
Format: guide. A complete, authoritative answer to one topic.

Intro: answer the main question in the first paragraph, in 40-60 words, and put the main keyword in
that sentence. The reader must be able to stop after the intro and still have the answer. Then say
in one sentence what the rest of the page adds.

Sub-topics: one H2 per major angle in the brief's outline, each opened by a direct statement before
any detail. Use H3 for the parts of a sub-topic. Cover every Must Cover item with a real
explanation, not a passing mention. Keep paragraphs short and give each H2 its own idea.

FAQ: use the selected People Also Ask questions as H3 headings. Answer each in 2-4 sentences,
the first sentence being the direct answer. Do not invent questions that are not in the brief.

Conclusion: summarize the decision or the takeaway, no new facts, and end with the next step
(an internal link or the brief's call to action).

Snippet target: a 40-60 word paragraph that defines or answers the keyword, in the intro or right
under the most relevant H2.

Common failures: an intro that warms up instead of answering; sub-topics that repeat the
competitors' headings without adding anything; FAQ answers that start with "it depends"; a missing
Information Gain (the angle from the brief that other pages lack); keyword stuffed into every
heading.

Mark each body section with `<!-- section: id -->` on the line before its heading.
