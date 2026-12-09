# briefs/<page-id>.brief.json — the fields of a brief

The brief is one JSON object in `briefs/<page-id>.brief.json` inside the niche folder. It is the source
of truth: `content-agent brief check <page-id>` validates it, `content-agent brief render <page-id>`
writes the readable `briefs/<page-id>.md` from it, and the writer and the reviewer read it.

Build it from three inputs, never from memory:

- `briefs/<page-id>.data.json` — what the scripts measured (`content-agent brief data <page-id>`);
- the page in the map (`content-agent map show --json`);
- the person's answers in the interview.

## Required (a problem blocks the brief)

| Field | Type | Rule | Where it comes from |
|-------|------|------|---------------------|
| `page_id` | string | the page id | the map |
| `title` | string | the H1 | you, from the angle and the SERP titles |
| `main_keyword` | string | exactly the map's keyword (spaces aside) | data.json `main_keyword` |
| `classification` | object | `intent`, `content_type`, `content_format`, `content_angle`, `confidence`; type and format equal the map's | data.json `classification` |
| `format_id` | string | the format of the page: `content_format` for a `blog_post`, else `content_type` (`how_to`, `what_is`, `service_page`, `hub` ...) | data.json `format.id` |
| `featured_snippet_target` | string | `paragraph`, `list`, `table` or `none` | data.json `snippet_target.target` |
| `target_length` | object | `{"min_words": N, "max_words": M}`, integers, 0 < N < M | data.json `length.suggested` |
| `audience` | string | who reads this page | niche.md `## الجمهور`, sharpened by the interview |
| `information_gain` | string | at least 6 words: what this page gives that the ranking pages do not | the interview |
| `outline` | list | items `{"level": 2 or 3, "text": "...", "section": "<section id>", "notes": "...", "action": "keep" or "rewrite" or "new"}`; `action` is required on every item when the page is a live one to rewrite (data.json `current_page`), otherwise leave it out; every required body section of the format has an item; at least the format's minimum H2 count | data.json `format.sections`, `common_headings` |
| `must_cover` | object | `subtopics`, `entities`, `questions`, `fanout` (below); ids unique across all of them; at least one subtopic | data.json `common_headings`, `terms`, `questions` |
| `internal_links` | list | (when the niche has internal links on) items `{"target": "<page-id>", "anchor_hint": "..."}`; every page of the map's `links_to` is there; targets are map pages; never the page itself | data.json `links.links_to` |

`must_cover` items:

```json
{
  "subtopics": [{"id": "st1", "label": "فضل قراءة سورة الكهف يوم الجمعة", "terms": ["يوم الجمعة", "ليلة الجمعة"]}],
  "entities": [{"id": "en1", "label": "سورة الكهف", "terms": ["سورة الكهف", "الكهف"]}],
  "questions": [{"id": "q1", "text": "هل قراءة سورة الكهف يوم الجمعة سنة؟"}]
}
```

`terms` are the exact words the review looks for in the draft: put the word and its common spellings.

`must_cover.fanout` (optional): the sub-queries an AI answer expands the main keyword into. When
`briefs/<page-id>.fanout.json` exists (the seo-researcher returns its content after `brief data`; the main session saves it verbatim), every query in
it must have an entry here, or `brief check` fails. Each entry is
`{"id": "fo1", "type": "<reformulation | entity-expansion | comparative | temporal | intent-shifted | attribute | local | follow-up>", "query": "...", "terms": ["..."]}`.
An entry may carry `"skipped": "reason"` (for example a `local` query for a niche with no location angle):
it is then left out of the check. The review judges these entries like sub-topics (same `items` array in
judgments.json) and the `fanout_coverage` check (formats that are not strict only) needs the share covered
to reach the `fanout_coverage` threshold; they do not count in `semantic_coverage`.
The review counts a subtopic or an entity as covered when one of its terms appears; a subtopic or a
question can also be accepted by the reviewer with a quote from the draft. Entities are counted by
the script only, so their terms must be the words a good article really uses.

Rows that depend on the niche's `niche.md` front matter:

