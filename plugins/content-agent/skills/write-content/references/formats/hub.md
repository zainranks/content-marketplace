---
id: hub
label: صفحة هَب (محور)
snippet_target: none
sections:
  - id: intro
    label: مقدمة قصيرة تعرّف الموضوع
    required: true
    placement: intro
    checks:
      - {type: min_words, value: 30}
      - {type: max_words, value: 140}
  - id: clusters
    label: قسم لكل Cluster يلخّصه ويربط بصفحاته
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 2}
  - id: faq
    label: الأسئلة الشائعة
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 2}
document_checks:
  - {type: min_h2, value: 3}
---
Format: hub. The pillar's entry page: it defines the topic and routes the reader to the detail pages.

Intro: start with a 40-60 word direct answer that says what the topic is and what this hub covers, with
the main keyword in it; any hook comes after, then what the reader finds on the pages below. No long explanation here; the cluster pages carry the depth.

Clusters: one H3 per cluster of the pillar, in the order of the topical map. Each section gives a
two to four sentence summary of what the cluster covers and links to its pages with descriptive
anchors using the `page:<page-id>` link form. Every page of the cluster that the brief lists must
be linked. Do not copy paragraphs from the cluster pages; summarize and send the reader there.

FAQ: the broad questions about the topic as H3 headings, answered briefly, linking to the page
that answers each one in depth.

Snippet target: none.

Common failures: a hub that is a bare list of links with no summaries; a hub that tries to be a
full guide and competes with its own cluster pages; links with generic anchors such as "click
here"; clusters missing from the page; an intro that never defines the topic.

Mark each body section with `<!-- section: id -->` on the line before its heading.
