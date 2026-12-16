// End-to-end: fixture kit + plan + stand-in art → final WebPs, manifest, QA, review sheet.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { mkdtemp, mkdir, writeFile, readFile, readdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { compose, ComposeError } from '../scripts/lib/compose-lib.mjs';
import { makeArt } from './fixtures/make-art.mjs';
import { samplePlan } from './fixtures/sample-plan.mjs';

const KIT_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures', 'kit');
const TIMEOUT_MS = 120000;

async function newJob(plan) {
  const job = await mkdtemp(path.join(tmpdir(), 'blog-images-'));
  await mkdir(path.join(job, 'raw'));
  await writeFile(path.join(job, 'plan.json'), JSON.stringify(plan));
  return job;
}

test('compose writes branded WebPs, manifest, qa and review sheet', { timeout: TIMEOUT_MS }, async () => {
  const art = await makeArt();
  const job = await newJob(samplePlan());
  try {
    await writeFile(path.join(job, 'raw', 'featured-v1.png'), art.book);
    await writeFile(path.join(job, 'raw', 'step-one-v1.png'), art.scene);
    const { manifest, report } = await compose({ kitDir: KIT_DIR, jobDir: job });

    assert.equal(report.passed, true, JSON.stringify(report.issues));
    assert.deepEqual((await readdir(path.join(job, 'final'))).sort(), [
      'test-article-featured.webp', 'test-article-og.webp', 'test-article-step-one.webp',
    ]);
    const bySize = Object.fromEntries(manifest.images.map((i) => [i.role, [i.width, i.height]]));
    assert.deepEqual(bySize, { featured: [1280, 640], og: [1200, 630], inline: [1200, 800] });
    assert.deepEqual(manifest.images.find((i) => i.role === 'inline').placement, { after_heading: 'Step one' });
    assert.ok(manifest.images.every((i) => i.kb <= 150));
    const qaFile = JSON.parse(await readFile(path.join(job, 'qa.json'), 'utf8'));
    assert.equal(qaFile.passed, true);
    assert.ok((await readFile(path.join(job, 'review.png'))).length > 0);
  } finally {
    await rm(job, { recursive: true, force: true });
  }
});

test('compose stops with a clear message when raw images are missing or ambiguous', { timeout: TIMEOUT_MS }, async () => {
  const art = await makeArt();
  const job = await newJob(samplePlan());
  try {
    await writeFile(path.join(job, 'raw', 'step-one-v1.png'), art.scene);
    await writeFile(path.join(job, 'raw', 'step-one-v2.png'), art.scene);
    await assert.rejects(compose({ kitDir: KIT_DIR, jobDir: job }), (err) => {
      assert.ok(err instanceof ComposeError);
      assert.match(err.message, /featured: no raw image/);
      assert.match(err.message, /step-one: 2 variants .* set "pick"/);
      return true;
    });
  } finally {
    await rm(job, { recursive: true, force: true });
  }
});

test('a headline too long for the template is a blocking error', { timeout: TIMEOUT_MS }, async () => {
  const art = await makeArt();
  const long = 'An Extremely Long Headline That Keeps Going Far Beyond What Any Thumbnail Could Ever Hold In Three Lines';
  const plan = samplePlan();
  const job = await newJob({ ...plan, featured: { ...plan.featured, headline: long, highlight: undefined } });
  try {
    await writeFile(path.join(job, 'raw', 'featured-v1.png'), art.book);
    await writeFile(path.join(job, 'raw', 'step-one-v1.png'), art.scene);
    const { report } = await compose({ kitDir: KIT_DIR, jobDir: job });
    assert.equal(report.passed, false);
    assert.ok(report.issues.some((i) => i.code === 'TEXT_OVERFLOW'));
  } finally {
    await rm(job, { recursive: true, force: true });
  }
});

test('--only composes just the named slots and rejects unknown ids', { timeout: TIMEOUT_MS }, async () => {
  const art = await makeArt();
  const job = await newJob(samplePlan());
  try {
    await writeFile(path.join(job, 'raw', 'featured-v1.png'), art.book);
    const { manifest } = await compose({ kitDir: KIT_DIR, jobDir: job, only: ['featured'] });
    assert.deepEqual(manifest.images.map((i) => i.role), ['featured', 'og']);
    await assert.rejects(compose({ kitDir: KIT_DIR, jobDir: job, only: ['nope'] }), /Unknown slot\(s\): nope/);
  } finally {
    await rm(job, { recursive: true, force: true });
  }
});
