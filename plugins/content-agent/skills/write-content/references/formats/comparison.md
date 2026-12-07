---
id: comparison
label: مقارنة
snippet_target: table
sections:
  - id: short_answer
    label: الإجابة المختصرة
    required: true
    placement: intro
    checks:
      - {type: max_words, value: 100}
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
document_checks:
  - {type: min_h2, value: 4}
---
Format: comparison. Two or more options judged on the same axes so the reader can decide.

Short answer (intro): start with a 40-60 word direct answer that names the options and gives the verdict
("A is better for X, B is better for Y"), with the main keyword in it; any hook comes after. No neutral "both have
advantages" without saying for whom.

Comparison table: a markdown table, one column per option and one row per criterion, using the same
criteria that the point-by-point section discusses. Keep cells short and factual.

Point by point: one H3 per criterion, each comparing all options on that single axis and ending
with a clear winner or "tie". Use the same criteria order as the table. Support claims with facts
from the brief's sources, not with adjectives.

Which to choose when: concrete "choose A if..., choose B if..." statements for the main reader
situations, plus a link to the dedicated page of each option when the brief lists one.

Snippet target: the comparison table.

Common failures: criteria that favour one option by design; a table whose rows do not match the
sections below it; no verdict; comparing options on different axes; promotional tone.

Mark each body section with `<!-- section: id -->` on the line before its heading.
