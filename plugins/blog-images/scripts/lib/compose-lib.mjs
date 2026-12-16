// Compose step: turns the chosen raw AI images of a job into the final,
// branded WebP files, a manifest for publishing, a QA report and a
// review sheet (review.png) showing every final image.

import { readFile, writeFile, mkdir, readdir } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { loadKit, kitPath, allowedColors } from './kit.mjs';
import { loadPlan, slotList, outputName } from './plan.mjs';
import { launchBrowser, newSafePage, encodeWebp, imageSize, samplePixels, toDataUrl, knockOutBackground } from './browser.mjs';
import { buildFeaturedHtml, FIT_SCRIPT } from './featured-html.mjs';
import { paletteReport } from './color.mjs';
import * as qa from './qa.mjs';
import { reviewSheetHtml } from './review-sheet.mjs';

const KB = 1024;
const RAW_PATTERN = (id) => new RegExp(`^${id}-v\\d+\\.(png|jpe?g|webp)$`);

export class ComposeError extends Error {}

async function findRaw(jobDir, slot) {
  const rawDir = path.join(jobDir, 'raw');
  if (slot.pick) {
    const picked = path.resolve(rawDir, slot.pick);
    if (path.dirname(picked) !== path.resolve(rawDir)) return { problem: `${slot.id}: pick must be a file name inside raw/` };
    return existsSync(picked) ? { file: picked } : { problem: `${slot.id}: pick "${slot.pick}" not found in raw/` };
  }
  const files = existsSync(rawDir) ? (await readdir(rawDir)).filter((f) => RAW_PATTERN(slot.id).test(f)) : [];
  if (files.length === 1) return { file: path.join(rawDir, files[0]) };
  if (!files.length) return { problem: `${slot.id}: no raw image (expected raw/${slot.id}-v1.png)` };
  return { problem: `${slot.id}: ${files.length} variants (${files.join(', ')}); set "pick" in plan.json` };
}

async function resolveRaws(jobDir, slots) {
  const found = await Promise.all(slots.map((slot) => findRaw(jobDir, slot)));
  const problems = found.filter((f) => f.problem).map((f) => f.problem);
  if (problems.length) throw new ComposeError(`Missing raw images:\n- ${problems.join('\n- ')}`);
  return new Map(slots.map((slot, i) => [slot.id, found[i].file]));
}

async function loadFeaturedAssets(kit, artBuffer) {
  const t = kit.typography;
  const footer = kit.template.footer;
  return {
    art: toDataUrl(artBuffer),
    brandFont: `data:font/woff2;base64,${(await readFile(kitPath(kit, t.font_file))).toString('base64')}`,
    arabicFont: t.arabic_font_file
      ? `data:font/ttf;base64,${(await readFile(kitPath(kit, t.arabic_font_file))).toString('base64')}` : null,
    logo: footer.type === 'logo' ? toDataUrl(await readFile(kitPath(kit, footer.file))) : null,
  };
}

