---
id: hub
label: صفحة هَب (محور)
snippet_target: none
sections:
  - id: clusters
    label: قسم لكل Cluster يلخّصه
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 2}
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
  - {type: min_h2, value: 4}
---
Format: hub, written for the SEO Acuity blueprint. Article type: informational. The pillar's entry
page: it defines the topic and routes the reader to the detail topics.

Blueprint order: H1, short intro (1-4 paragraphs, first paragraph a 40-60 word direct answer with the main keyword, then a hook line; define the topic
and say what the reader will find below), the Take Away (bold label line plus 3-5 bullets), then:
clusters, hard_cta, conclusion, faq, and sources only when the brief says so. No comparison table.

Clusters (first H2, with the main keyword in the heading): open with a bridge paragraph that defines
the topic in one "[X] is [Y]" sentence with the main keyword in it, then one H3 per cluster of the pillar,
in the order of the topical map. Each H3 gives a two to four sentence summary of what the cluster covers
and what the reader learns there. Links: internal links are on by default and the writing guide requires
them; link each page the brief lists with a descriptive anchor in the `[anchor](page:<page-id>)` form and
link every one of them. Only when the brief says "Internal links: off" (the niche turned them off), write
no link, no URL and no placeholder:
the summaries alone carry the section. Do not copy paragraphs from the cluster pages; summarize.

Soft CTAs: two or three light mentions of the client's offer where a cluster touches what the client
sells, written as information.

Hard CTA, conclusion, FAQ and sources: follow the closing sections of the writing rules exactly: a
command-verb H2 naming the value, one short sales paragraph, the brief's button verbatim and the
marketing image marker; a recap with the main keyword again; 3-6 broad FAQ questions as H3, each with
the direct answer first, a sentence or two long; sources last and only when the brief's
sources_section is true.

Common failures: a hub that is a bare list of headings with no summaries; a hub that tries to be a
full guide and competes with its own cluster topics; links with generic anchors such as "click here"
(or any link at all when links are off); clusters missing; an intro that never defines the topic.

Mark each section with `<!-- section: id -->` on the line before its heading.
