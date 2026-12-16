# plan.json

One per article, in `<client folder>/blog-images/<article-slug>/plan.json`. Validated against the kit by both scripts; every problem is listed at once.

```json
{
  "article": { "slug": "how-to-teach-kids-quran-at-home", "title": "How to Teach Your Child the Quran at Home", "source": "<path or URL>" },
  "featured": {
    "eyebrow": "Quran · Ages 4–12",
    "headline": "How to Teach Your Child the Quran at Home",
    "highlight": "Quran",
    "subline": "A calm daily routine that actually sticks",
    "pills": ["Live 1-to-1", "Free trial", "Monthly report"],
    "scene": "an open Mushaf resting on a small wooden rehal stand",
    "alt": "Flat illustration of an open Mushaf on a wooden rehal stand",
    "badges": [{ "text": "ق", "bg": "#EA580C", "color": "#FFFFFF" }],
    "pick": "featured-v2.png"
  },
  "inline": [
    {
      "id": "daily-routine",
      "after_heading": "Build a 15-minute daily routine",
      "purpose": "show the one-to-one home setting",
      "scene": "Adam sits at a tidy home desk smiling at a laptop where his teacher waves from the screen",
      "characters": ["adam"],
      "alt": "Adam learning Quran one-to-one with his teacher on a laptop at home",
      "caption": null,
      "pick": "daily-routine-v1.png"
    }
  ]
}
```

| Field | Rule |
|---|---|
| `article.slug` | lowercase-hyphen; becomes the file-name prefix |
| `featured.headline` | required; must fit 3 lines (compose errors otherwise) |
| `featured.highlight` | optional; must appear exactly in the headline; one word or short phrase |
| `featured.pills` | ≤ 3 |
| `featured.badges` | optional override of `template.badges` (≤ 4); written by code, so Arabic letters are safe here |
| `featured.characters` | not allowed (the featured image uses the kit's featured style) |
| `inline[].style` | optional override of `slots.inline.style` (a key of `styles`), e.g. `flat` for a drawn diagram |
| `inline` | count within `slots.inline.count`; `id` unique slug, not `featured` |
| `inline[].characters` | keys from the kit's `characters` |
| `*.alt` | required, ≤ 125 characters |
| `*.pick` | raw file to use when a slot has more than one variant |

Output file names: `<slug>-featured.webp`, `<slug>-og.webp`, `<slug>-<id>.webp`.