async function renderFeatured(page, kit, featured, assets, [width, height]) {
  await page.setViewportSize({ width, height });
  await page.setContent(buildFeaturedHtml(kit, featured, assets, { width, height }), { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  const fit = await page.evaluate(FIT_SCRIPT);
  const png = await page.screenshot({ type: 'png' });
  return { png, fit };
}

async function writeWebp(page, ctx, { name, source, size, maxKb }) {
  const webp = await encodeWebp(page, source, { width: size[0], height: size[1], maxBytes: maxKb * KB });
  await writeFile(path.join(ctx.finalDir, name), webp.buffer);
  const actual = await imageSize(page, webp.buffer);
  const issues = qa.checkOutput({ file: name, bytes: webp.bytes, maxKb, ...actual, expected: size });
  return { file: `final/${name}`, ...actual, bytes: webp.bytes, quality: webp.quality, issues };
}

async function rawChecks(page, ctx, slot, rawBuffer, target) {
  const styleKey = slot.style ?? ctx.kit.slots[slot.kind].style;
  const report = paletteReport(await samplePixels(page, rawBuffer), allowedColors(ctx.kit, styleKey), ctx.kit.qa.max_delta_e);
  const size = await imageSize(page, rawBuffer);
  return {
    report,
    issues: [
      ...qa.checkPalette({ slot: slot.id, report, minShare: ctx.kit.qa.min_palette_share }),
      ...qa.checkRawResolution({ slot: slot.id, ...size, target }),
    ],
  };
}

async function composeFeatured(page, ctx, slot, rawBuffer) {
  const cfg = ctx.kit.slots.featured;
  const cutout = await knockOutBackground(page, rawBuffer);
  const assets = await loadFeaturedAssets(ctx.kit, cutout.buffer);
  const outputs = [{ key: 'featured', size: cfg.size }];
  if (cfg.og_size) outputs.push({ key: 'og', size: cfg.og_size });
  const files = [];
  const issues = qa.checkKnockout({ slot: slot.id, removedShare: cutout.removedShare });
  for (const out of outputs) {
    const { png, fit } = await renderFeatured(page, ctx.kit, slot, assets, out.size);
    const name = outputName(ctx.plan, out.key);
    const written = await writeWebp(page, ctx, { name, source: png, size: out.size, maxKb: cfg.max_kb });
    issues.push(...qa.checkFit({ fit }), ...written.issues);
    files.push({ role: out.key, ...written, fit, issues: undefined });
  }
  const raw = await rawChecks(page, ctx, slot, rawBuffer, cfg.art_size);
  return { slot, files, palette: raw.report, issues: [...issues, ...raw.issues] };
}

async function composeInline(page, ctx, slot, rawBuffer) {
  const cfg = ctx.kit.slots.inline;
  const name = outputName(ctx.plan, slot.id);
  const written = await writeWebp(page, ctx, { name, source: rawBuffer, size: cfg.size, maxKb: cfg.max_kb });
  const raw = await rawChecks(page, ctx, slot, rawBuffer, cfg.size);
  return { slot, files: [{ role: 'inline', ...written, issues: undefined }], palette: raw.report,
    issues: [...written.issues, ...raw.issues] };
}

function manifestOf(plan, results, raws, jobDir) {
  return {
    article: plan.article,
    composed_at: new Date().toISOString(),
    images: results.flatMap(({ slot, files, palette }) => files.map((f) => ({
      slot: slot.id,
      role: f.role,
      file: f.file,
      width: f.width,
      height: f.height,
      kb: Math.round(f.bytes / KB),
      alt: slot.alt,
      placement: slot.kind === 'featured' ? f.role : { after_heading: slot.after_heading },
      caption: slot.caption ?? null,
      raw: path.relative(jobDir, raws.get(slot.id)),
      palette_share: palette.onPaletteShare,
    }))),
  };
}

async function writeReviewSheet(page, jobDir, manifest) {
  const images = await Promise.all(manifest.images.map(async (img) => ({
    ...img, src: toDataUrl(await readFile(path.join(jobDir, img.file))),
  })));
  await page.setViewportSize({ width: 1400, height: 800 });
  await page.setContent(reviewSheetHtml(manifest.article, images), { waitUntil: 'load' });
  await page.screenshot({ path: path.join(jobDir, 'review.png'), fullPage: true });
}

function selectSlots(plan, only) {
  const all = slotList(plan);
  if (!only?.length) return all;
  const unknown = only.filter((id) => !all.some((s) => s.id === id));
  if (unknown.length) throw new ComposeError(`Unknown slot(s): ${unknown.join(', ')}; plan has ${all.map((s) => s.id).join(', ')}`);
  return all.filter((s) => only.includes(s.id));
}

/** only: optional list of slot ids to compose (e.g. ['featured']); default all. */
export async function compose({ kitDir, jobDir, only }) {
  const kit = await loadKit(kitDir);
  const plan = await loadPlan(path.join(jobDir, 'plan.json'), kit);
  const slots = selectSlots(plan, only);
  const raws = await resolveRaws(jobDir, slots);
  const ctx = { kit, plan, finalDir: path.join(jobDir, 'final') };
  await mkdir(ctx.finalDir, { recursive: true });
  const browser = await launchBrowser();
  try {
    const page = await newSafePage(browser);
    const results = [];
    for (const slot of slots) {
      const rawBuffer = await readFile(raws.get(slot.id));
      const fn = slot.kind === 'featured' ? composeFeatured : composeInline;
      results.push(await fn(page, ctx, slot, rawBuffer));
    }
    const manifest = manifestOf(plan, results, raws, jobDir);
    const report = qa.summarise(results.flatMap((r) => r.issues));
    await writeFile(path.join(jobDir, 'manifest.json'), JSON.stringify(manifest, null, 2));
    await writeFile(path.join(jobDir, 'qa.json'), JSON.stringify(report, null, 2));
    await writeReviewSheet(page, jobDir, manifest);
    return { manifest, report };
  } finally {
    await browser.close();
  }
}
