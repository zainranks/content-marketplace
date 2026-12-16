// Hardening: paths stay inside their folders, plan values that reach HTML/CSS
// are validated, and SVG scripts never run while drawing.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { mkdtemp, mkdir, writeFile, symlink, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { loadKit, kitPath, resolveInside, validateKit, KitError } from '../scripts/lib/kit.mjs';
import { validatePlan } from '../scripts/lib/plan.mjs';
import { drawSources } from '../scripts/lib/draw-lib.mjs';
import { launchBrowser, newSafePage, samplePixels } from '../scripts/lib/browser.mjs';
import { samplePlan } from './fixtures/sample-plan.mjs';

const KIT_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures', 'kit');
const TIMEOUT_MS = 120000;
const RED_MIN = 200;
const OTHER_MAX = 60;

test('kit paths cannot leave the kit folder, also through a symlink', async () => {
  const kit = await loadKit(KIT_DIR);
  assert.throws(() => kitPath(kit, '../../secret.txt'), KitError);
  assert.throws(() => kitPath(kit, '/etc/hosts'), KitError);
  assert.ok(kitPath(kit, 'assets/hero.png').endsWith(path.join('assets', 'hero.png')));

  const outside = await mkdtemp(path.join(tmpdir(), 'blog-images-outside-'));
  const kitDir = await mkdtemp(path.join(tmpdir(), 'blog-images-kit-'));
  try {
    await writeFile(path.join(outside, 'secret.txt'), 'x');
    await symlink(path.join(outside, 'secret.txt'), path.join(kitDir, 'link.txt'));
    assert.equal(resolveInside(kitDir, 'link.txt'), null);
  } finally {
    await rm(outside, { recursive: true, force: true });
    await rm(kitDir, { recursive: true, force: true });
  }
});

test('validateKit rejects outside paths and values that would reach CSS or HTML', async () => {
  const kit = await loadKit(KIT_DIR);
  const bad = {
    ...kit,
    client: { ...kit.client, language: 'en"><script>' },
    typography: { ...kit.typography, font_file: '../../../../etc/hosts', arabic_family: 'x";}body{' },
  };
  const problems = validateKit(bad, KIT_DIR).join('\n');
  assert.match(problems, /font_file .*outside the kit folder/);
  assert.match(problems, /client\.language/);
  assert.match(problems, /arabic_family/);
});

test('plan pick must be a variant of its own slot, with no path', async () => {
  const kit = await loadKit(KIT_DIR);
  const withPick = (featuredPick, inlinePick) => {
    const plan = samplePlan();
    return { ...plan, featured: { ...plan.featured, pick: featuredPick },
      inline: [{ ...plan.inline[0], pick: inlinePick }] };
  };
  assert.deepEqual(validatePlan(withPick('featured-v2.png', 'step-one-v3.webp'), kit), []);
  const problems = validatePlan(withPick('../../../etc/passwd', 'featured-v1.png'), kit).join('\n');
  assert.match(problems, /featured\.pick must be a raw file name/);
  assert.match(problems, /inline\[0\]\.pick must be a raw file name like step-one-v2\.png/);
});

test('plan badges are checked like the kit badges', async () => {
  const kit = await loadKit(KIT_DIR);
  const plan = samplePlan();
  const withBadges = (badges) => ({ ...plan, featured: { ...plan.featured, badges } });
  assert.deepEqual(validatePlan(withBadges([{ text: 'A', bg: '#EA580C', color: '#FFFFFF' }]), kit), []);
  const injected = validatePlan(withBadges([{ text: 'A', bg: 'red;background:url(x)', color: '#FFF' }]), kit);
  assert.ok(injected.some((p) => p.includes('featured.badges[0]')));
  const tooMany = Array.from({ length: 5 }, () => ({ text: 'A', bg: '#000000', color: '#FFFFFF' }));
  assert.ok(validatePlan(withBadges(tooMany), kit).some((p) => p.includes('at most 4')));
});

test('scripts inside a drawn SVG never run', { timeout: TIMEOUT_MS }, async () => {
  const job = await mkdtemp(path.join(tmpdir(), 'blog-images-svg-'));
  try {
    await mkdir(path.join(job, 'source'));
    await writeFile(path.join(job, 'plan.json'), JSON.stringify(samplePlan()));
    await writeFile(path.join(job, 'source', 'featured.svg'),
      `<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024">
       <rect width="1024" height="1024" fill="#FFFDF9"/>
       <script>document.querySelector('rect').setAttribute('fill', '#FF0000')</script></svg>`);
    await drawSources({ kitDir: KIT_DIR, jobDir: job, only: ['featured'] });
    const browser = await launchBrowser();
    try {
      const pixels = await samplePixels(await newSafePage(browser), await readFile(path.join(job, 'raw', 'featured-v1.png')));
      const red = pixels.filter(([r, g, b]) => r > RED_MIN && g < OTHER_MAX && b < OTHER_MAX);
      assert.equal(red.length, 0, 'the SVG script ran and painted the rect red');
    } finally {
      await browser.close();
    }
  } finally {
    await rm(job, { recursive: true, force: true });
  }
});
