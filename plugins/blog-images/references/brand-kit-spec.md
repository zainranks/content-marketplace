# Brand kit: spec and new-client onboarding

A kit is a folder in the client's project: `brand-kit/brand.yaml` plus the files it points to (paths are relative to the kit). The scripts validate it on every run and list all problems at once. Minimal working example: `${CLAUDE_PLUGIN_ROOT}/tests/fixtures/kit/brand.yaml`. Kits hold the client's assets, so they live with the client's files, never inside this plugin.

## Fields

| Key | What it holds |
|---|---|
| `client` | `id` (slug), `name`, `site`, `language` |
| `palette[]` | `{ name, hex, role }`: every brand colour; also the palette check's reference |
| `typography` | `family`, `font_file` (woff2, must cover the weights 500–800), optional `arabic_family` / `arabic_font_file` for badges |
| `styles.<key>` | one per illustration style: `lead` (opening words of the prompt), `framing.featured` / `framing.inline`, `prompt` (style block: look, palette, mood), `negative`, `extra_colors` (non-brand colours the style needs, e.g. skin tones), `refs` (approved style images) |
| `characters.<key>` | `name`, `descriptor` (exact look in words), `ref` (image file); used only in the style that owns them |
| `slots.featured` | `style`, `size` (thumbnail), `og_size`, `art_size` (what the model paints for the circle), `max_kb` |
| `slots.inline` | `style`, `size`, `max_kb`, `count: [min, max]` |
| `template` | `colors` (background, headline, highlight, subline, backdrop, backdrop_edge, eyebrow_bg, eyebrow_text, pill_text, pill_border), `sparkle_color`, `badges` (≤ 4 letter circles), `footer` (`wordmark` with coloured `parts`, or `logo` with `file`) |
| `rules` | `do[]`, `dont[]`: used when planning and in the vision review |
| `qa` | `max_delta_e` (how close counts as a brand colour), `min_palette_share` |

## Onboarding a new client

1. **Collect**: the brand guideline (PDF or site), the logo files, the font (woff2, or a free equivalent), any mascots/characters, and 3–5 images the client already likes on their own site.
2. **Write `brand.yaml`**:
   - Palette, typography and rules come straight from the guideline.
   - Choose **one style per slot** and write its style block from the guideline's image section. If the guideline has no illustration style, propose one (flat vector, soft 3D, isometric, editorial line + fill) and get the user's OK first. The images must be non-photographic.
   - Map the template colours to the guideline: light background, dark headline, primary colour as highlight and eyebrow.
   - Rules: copy every "don't" from the guideline. Add industry ones (religious, medical, kids) as needed.
3. **Validate**: run `prompts.mjs` on a sample plan. It fails with a list if the kit is incomplete.
4. **Calibrate (don't skip this)**:
   - Take one real article and generate 3 variants per slot from `prompts.md`.
   - The user or the client picks the best 4–6 images. Copy them into `brand-kit/style-refs/` and list them in that style's `refs`, so every later prompt uploads them as style references.
   - Adjust the style block if the picks share something the prompt didn't ask for.
   - Without this step the style drifts from article to article.
5. **Record** in the kit's header comment: the date, the source guideline version, and who approved the calibration.