- `internal_links: false` (set by the person; the default is `true` for every profile): leave `internal_links` out
  or empty. A non-empty list is a problem, and the "the map plans a link" problem is not raised. The
  rendered brief says "Internal links: off".
- `writing_standards: seo-acuity` with links on: at least one `internal_links` item while the map has
  another page, and `target_length.min_words` at least the article type's floor (informational and
  comparison 1500, how-to 2000, commercial-service 800; a commercial-service `max_words` at most 1200).
- `writing_standards: default` ignores every field of the next section.

## Under `writing_standards: seo-acuity` (every row is a problem unless marked warning)

| Field | Type | Rule | Where it comes from |
|-------|------|------|---------------------|
| `article_type` | string | `informational`, `comparison`, `how-to` or `commercial-service`; equals the type of the format (`what_is`, `hub`, `listicle`, `review` informational; `comparison`; `how_to`, `guide` how-to; `service_page` commercial-service) | the format |
| `tone` | string | `formal-specialist`, `friendly` or `motivational` | ask the person |
| `search_intent_statement` | string | at least 6 words: "Someone searching this wants ..." | data.json `serp`, `classification.intent` |
| `information_gain_items` | list | at least 3 strings, each at least 4 words; `information_gain` stays as their summary | the interview |
| `originality_signal` | string | at least 6 words: what only this client can say | ask the person |
| `topic_terms` | list | 10-15 non-empty strings | data.json `terms` and `common_headings` |
| `audience_terms` | list | 5-10 non-empty strings: words the reader uses | data.json `questions`, the interview |
| outline item `answers` | string | every item (H2 and H3) has one: the question the section answers | you |
| `conversion.offer` | string | the client's product or service this page sells | ask the person |
| `conversion.soft_cta_spots` | list | 2-3 strings: where the body mentions the offer | you |
| `conversion.objections` | list | 2-3 objects `{"objection": "...", "answered_in": "<section>"}`; `answered_in` is a suggestion for the writer, and the review accepts an answer in the body or the FAQ | ask the person |
| `conversion.hard_cta_heading` | string | a command verb that names the value | you, with the person |
| `conversion.cta_button` | string | the button code, verbatim; empty is a warning (the writer puts `[CTA button placeholder]`) | ask the person |
| `must_cover.questions` | list | 3-6 items: they are the FAQ | data.json `questions` (PAA) |
| `sources_section` | boolean | `true` only for a non-commercial article; when true the outline has an item with `section: "sources"`, when false none | ask the person |
| `source_content` | list | files under the niche's `sources/`, URLs or notes of the client's own material; empty is a warning | ask the person |

The format's required sections must include `hard_cta`, `conclusion` and `faq`; give each an outline
item. The rendered brief names the writing rules file (`plugin: ...`) and shows the plan, the
conversion map and the terms.

## Recommended (a warning when missing)

| Field | Type | Rule |
|-------|------|------|
| `meta_title` | string | at most 60 characters |
| `meta_description` | string | at most 155 characters |
| `secondary_keywords` | list of strings | every secondary keyword of the map page |
| `cta` | string | what the reader does at the end (niche.md `## CTA الافتراضي` unless the interview changed it). Under seo-acuity it is only the reader's goal: the draft's button is `conversion.cta_button` and its heading `conversion.hard_cta_heading`, and the render says so |
| `sources` | list of strings | the sources this article must cite (niche.md `## المصادر المعتمدة` plus the interview) |
| `answers` | list | `{"question": "...", "answer": "..."}` for every interview question: the record of the interview |

## Optional

| Field | Type | Rule |
|-------|------|------|
| `forbidden` | list of strings | what this article must not say or do, beyond niche.md |
| `serp_references` | list | rows `{"position", "title", "url", "content_type", "content_format"}`; left out, the render takes data.json `serp_references` |
| `created_at` | string | ISO date |

## A complete example

