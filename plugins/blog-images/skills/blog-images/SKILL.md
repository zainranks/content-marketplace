---
name: blog-images
description: Makes on-brand, non-photographic blog images for any client from its brand kit — one featured image (plus Open Graph copy) and 2–4 inline images per article — then checks them and hands over WebP files, alt text and placements. Use when the user wants images for a blog post or article, a featured image, a blog thumbnail, inline/in-article images, or a new client's brand kit for blog images; Arabic cues: صور البلوج، صور المقال، الصورة البارزة، فيتشر ايمدج، صور جوه المقال، ثمبنيل المقال، براند كيت للعميل.
---

# Blog images

One pipeline for every client. What changes per client is its **brand kit** (`<client folder>/brand-kit/brand.yaml` + assets). The AI image model only paints the picture: **text, Arabic letters and logos are never generated**; the compose step adds them from the kit.

```
article ─► 1 plan.json ─► 2 prompts ─► 3 raw/ (drawn SVG or AI images) ─► 4 pick ─► 5 compose + QA ─► 6 review ─► deliver
```

**The job is the full set**: the featured image plus every inline image in the plan. Choose the route for each image in step 1, before making anything, so nothing is left for "later".

Run every step with `blog-images <command>`. If the shell doesn't find it, use `"${CLAUDE_PLUGIN_ROOT}/bin/blog-images"`. The first run installs the scripts' dependencies. Every machine needs Node.js 20+ and Google Chrome; if the command says one is missing, tell the user which one.

Each article gets a job folder: `<client folder>/blog-images/<article-slug>/`.

## 0. Find the kit

Look for `brand-kit/brand.yaml` in the client's folder. Kits hold the client's assets (logo, characters), so they live with the client's files, never inside this plugin. No kit → build one first with `${CLAUDE_PLUGIN_ROOT}/references/brand-kit-spec.md` (onboarding + calibration), and don't make article images until the kit is calibrated.

## 1. Plan the images → `plan.json`

Read the whole article, then write the plan (format: `${CLAUDE_PLUGIN_ROOT}/references/plan-spec.md`).

- **Featured**: the article's promise in ≤ 8 words for the headline (the template shrinks it to 3 lines and errors past that), one `highlight` word that appears exactly in it, an optional short subline and ≤ 3 pills taken from the kit's proof points. The `scene` is **one simple object or symbol** that stands for the topic. No people unless the kit's featured style allows it.
- **Inline (count from `slots.inline.count`)**: each one has a job in the article: show the setting, a step, a before/after, a moment the reader should picture. If an image doesn't explain anything, leave it out. Put it after a real H2 copied word for word into `after_heading`, and spread the images across the article.
- Use the kit's characters by key, and only in the style that owns them.
- **Route per image** (write it down before step 2):
  - **Drawn**: you write the SVG. This works for flat styles: objects, icons, diagrams, comparisons, steps. Set `"style": "flat"` on an inline slot to override the kit's inline style. Text in these images is fine, because it's set in the brand font by code. Arabic must be real words, proofread.
  - **Model**: an image model, needed for 3D characters or rich scenes. No API is wired in yet, so this means the user generates from `prompts.md`.
  - If a slot needs the model and the user can't generate now, switch it to drawn, or tell them up front. Never deliver part of the set silently.
- Good drawn inline images turn the article's key idea into one picture: a numbered path, an A-vs-B comparison, a "what you can't see" example. Use one highlight per image in the kit's primary colour, only the kit's colours, and a small wordmark at the bottom on all of them or none.
- Before writing any scene, check it against `rules.dont`. For religious brands: never depict prophets, angels or holy faces, never illustrate verses literally, and keep the Mushaf off the floor.
- **Alt text**: what the image shows plus the topic, in natural words, ≤ 125 characters, no keyword stuffing.

## 2. Prompts

```bash
blog-images prompts --kit <kit dir> --job <job dir>
```
This writes `prompts.json` (for an API) and `prompts.md` (to copy and paste), and creates `raw/`.

## 3. Generate → `raw/<slot>-v1.png`, `-v2`, …

**Drawn slots**: write `source/<slot>.svg` at the slot's size (featured art: `art_size` on a plain background colour; inline: `slots.inline.size`). Use `font-family="Brand"` for Latin text and the kit's Arabic family for Arabic. Then:
```bash
blog-images draw --kit <kit dir> --job <job dir> [--only <ids>]
```
This writes the next free `raw/<slot>-vN.png`. Read each PNG before going on: clipped icons, overlaps, text touching card edges.

**Model slots**: no image API is wired in yet. Give the user `prompts.md`: they generate in their tool, upload the listed reference images, and save each result under the given name. Ask for **2–3 variants per slot**. The featured art must sit on a plain solid background (the compose step removes it); a busy background shows up as a box.

## 4. Pick the variants

Open every raw variant (Read the files) and choose per slot. Reject any variant that has:
- text, letters, fake Arabic or a watermark
- a character that drifts from its reference (outfit, colours, proportions)
- broken hands or faces
- anything listed in `rules.dont`
- the wrong style for the slot (3D and flat mixed in one image)

Write the choice into `plan.json` as `"pick": "<file name>"` on that slot. If no variant is good, refine the scene and go back to step 3. Don't compose a bad image.

## 5. Compose + automatic QA

```bash
blog-images compose --kit <kit dir> --job <job dir>
```
Add `--only featured` (or any slot ids, comma-separated) to compose some slots before the rest are generated. It writes `final/<slug>-featured.webp`, `final/<slug>-og.webp`, `final/<slug>-<id>.webp`, `manifest.json`, `qa.json` and `review.png`. It exits 1 on errors.

| Code | Level | Fix |
|---|---|---|
| `TEXT_OVERFLOW` | error | Shorten the headline or subline in plan.json; never edit the template to pass. |
| `WRONG_SIZE` | error | Script bug: report it, don't hand over. |
| `ART_VANISHED` | error | The subject is the same colour as its background. Regenerate with more contrast. |
| `BACKGROUND_NOT_PLAIN` | warn | Regenerate the featured art isolated on a plain background. |
| `OFF_PALETTE` | warn | Look at the listed colours; regenerate if they dominate the picture. |
| `RAW_LOWRES` / `TOO_HEAVY` | warn | Generate at the prompt size / accept or simplify the image. |

## 6. Review, then deliver

Read `review.png` and check every image as a reader would see it:
- The featured image reads clearly at small size.
- Light parts of the subject didn't disappear (background removal only takes what touches the edge).
- The images look like one series.
- Nothing breaks `rules.dont`.
- Each alt text matches its picture.

Fix what you can (back to step 1, 3 or 4), then hand over in the user's language.

**An article is done only when every slot in the plan is in `final/`.** A delivery without all the inline images is partial. Its first line must say so ("جاهز X من Y"), name each missing image and the reason, and offer the fastest way to finish it. Don't deliver the featured image on its own as if it were the full job.

```
الصور جاهزة: <X> من <Y> — <job dir>/final
- Featured + OG: <files>
- جوه المقال: <file> بعد «<H2>» … (one line each)
- ناقص: <slot> بعد «<H2>»: <why> → <fastest way to finish>   (omit when complete)
- ملاحظات: <warnings left, or "لا يوجد">
```
Show `review.png`. Change requests ("غيّر الصورة التانية", "العنوان أقصر") go back to the step they touch. Keep earlier raw variants.

## Tests

```bash
blog-images test
```
