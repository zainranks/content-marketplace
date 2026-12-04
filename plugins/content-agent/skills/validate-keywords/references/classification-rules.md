# Classification rules — how a SERP becomes a page decision

The script classifies first (`content-agent validate run`); an agent settles only what the script
left unsure (`content-agent validate queue`); a person makes the final decision in
`decisions/validation.csv`. These are the rules all three follow.

## 1. What is classified

For every keyword the script reads the organic top 10 and the SERP features:

- **Page type** — `blog_post`, `service_page`, `product_page`, `category_page`, `landing_page`,
  `tool`, `video`, `forum`, `hub`, or a custom type of the niche. `homepage`, `social` and
  `directory` are only observed: a site does not build a page to rank among them.
- **Format** (for a `blog_post`) — `guide`, `how_to`, `listicle`, `what_is`, `comparison`, `review`,
  `news`, `template`.
- **Angle** — a modifier at least 3 of the top-10 titles share (للمبتدئين، خطوة بخطوة، مجاني، PDF،
  the current year ...).

## 2. The signals, strongest first

| Signal | Examples |
|--------|----------|
| A. the kind of site | video platforms, forums, social networks, stores, reference sites, directories, publishers |
| B. the URL | `/product/`, `/category/`, `/blog/`, `/services/`, `/tools/`, the home page |
| C. the title and the snippet | price, rating, publish date; "how to", "what is", "vs", "best 10", "review" |
| SERP features | local pack → service page; shopping → product or category; video carousel → video; top stories → news; a paragraph featured snippet → what is; a table → comparison; a list → how to or listicle |

A result is **strong** when two signals agree, **weak** with one, **unknown** with none.

## 3. From results to a verdict

Each result votes for its type with the weight of its position: positions 1–3 count 3, 4–6 count 2,
7–10 count 1. A SERP feature adds a vote of weight 3.

| Status | When | What happens |
|--------|------|--------------|
| `clear` | one type has at least 60% of the weight (`type_dominance_share`) | the script's suggestion stands unless a person changes it |
| `mixed_two` | the top two types together have more than 80% (`two_type_mixed_share`) | queue: an agent judges, a person decides |
| `mixed` | no type and no pair dominates | queue; usually a person's call |
| `uncertain` | more than 40% of the weight is weak or unknown (`max_unknown_share`) | queue: read the pages (`content-agent validate onpage`) or judge |
| `no_serp` | nothing came back | a person decides, or the keyword is dropped |

`format_split` is flagged when no format has 50% (`format_dominance_share`): the brief then has to
pick the format on purpose.

## 4. Settling the queue (agent)

For each keyword in `content-agent validate queue --json`:

1. Read the results the script could not label: their titles, URLs and snippets. Open nothing else
   unless the person asked for it; `content-agent validate onpage` reads the pages and is paid.
2. Decide the type (and the format for a `blog_post`) that a page of this site would need to rank.
   Weigh the top 3 most: Google shows what it thinks answers the query first.
3. Record it with one sentence of evidence that names results:

   `content-agent validate set "<keyword>" --type <type> --format <format> --by agent --reason "<why>"`

4. Leave a keyword alone when two different pages are really competing (for example videos and
   articles in equal measure). Say so in your report: that is the person's call (`mixed → ✋`).

An agent never writes `decisions/validation.csv`, never decides `keep` or `drop`, and never
classifies to please a page the site already has: the SERP decides.

## 5. Grouping keywords into pages

Two keywords become one page when their top 10 share at least 4 URLs (`min_shared_urls`) and the
same format. The keyword with the larger search volume is the head; the others are suggested as
`merge → <head keyword>`. `content-agent validate groups` shows the groups and the shared URLs.

## 6. The decisions (person)

One decision per keyword in the `decision` column of `decisions/validation.csv`:

| Decision | Meaning |
|----------|---------|
| `keep` | a page for this keyword, as classified |
| `merge → <keyword>` | covered by the page of another keyword in the file |
| `separate page` | its own page even though it was a secondary keyword |
| `different page type` | a page of the type the SERP wants, not the site's default |
| `not a fit` | the SERP wants a page type the site does not build |
| `drop (no volume)` | below the minimum search volume |
| `drop (wrong intent)` | the SERP serves another need (home pages, social profiles, directories) |
| `new` | a suggestion (People Also Ask, related searches) the person adds |

`mixed → ✋` is the script's question, never a final decision. A page decision on a `mixed`,
`mixed_two`, `uncertain` or `no_serp` keyword needs `final_type` (and `final_format` for a
`blog_post`). Then the person approves: `content-agent approve validation --by "<name>"`.

## 7. Calibration (plan 5.7)

On the first run of a niche, a person labels up to 50 keywords by hand from
`reports/calibration-serps.md` (`content-agent calibrate init`, then `decisions/calibration.csv`), and
`content-agent calibrate score` compares them with the script. Below 90% agreement, look at
`reports/calibration.md`: it shows where the script and the person differ and how other weights
would score. Calibration is advice, not a gate.

## 8. Intent shift (plan 5.6)

A SERP changes over time. A brief re-checks the classification of a page classified more than 60
days ago (`classification_max_age_days`), and `content-agent coverage audit --recheck-serp` re-checks
written and published pages. A change of type or format marks the page `needs_rewrite` until a
person decides (`brief reclassify` or `brief keep`, `coverage keep`).
