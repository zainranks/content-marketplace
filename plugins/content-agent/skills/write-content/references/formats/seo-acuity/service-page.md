---
id: service_page
label: صفحة خدمة
snippet_target: none
sections:
  - id: offer
    label: العرض والقيمة
    required: true
    placement: body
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
    label: إثبات الثقة (من مصدر العميل فقط)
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
document_checks:
  - {type: min_h2, value: 8}
---
Format: service page, written for the SEO Acuity blueprint. Article type: commercial-service. The
reader is ready to buy and needs to be convinced quickly. Tone: motivational, benefit-led. There is
no sources section on this page (it leaks authority and distracts from the sale) and no separate cta
section: the hard_cta block replaces it.

Blueprint order: H1, short intro (1-4 paragraphs, first paragraph a 40-60 word direct answer with the main keyword, then a hook line; the outcome for
the customer, not the company), the Take Away (bold label line plus 3-5 bullets), then: offer,
services, process, trust_proof, pricing, hard_cta, conclusion, faq. The first H2 (offer) contains the
main keyword.

Offer (first H2): what is offered, for whom and the main benefit, in the first two sentences, with a
"[X] is [Y]" sentence for the service. Lead with the outcome. Benefit over feature, always.

Services: one H3 per service or package, each with what is included, who it is for and what the
customer gets, in the same structure, with a bridge paragraph before the first H3.

How we work: a numbered process of at least three steps from first contact to delivery, with the time
or the customer's involvement at each step only where the source gives it. In an Arabic niche number
the steps by hand as text lines `1- `, `2- `, `3- `.

Trust proof: real work, named testimonials and verifiable numbers, taken only from the client's
source content. Never invent clients, reviews, scarcity or figures; where the source has little
proof, say concretely what the client does (mechanism and process) instead of inflating it.

Pricing: the price, a range, or how the price is decided (what it depends on). Hiding the method
entirely is a failure. Defuse the brief's objections (price, time, difficulty, trust) here and in the
body, and again in the FAQ where the brief places them.

Hard CTA: a command-verb H2 that names the value, one short punchy sales paragraph, the brief's
button verbatim (or the placeholder), then the marketing image marker. It comes after the last body
section and before the conclusion, as strong as the facts allow. Say what happens after the click.

Conclusion and FAQ: a recap with the main keyword again; 3-6 FAQ questions as H3 (objections and
practical questions) with the direct answer first, at most four lines.

Common failures: vague claims without proof; services described by features instead of results; no
price signal; a CTA that is missing, buried or placed after the FAQ; a sources section; copy that reads
like an article; fabricated reviews or urgency.

Mark each section with `<!-- section: id -->` on the line before its heading.
