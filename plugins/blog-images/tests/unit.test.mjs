import { test } from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { hexToRgb, rgbToHex, paletteReport } from '../scripts/lib/color.mjs';
import { loadKit, validateKit, KitError } from '../scripts/lib/kit.mjs';
import { validatePlan, slotList, outputName } from '../scripts/lib/plan.mjs';
import { buildPrompt, promptsMarkdown } from '../scripts/lib/prompts.mjs';
import { buildFeaturedHtml, escapeHtml } from '../scripts/lib/featured-html.mjs';
import * as qa from '../scripts/lib/qa.mjs';
import { samplePlan } from './fixtures/sample-plan.mjs';

const KIT_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures', 'kit');


test('hex round-trips through RGB', () => {
  assert.deepEqual(hexToRgb('#EA580C'), [234, 88, 12]);
  assert.equal(rgbToHex([234, 88, 12]), '#EA580C');
  assert.throws(() => hexToRgb('orange'));
});

test('paletteReport counts on-palette pixels and groups the rest', () => {
  const pixels = [[234, 88, 12], [235, 90, 14], [128, 0, 255], [128, 0, 255]];
  const report = paletteReport(pixels, ['#EA580C'], 10);
  assert.equal(report.onPaletteShare, 0.5);
  assert.equal(report.topOffPalette.length, 1);
  assert.equal(report.topOffPalette[0].share, 0.5);
});

test('the fixture kit loads and is frozen', async () => {
  const kit = await loadKit(KIT_DIR);
  assert.equal(kit.client.id, 'test-client');
  assert.ok(Object.isFrozen(kit));
});

test('validateKit reports missing pieces instead of throwing', () => {
  const problems = validateKit({ client: { id: 'Bad Id' }, palette: [{ hex: 'red' }] }, KIT_DIR);
  assert.ok(problems.some((p) => p.includes('client.id')));
  assert.ok(problems.some((p) => p.includes('palette[0].hex')));
  assert.ok(problems.some((p) => p.includes('slots.featured')));
  assert.ok(problems.some((p) => p.includes('rules.dont')));
});

test('loadKit fails clearly when brand.yaml is missing', async () => {
  await assert.rejects(loadKit('/nonexistent-kit'), KitError);
});

test('a good plan validates and lists featured first', async () => {
  const kit = await loadKit(KIT_DIR);
  const plan = samplePlan();
  assert.deepEqual(validatePlan(plan, kit), []);
  assert.deepEqual(slotList(plan).map((s) => s.id), ['featured', 'step-one']);
  assert.equal(outputName(plan, 'og'), 'test-article-og.webp');
});

test('plan validation catches bad slug, highlight, alt, unknown character and count', async () => {
  const kit = await loadKit(KIT_DIR);
  const plan = samplePlan({
    article: { slug: 'Bad Slug', title: 'x' },
    featured: { headline: 'Hello', highlight: 'Bye', scene: 's', alt: 'a'.repeat(130) },
    inline: [
      { id: 'a', after_heading: 'h', purpose: 'p', scene: 's', characters: ['ghost'], alt: 'x' },
      { id: 'a', after_heading: 'h', purpose: 'p', scene: 's', alt: 'x' },
      { id: 'c', after_heading: 'h', purpose: 'p', scene: 's', alt: 'x' },
    ],
  });
  const problems = validatePlan(plan, kit).join('\n');
  for (const needle of ['article.slug', 'highlight', 'max 125', '"ghost"', 'is repeated', 'needs 1–2']) {
    assert.ok(problems.includes(needle), `expected a problem mentioning ${needle}:\n${problems}`);
  }
});

test('prompts use the slot style, characters and references, and never ask for text', async () => {
  const kit = await loadKit(KIT_DIR);
  const [featured, inline] = slotList(samplePlan()).map((slot) => buildPrompt(kit, slot));
  assert.equal(featured.style, 'flat');
  assert.deepEqual(featured.size, [1024, 1024]);
  assert.match(featured.prompt, /^Flat vector illustration of an open book\. Isolated on plain cream\./);
  assert.equal(inline.style, 'render');
  assert.match(inline.prompt, /\[Hero: a green test character\]/);
  assert.ok(inline.refs[0].endsWith('assets/hero.png'));
  assert.match(inline.negative, /text/);
  assert.match(promptsMarkdown(samplePlan(), [featured, inline]), /raw\/step-one-v1\.png/);
});

test('featured HTML escapes text and colours the highlight', async () => {
  const kit = await loadKit(KIT_DIR);
  const featured = { headline: 'Tips <b>&</b> Quran', highlight: 'Quran', pills: ['A&B'] };
  const html = buildFeaturedHtml(kit, featured, { art: 'data:,', brandFont: 'data:,' }, { width: 1280, height: 640 });
  assert.ok(html.includes('Tips &lt;b&gt;&amp;&lt;/b&gt; <span class="hl">Quran</span>'));
  assert.ok(html.includes('A&amp;B'));
  assert.equal(escapeHtml(`"'`), '&quot;&#39;');
});

test('qa checks flag size, weight, palette, knockout and overflow', () => {
  const size = qa.checkOutput({ file: 'f', bytes: 200 * 1024, maxKb: 150, width: 100, height: 50, expected: [1280, 640] });
  assert.deepEqual(size.map((i) => i.code), ['WRONG_SIZE', 'TOO_HEAVY']);
  const palette = qa.checkPalette({ slot: 's', report: { onPaletteShare: 0.2, topOffPalette: [] }, minShare: 0.5 });
  assert.equal(palette[0].code, 'OFF_PALETTE');
  assert.equal(qa.checkKnockout({ slot: 's', removedShare: 0.99 })[0].code, 'ART_VANISHED');
  assert.equal(qa.checkKnockout({ slot: 's', removedShare: 0.05 })[0].code, 'BACKGROUND_NOT_PLAIN');
  assert.deepEqual(qa.checkKnockout({ slot: 's', removedShare: 0.5 }), []);
  assert.equal(qa.checkFit({ fit: { overflow: true, headlineLines: 4, headlinePx: 44 } })[0].level, 'error');
  const summary = qa.summarise([...size, ...palette]);
  assert.equal(summary.passed, false);
  assert.equal(summary.errors, 1);
});

test('featured layout scales by the tighter side so OG (1.9:1) is not cropped', async () => {
  const kit = await loadKit(KIT_DIR);
  const assets = { art: 'data:,', brandFont: 'data:,' };
  const og = buildFeaturedHtml(kit, { headline: 'x' }, assets, { width: 1200, height: 630 });
  assert.match(og, /--u:0\.9375;/);
  const thumb = buildFeaturedHtml(kit, { headline: 'x' }, assets, { width: 1280, height: 640 });
  assert.match(thumb, /--u:1;/);
});