```json
{
  "page_id": "fadl-surat-al-kahf",
  "title": "فضل سورة الكهف يوم الجمعة: ما صح فيه وما لم يصح",
  "meta_title": "فضل سورة الكهف يوم الجمعة وما صح فيه",
  "meta_description": "ما ثبت في فضل قراءة سورة الكهف يوم الجمعة، ووقت قراءتها، ودرجة الأحاديث الواردة فيها بمصادرها.",
  "main_keyword": "فضل سورة الكهف",
  "secondary_keywords": ["فضل قراءة سورة الكهف يوم الجمعة"],
  "classification": {"intent": "informational", "content_type": "blog_post", "content_format": "guide",
                     "content_angle": "", "confidence": 0.82},
  "format_id": "guide",
  "featured_snippet_target": "paragraph",
  "target_length": {"min_words": 1200, "max_words": 1750},
  "audience": "مسلم بيقرا الكهف كل جمعة وعايز يعرف الفضل الثابت بمصدره",
  "information_gain": "جدول بدرجة كل حديث في فضل الكهف ومصدره بدل سرد الأحاديث من غير تخريج",
  "cta": "اقرأ تفسير سورة الكهف كاملًا",
  "outline": [
    {"level": 2, "text": "ما الذي صح في فضل سورة الكهف؟", "section": "subtopics", "notes": "الأحاديث مع درجتها"},
    {"level": 3, "text": "النور ما بين الجمعتين", "section": "subtopics", "notes": ""},
    {"level": 2, "text": "أسئلة شائعة", "section": "faq", "notes": "من PAA"}
  ],
  "must_cover": {
    "subtopics": [{"id": "st1", "label": "النور بين الجمعتين", "terms": ["النور", "ما بين الجمعتين"]}],
    "entities": [{"id": "en1", "label": "الدجال", "terms": ["الدجال"]}],
    "questions": [{"id": "q1", "text": "متى تقرأ سورة الكهف يوم الجمعة؟"}]
  },
  "internal_links": [{"target": "tafsir-surat-al-kahf", "anchor_hint": "تفسير سورة الكهف"}],
  "sources": ["صحيح مسلم", "سنن البيهقي مع تخريج الألباني"],
  "forbidden": ["ذكر أحاديث موضوعة كأنها ثابتة"],
  "answers": [{"question": "زاوية المقال؟", "answer": "التمييز بين الثابت وغير الثابت"}],
  "created_at": "2026-12-04"
}
```

The outline above is cut short to keep the example readable: a real guide brief has an item for every
required section of its format and at least as many H2 as the format asks for.

### The extra fields under `writing_standards: seo-acuity`

Added to the same brief (lists cut short; the table above gives the counts each list needs):

```json
{
  "article_type": "how-to",
  "tone": "formal-specialist",
  "search_intent_statement": "Someone searching this wants to know which Kahf hadiths are authentic and when to read it",
  "information_gain_items": ["جدول بدرجة كل حديث في فضل الكهف ومصدره", "وقت القراءة من مغرب الخميس لمغرب الجمعة بدليله",
                             "التفريق بين فضل الحفظ وفضل القراءة"],
  "originality_signal": "قاعدة الدورة: لا نذكر فضلًا إلا بدرجة حديثه ومصدره",
  "topic_terms": ["سورة الكهف", "يوم الجمعة", "النور ما بين الجمعتين"],
  "audience_terms": ["أقرأ الكهف", "إمتى أقراها"],
  "outline": [
    {"level": 2, "text": "ما الذي صح في فضل سورة الكهف؟", "section": "subtopics", "notes": "",
     "answers": "ما الأحاديث الثابتة في فضل سورة الكهف؟"},
    {"level": 2, "text": "سجّل في دورة التفسير الآن", "section": "hard_cta", "notes": "",
     "answers": "كيف أتعلم تفسير السورة كاملًا؟"}
  ],
  "conversion": {
    "offer": "دورة تفسير سورة الكهف",
    "soft_cta_spots": ["بعد جدول الأحاديث", "في قسم وقت القراءة"],
    "objections": [{"objection": "مفيش وقت للدورة", "answered_in": "faq"},
                   {"objection": "التفسير صعب على المبتدئ", "answered_in": "subtopics"}],
    "hard_cta_heading": "سجّل في دورة التفسير الآن",
    "cta_button": "[سجّل الآن](https://example.org/kahf-course)"
  },
  "sources_section": true,
  "source_content": ["sources/course-outline.md"]
}
```
