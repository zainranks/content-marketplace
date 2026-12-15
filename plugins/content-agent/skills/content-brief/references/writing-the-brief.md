# Writing the brief

How `briefs/<page-id>.brief.json` is written, by the main session (the content-brief skill) or by the
`content-agent:brief-writer` agent (the autopilot, which gives it these rules in its pack). The fields
and their shapes are in `brief-json.md`, next to this file.

If the researcher returned a fan-out `json` block, the main session first saves it verbatim to
`briefs/<page-id>.fanout.json`. Then `briefs/<page-id>.brief.json` is written (never the research file or
the rendered `.md`; the brief-writer agent writes the brief only).
When the page came from a sheet row, `content-agent brief questions <page-id> --json` shows it under
`facts.sheet` (the brief-writer's pack has it as "Sheet row"): its `title` is the brief's `title` (the H1), word for word, and its notes (CTA text, brand,
the team's remarks) are facts the brief follows. One exception, in an Arabic niche: a sheet title with
colloquial (Egyptian) words keeps its meaning, its order and its keyword, and only those words are written
in Modern Standard Arabic (إزاي تظبط ← كيف تضبط، وإيه اللي بيفرق ← وما الذي يغيّر); say which titles you
changed. Every Arabic title, heading and FAQ question of the brief is Standard Arabic; a keyword written in
dialect stays exactly as it is.

- `main_keyword`, `classification`, `format_id`, `featured_snippet_target` exactly as data.json says;
- `outline`: one item per heading, tagged with the format section it belongs to, covering every
  required section and the format's minimum number of H2; use the shared headings of the competitors
  where they serve the reader, in your own words. Under `seo-acuity` every heading follows the heading
  rules (no colon, no splitting dash, "Conclusion" and "Frequently Asked Questions About …", English in
  Title Case; see brief-json.md), and a how-to lists each step as its own level-2 item
  `1. …`, `2. …`;
- `must_cover`: subtopics from the shared headings, entities from the frequent terms, the useful
  questions, and `fanout` (one entry per query of the fan-out file); give every item the `terms` a good article would really use;
- `internal_links`: every page of `links.links_to`, each with an anchor idea; when the niche has
  `internal_links: false`, leave it out (data.json then has no links to suggest). Under `seo-acuity` at
  least one link is required while the map has another page: when `links.links_to` is empty, pick the
  closest page of the map (same cluster or pillar hub) and say so to the person;
- `target_length` from `length.suggested`; under `seo-acuity` never below the writing guide's floor for the
  article type (informational and comparison 1500-2000, how-to 2000-3000, commercial-service 800-1200 and
  never above 1200): raise the suggestion to the floor when the competitors are shorter;
  the interview's answers in their fields and in `answers`.

Under `seo-acuity` also fill the plan (`brief-json.md`, section "Under seo-acuity"). From
data.json and the SERP: `article_type` (from the format), `search_intent_statement`, `topic_terms`,
`audience_terms`, the FAQ in `must_cover.questions` (3-6 PAA questions), `conversion.soft_cta_spots`
and `hard_cta_heading`, and an `answers` line on every outline item. From the person: `tone`,
`conversion.offer`, `conversion.cta_button`, `conversion.objections`, `source_content`,
`originality_signal`, `information_gain_items`, `sources_section`. Outline the format's `hard_cta`,
`conclusion` and `faq` sections too.
