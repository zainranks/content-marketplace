# niche.md — every setting

`niche.md` has two parts. The YAML front matter between the `---` lines is read by the scripts; the
markdown body is read by the agents (writer, reviewer, fact-checker) before every article.
`content-agent niche check` validates it; an unknown key under `thresholds` or an impossible value is an error; an unknown top-level key (a misspelling such as `competitorz`) is a warning that names the key and the closest known key, and the setting is ignored until you fix the spelling.

## Front matter

| Key | Required | Value |
|-----|----------|-------|
| `name` | yes | the niche's name (free text) |
| `domain` | yes | the site's domain, `example.com` (a URL is reduced to its host) |
| `language_code` | yes | DataForSEO language code: `ar`, `en`, ... |
| `location_code` | yes | DataForSEO location number: Egypt `2818`, Saudi Arabia `2682`, UAE `2784`, USA `2840`, UK `2826` |
| `device` | no | `mobile` (default) or `desktop`: which SERP is fetched |
| `default_content_type` | no | the type a normal article is (`blog_post` by default); a keyword whose SERP wants another type is flagged `different page type` |
| `supported_types` | no | the page types the site can build; default `[blog_post, hub]`. A keyword whose SERP wants anything else is `not a fit` |
| `custom_types` | no | page types of this niche only (below) |
| `writing_standards` | no | `default` (default) or `seo-acuity`: which rules the articles are written and reviewed by (below) |
| `internal_links` | no | `true` or `false`: whether articles link to the site's other pages. Default `true` (below) |
| `page_roles` | no | `{money: ["/courses/"], informational: ["/blog/"]}`: the role of a page by URL prefix; used by the mastersheet import (below) |
| `tab_roles` | no | `{Courses: money}`: the role of every page in a mastersheet tab when no URL prefix matches |
| `existing_marker` | no | cell texts that mark a mastersheet row as an existing page; default `[existing, existing page, صفحة موجودة]` |
| `skip_tabs` | no | mastersheet tabs that are not imported; default `[redirection, All old Urls, Template, Sheet2, Writer]` |
| `skip_urls` | no | URL paths whose rows are not imported; default `["/"]` (the homepage) |
| `page_templates` | no | `{"/courses/": course-page}`: the format template for pages under a URL prefix |
| `cta_codes` | no | `{default: "<code>"}`: the CTA code a page uses |
| `cta_box` | no | `sources/cta-box.html`: the client's HTML CTA box. The writer puts the line `[CTA box]` twice (CTA map, below) and the export puts this HTML in its place |
| `videos` | no | `sources/videos.md`: the video library the writer picks two videos from (CTA map, below) |
| `competitors` | no | 3–5 competitor domains, needed by gap analysis. `content-agent validate competitors` lists the domains that rank most often in the stored SERPs |
| `brand_terms` | no | brand names (yours and the competitors', every spelling): keywords holding them are left out of gap analysis |
| `thresholds` | no | only the numbers you change (below) |
| `fact_check` | no | the corpora, rules and reference links of the fact check (below) |

Built-in types: `blog_post`, `service_page`, `product_page`, `category_page`, `landing_page`, `tool`,
`video`, `forum`, `hub`. Built-in formats of a `blog_post`: `guide`, `how_to`, `listicle`, `what_is`,
`comparison`, `review`, `news`, `template`.

### writing_standards

```yaml
writing_standards: seo-acuity   # default | seo-acuity
```

- `default`: the writer follows `skills/write-content/references/general-rules.md` and the plugin's
  format templates. Nothing changes for an existing niche.
- `seo-acuity`: the SEO Acuity Content Writing Standards. The brief holds a pre-write plan (search
  intent statement, information-gain items, originality signal, topic and audience terms, the conversion
  map, the FAQ questions); the writer follows the rules in
  `skills/write-content/references/standards/seo-acuity.md` and the profile's own templates in
  `skills/write-content/references/formats/seo-acuity/` (Take Away, then the format's sections, then a
  hard CTA, a conclusion, an FAQ and optionally a Sources section); the review adds structure, style and
  judgment checks. A niche's own `formats/<id>.md` still wins over both template sets.

Under `seo-acuity` the body of niche.md says where the client's source content lives (the niche's
`sources/` folder, the writers' primary source) and gives the client's default CTA, used when a brief
names no button.

### internal_links

```yaml
internal_links: false   # true | false
```

`false`: briefs plan no internal links, drafts must contain none (the review fails a `page:` link) and
nothing reports pages as orphans. `true`: links are planned in the brief and placed by the writer. The
default is `true` for every profile: under `seo-acuity` the writing guide requires at least one internal
link in every brief while the map has another page. `content-agent niche check` prints both settings.

### custom_types

```yaml
custom_types:
  - id: text_page                 # lowercase_with_underscores, not a built-in type
    label: صفحة نص
    intent: informational         # informational, commercial, transactional or navigational
    title_patterns: ["مكتوبة", "كاملة"]   # words in a result's title that mark the type
    url_patterns: ["/surah/"]             # pieces of a result's URL that mark the type
    domains: ["quran.com"]                # domains whose pages are always this type
```

A custom type needs its writing template in the niche folder: `formats/<id>.md` (copy the closest
template from the plugin's `skills/write-content/references/formats/` and adapt it). Add the type
to `supported_types` when the site builds it.

### thresholds

| Key | Default | Meaning |
|-----|---------|---------|
| `min_search_volume` | 10 | below it a keyword is `drop (no volume)` |
| `semantic_coverage` | 0.85 | share of Must Cover items a draft must cover |
| `fanout_coverage` | 0.8 | share of the brief's fan-out queries a draft must cover (non-strict formats; skipped queries do not count) |
| `min_shared_urls` | 4 | top-10 URLs two keywords must share to become one page |
| `type_dominance_share` | 0.60 | weighted share that makes one page type clear |
| `two_type_mixed_share` | 0.80 | share of the top two types that makes a SERP `mixed_two` rather than `mixed` |
| `format_dominance_share` | 0.50 | below it the format is flagged `format_split` |
| `max_unknown_share` | 0.40 | above this share of weakly recognised results the SERP is `uncertain` |
| `weight_rank_1_3`, `weight_rank_4_6`, `weight_rank_7_10` | 3, 2, 1 | weight of a result by its position |
| `serp_cache_ttl_days` | 30 | how long a stored SERP is used before it is fetched again |
| `volume_cache_ttl_days` | 90 | the same for search volumes |
| `classification_max_age_days` | 60 | a brief re-checks the SERP of a page classified longer ago |
| `max_review_rounds` | 3 | failed review rounds before a person takes over |
| `keyword_density_max` | 0.025 | above it the review fails the draft for over-optimisation |
| `lead_max_words` | 60 | an H2 "opens short" when its first paragraph has at most this many words |
| `lead_density_min` | 0.8 | share of H2 sections that must open short; below it the review fails the draft |
| `sentence_words_max_en`, `sentence_words_max_ar` | 20, 25 | average sentence length (words) above which the review warns |
| `fact_density_min` | 0.5 | facts (numbers, English multi-word names) per 100 words below which the review warns |
| `approval_request_threshold` | 50 | paid requests one run may make without the person's yes; can be lowered, never raised past 50 |
| `brief_top_pages` | 10 | competitor pages read for a brief (briefs only: length target, headings, terms) |
| `onpage_top_pages` | 5 | top results per unsettled keyword that keyword validation reads (`validate onpage`) |

Shares are numbers between 0 and 1; the rest are whole numbers.

### fact_check

Optional, and important wherever a wrong quote or claim does harm (religion, health, law, money).
The team guide is `docs/fact-check.md` in the marketplace repository.

```yaml
fact_check:
  corpora:                                    # texts that quotes must match word for word
    - id: quran
      file: sources/quran-uthmani-qurancom.txt  # content-agent niche quran-corpus writes it. Lines "<key>|<unit number>|<text>", # for comments
      exact: true                             # quotes match character for character: tashkeel and marks included
      quote_pattern: "﴿(?P<text>[^﴾]+)﴾"      # how a quote looks in a draft; the named group `text` is required
      citation_pattern: "\\[(?P<name>[^:\\]]+):\\s*(?P<ref>[0-9٠-٩\\-–، ,]+)\\]"   # groups `name` and `ref`
      names_file: sources/surah-names.csv     # CSV with header name,key: the names a citation may use
      require_citation: true                  # a quote without a citation is an error
  rules:                                      # checks applied to every paragraph
    - id: hadith-source
      severity: error                         # error (fails the review) or warning
      trigger_patterns: ["قال رسول الله", "قال النبي"]
      require_patterns: ["رواه\\s+\\S+", "متفق عليه"]
      message: "حديث من غير مصدر"
```

`exact: true` makes a quote match its corpus character for character (canonical Unicode order, so the
same marks typed in another order still match): a verse without tashkeel, a dropped pause mark or tatweel
is an `inexact_quote` error whose suggestion is the exact line. Without it, quotes match word for word
and diacritics are ignored.

For a Quran niche, `content-agent niche quran-corpus` downloads the Quran.com Uthmani text (6236 verses,
full tashkeel) into `sources/quran-uthmani-qurancom.txt`; point the `quran` corpus at it with
`exact: true`. Every Arabic verse in an article is then the Quran.com text exactly.

A paragraph that matches any `trigger_patterns` must also match one of `require_patterns`. Patterns
are regular expressions; in YAML double quotes a backslash is written twice.

`reference_links` (optional, in the same block): every unit a citation names links once to its exact page.

```yaml
  reference_links:
    - id: quran-link
      citation_pattern: '\((?:Quran|Qur.an)\s+(?P<name>\d{1,3}):(?P<ref>[0-9\-–]+)'   # groups name and ref
      names_file: sources/surah-names.csv     # name,key; the names in links (1, 2 … or bukhari) need rows too
      link_patterns: ['quran\.com/(?P<name>\d{1,3})/(?P<ref>[0-9\-]+)']          # groups name and ref
      link_example: 'https://quran.com/{key}/{ref}'   # optional: the URL suggested when a link is missing
      severity: error                         # default
```

A cited unit passes when any link in the draft points to the same key and an overlapping range; the
issue `missing_link` gives the URL from `link_example`. The site of `link_example` counts as a credible
source, not a competitor, in the Sources check.

### The CTA map (`cta_box`, `videos`)

Under `seo-acuity`, an article (not a hub, a commercial-service page or a strict client template) carries
two CTA boxes and two videos: video 1 and box 1 at the end of the middle body H2, box 2 and video 2 at the
end of the hard CTA block. `cta_box` turns the boxes on and `videos` the videos; without them nothing is
checked. Both are paths inside the niche folder.

- `cta_box`: the box's HTML exactly as the client gave it, nothing else in the file.
- `videos`: a markdown file, one entry per video: its real YouTube title as a heading (check it on YouTube,
  not from a label someone gave it), the URL `https://www.youtube.com/watch?v=<id>` on its own line, what the
  video really shows and which topics it fits. The review fails a video whose id is not in this file.

## Body (for the agents)

Write each section in plain words. An empty section means no rule.

| Section | What goes in it |
|---------|-----------------|
| `## الجمهور` | who reads the site, what they know, what they want |
| `## التون والأسلوب` | the voice: dialect or standard Arabic, formality, sentence length, address (أنت / حضرتك) |
| `## المصادر المعتمدة` | the sources an article may rely on and cite |
| `## قواعد صارمة` | rules a draft must never break (the reviewer checks each one) |
| `## ممنوعات` | words, claims and topics that must not appear |
| `## CTA الافتراضي` | what the reader is asked to do at the end of an article |
| `## أمثلة لكتابة ممتازة` | short passages that show the voice the team wants |

## Mastersheet import settings

The mastersheet import command (`content-agent import mastersheet <xlsx or Google Sheets link>`, options
`--tabs "A,B"`, `--replace`, `--json`) writes `keywords-input.csv` (every row tagged with `page_ref` =
`<tab>#<row>`), `imports/mastersheet.json` and `reports/import.md`. A page's role is `money` or
`informational`: the longest matching `page_roles` URL prefix wins, then `tab_roles`; a page that matches
neither has no role and is listed in the report. A row whose URL path is in `skip_urls` is skipped and
reported. `keywords-input.csv` rows typed by hand (no `page_ref`) are never overwritten unless `--replace`
is passed.

```yaml
page_roles: {money: ["/courses/"], informational: ["/blog/"]}
tab_roles: {Courses: money}
skip_urls: ["/"]
```
