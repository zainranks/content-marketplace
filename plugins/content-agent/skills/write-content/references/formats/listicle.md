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
  - id: comparison_table
    label: جدول مقارنة سريع
    required: true
    placement: body
    checks:
      - {type: has_table}
  - id: recommendation
    label: الترشيح حسب الحالة
    required: true
    placement: body
    checks:
      - {type: min_words, value: 30}
document_checks:
  - {type: min_h2, value: 4}
---
Format: listicle. A ranked or grouped set of options, judged by stated criteria.

Intro: start with a 40-60 word direct answer: what is being compared, for whom, and the top pick, with
the main keyword in it; any hook comes after. A reader who stops here already has a recommendation.

Criteria: the three to six things that decided the ranking, each with one line on why it matters.
Be honest about how the items were assessed; do not claim testing that did not happen.

Items: one H3 per item under the items H2, and every item follows the same structure (for example:
one-line verdict, who it fits, strengths, weaknesses, price or cost if known). The same sub-parts in
the same order is what makes the list scannable and is checked automatically. Include a real
weakness for each item.

Comparison table: a markdown table with one row per item and the criteria as columns, so the
reader can compare without scrolling back up.

Recommendation by case: "if you need X, choose Y" statements that cover the main reader situations
and link to deeper pages where the brief lists them.

Snippet target: a list of the item names, as an ordered list or the H3 headings themselves, near
the top of the page.

Common failures: items with different shapes; praise without any downside; criteria that are never
used in the ranking; a table that repeats the prose word for word.

Mark each body section with `<!-- section: id -->` on the line before its heading.
