// Draw route (SVG → raw PNG with the brand font) and per-slot style override.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { mkdtemp, mkdir, writeFile, readdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { drawSources, DrawError } from '../scripts/lib/draw-lib.mjs';
import { compose } from '../scripts/lib/compose-lib.mjs';
import { loadKit } from '../scripts/lib/kit.mjs';
import { validatePlan, slotList } from '../scripts/lib/plan.mjs';
import { buildPrompt } from '../scripts/lib/prompts.mjs';
import { samplePlan } from './fixtures/sample-plan.mjs';

const KIT_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures', 'kit');
const TIMEOUT_MS = 120000;

const svg = (w, h, fill) => `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">
<rect width="${w}" height="${h}" fill="#FFFDF9"/><rect x="${w / 4}" y="${h / 4}" width="${w / 2}" height="${h / 2}" fill="${fill}"/>
<text x="40" y="80" font-family="Brand" font-weight="800" font-size="48" fill="#0F172A">Label</text></svg>`;

async function jobWithSources() {
  const job = await mkdtemp(path.join(tmpdir(), 'blog-images-draw-'));
  await mkdir(path.join(job, 'source'));
  const plan = samplePlan();
  plan.inline[0] = { ...plan.inline[0], style: 'flat', characters: [] };
  await writeFile(path.join(job, 'plan.json'), JSON.stringify(plan));
  await writeFile(path.join(job, 'source', 'featured.svg'), svg(1024, 1024, '#EA580C'));
  await writeFile(path.join(job, 'source', 'step-one.svg'), svg(1200, 800, '#F59E0B'));
  return job;
}

test('a slot can override its style, and unknown styles are rejected', async () => {
  const kit = await loadKit(KIT_DIR);
  const plan = samplePlan();
  plan.inline[0] = { ...plan.inline[0], style: 'flat', characters: [] };
  assert.deepEqual(validatePlan(plan, kit), []);
  assert.equal(buildPrompt(kit, slotList(plan)[1]).style, 'flat');
  plan.inline[0].style = 'nope';
  assert.ok(validatePlan(plan, kit).some((p) => p.includes('style "nope"')));
});

test('draw renders sources at slot size with next free versions, then compose passes', { timeout: TIMEOUT_MS }, async () => {
  const job = await jobWithSources();
  try {
    const first = await drawSources({ kitDir: KIT_DIR, jobDir: job });
    assert.deepEqual(first.map((w) => w.file), ['raw/featured-v1.png', 'raw/step-one-v1.png']);
    const again = await drawSources({ kitDir: KIT_DIR, jobDir: job, only: ['step-one'] });
    assert.deepEqual(again.map((w) => w.file), ['raw/step-one-v2.png']);
    assert.deepEqual((await readdir(path.join(job, 'raw'))).sort(),
      ['featured-v1.png', 'step-one-v1.png', 'step-one-v2.png']);
    const plan = samplePlan();
    plan.inline[0] = { ...plan.inline[0], style: 'flat', characters: [], pick: 'step-one-v2.png' };
    await writeFile(path.join(job, 'plan.json'), JSON.stringify(plan));
    const { report, manifest } = await compose({ kitDir: KIT_DIR, jobDir: job });
    assert.equal(report.passed, true, JSON.stringify(report.issues));
    assert.equal(manifest.images.find((i) => i.role === 'inline').width, 1200);
  } finally {
    await rm(job, { recursive: true, force: true });
  }
});

test('draw fails clearly when there is nothing to draw', { timeout: TIMEOUT_MS }, async () => {
  const job = await mkdtemp(path.join(tmpdir(), 'blog-images-draw-'));
  try {
    await writeFile(path.join(job, 'plan.json'), JSON.stringify(samplePlan()));
    await assert.rejects(drawSources({ kitDir: KIT_DIR, jobDir: job }), DrawError);
  } finally {
    await rm(job, { recursive: true, force: true });
  }
});
