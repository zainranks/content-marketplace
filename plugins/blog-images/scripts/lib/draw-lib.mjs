// Draw step: renders hand-written SVG illustrations (job/source/<slot>.svg)
// into raw images at the slot's size, with the brand font loaded as
// font-family "Brand" (and the kit's Arabic font, if any, as "BrandArabic").
// This is the no-model route for flat styles: Claude writes the SVG.

import { readFile, writeFile, readdir, mkdir } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { loadKit, kitPath } from './kit.mjs';
import { loadPlan, slotList } from './plan.mjs';
import { launchBrowser, newSafePage } from './browser.mjs';

const VERSION_PATTERN = /-v(\d+)\.(png|jpe?g|webp)$/;

export class DrawError extends Error {}

async function nextRawName(rawDir, slotId) {
  const files = existsSync(rawDir) ? await readdir(rawDir) : [];
  const versions = files
    .filter((f) => f.startsWith(`${slotId}-v`))
    .map((f) => Number(f.match(VERSION_PATTERN)?.[1] ?? 0));
  return `${slotId}-v${Math.max(0, ...versions) + 1}.png`;
}

async function fontCss(kit) {
  const t = kit.typography;
  const brand = (await readFile(kitPath(kit, t.font_file))).toString('base64');
  const rules = [`@font-face{font-family:"Brand";src:url(data:font/woff2;base64,${brand}) format("woff2");font-weight:100 900}`];
  if (t.arabic_font_file) {
    const arabic = (await readFile(kitPath(kit, t.arabic_font_file))).toString('base64');
    rules.push(`@font-face{font-family:"BrandArabic";src:url(data:font/ttf;base64,${arabic})}`);
  }
  return rules.join('\n');
}

function slotSize(kit, slot) {
  return slot.kind === 'featured' ? kit.slots.featured.art_size : kit.slots.inline.size;
}

function pageHtml(css, svg, [width, height]) {
  return `<!doctype html><html><head><meta charset="utf-8"><style>${css}
*{margin:0;padding:0}html,body{width:${width}px;height:${height}px;overflow:hidden}
svg{display:block;width:${width}px;height:${height}px}</style></head><body>${svg}</body></html>`;
}

/** Renders every source/<slot>.svg; returns [{ slot, file }]. only: optional slot ids. */
export async function drawSources({ kitDir, jobDir, only }) {
  const kit = await loadKit(kitDir);
  const plan = await loadPlan(path.join(jobDir, 'plan.json'), kit);
  const sourceDir = path.join(jobDir, 'source');
  const rawDir = path.join(jobDir, 'raw');
  const slots = slotList(plan)
    .filter((s) => !only?.length || only.includes(s.id))
    .filter((s) => existsSync(path.join(sourceDir, `${s.id}.svg`)));
  if (!slots.length) throw new DrawError(`No source/<slot>.svg files for this plan in ${sourceDir}`);
  await mkdir(rawDir, { recursive: true });
  const css = await fontCss(kit);
  const browser = await launchBrowser();
  try {
    const page = await newSafePage(browser);
    const written = [];
    for (const slot of slots) {
      const size = slotSize(kit, slot);
      const svg = await readFile(path.join(sourceDir, `${slot.id}.svg`), 'utf8');
      await page.setViewportSize({ width: size[0], height: size[1] });
      await page.setContent(pageHtml(css, svg, size), { waitUntil: 'load' });
      await page.evaluate(() => document.fonts.ready);
      const name = await nextRawName(rawDir, slot.id);
      await writeFile(path.join(rawDir, name), await page.screenshot({ type: 'png' }));
      written.push({ slot: slot.id, file: `raw/${name}` });
    }
    return written;
  } finally {
    await browser.close();
  }
}
