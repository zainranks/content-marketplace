---
id: service_page
label: صفحة خدمة
snippet_target: none
sections:
  - id: offer
    label: العرض والقيمة
    required: true
    placement: intro
    checks:
      - {type: min_words, value: 25}
  - id: services
    label: الخدمات
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 2}
  - id: process
    label: طريقة الشغل
    required: true
    placement: body
    checks:
      - {type: min_numbered_items, value: 3}
  - id: trust_proof
    label: إثبات الثقة (أعمال، آراء، أرقام)
    required: true
    placement: body
    checks:
      - {type: min_words, value: 40}
  - id: pricing
    label: الأسعار أو طريقة التسعير
    required: true
    placement: body
    checks:
      - {type: min_words, value: 25}
  - id: faq
    label: الأسئلة الشائعة
    required: true
    placement: body
    checks:
      - {type: min_subheadings, value: 3}
  - id: cta
    label: CTA واضح
    required: true
    placement: body
    checks:
      - {type: has_cta}
document_checks:
  - {type: min_h2, value: 6}
---
Format: service page. The reader is ready to buy and needs to be convinced quickly.

Offer and value (intro): start with a 40-60 word direct answer: what the service is, who it is for and the
outcome, with the main keyword in it; any hook comes after. Lead with the outcome for the customer, not with
the company.

Services: one H3 per service or package, each with what is included, who it is for, and what the
customer gets. Keep the same structure for each.

How we work: a numbered process of at least three steps, from first contact to delivery, with the
time or the customer's involvement at each step.

Trust proof: real work, testimonials with names or attribution, and numbers that the client can
verify. Use only the proof the brief or the niche file provides; never invent clients or figures.

Pricing: the price, a price range, or the way the price is decided (what it depends on). Hiding
the pricing method entirely is a failure.

FAQ: objections and practical questions as H3 headings, answered directly.

CTA: one clear action (the brief's call to action), as a link or a button sentence, repeated near
the top of the page when it fits. Say what happens after the click.

Snippet target: none; this page is judged on conversion, not on a snippet.

Common failures: vague claims without proof; services described by features instead of results;
no price signal; a CTA that is missing or buried; copy that reads like an article.

Mark each body section with `<!-- section: id -->` on the line before its heading.
