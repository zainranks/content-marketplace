// Loads and validates an article's image plan (job/plan.json) against the
// client's brand kit, and lists the image slots it defines.

import { readFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';

const SLUG_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const ALT_MAX_CHARS = 125;
const MAX_PILLS = 3;

export class PlanError extends Error {}

export async function loadPlan(file, kit) {
  if (!existsSync(file)) throw new PlanError(`No plan file at ${file}`);
  let plan;
  try {
    plan = JSON.parse(await readFile(file, 'utf8'));
  } catch (err) {
    throw new PlanError(`plan.json is not valid JSON: ${err.message}`);
  }
  const problems = validatePlan(plan, kit);
  if (problems.length) {
    throw new PlanError(`plan.json has ${problems.length} problem(s):\n- ${problems.join('\n- ')}`);
  }
  return plan;
}

export function validatePlan(plan, kit) {
  if (!plan || typeof plan !== 'object') return ['plan is empty'];
  const problems = [];
  if (!SLUG_PATTERN.test(plan.article?.slug ?? '')) problems.push('article.slug must be a lowercase-hyphen slug');
  if (!plan.article?.title) problems.push('article.title is required');
  problems.push(...checkFeatured(plan.featured));
  problems.push(...checkInline(plan.inline, kit));
  return problems;
}

function checkAlt(alt, where) {
  if (!alt) return [`${where}.alt is required`];
  return alt.length > ALT_MAX_CHARS ? [`${where}.alt is ${alt.length} chars (max ${ALT_MAX_CHARS})`] : [];
}

function checkFeatured(f) {
  if (!f) return ['featured is required'];
  const problems = [];
  for (const field of ['headline', 'scene']) {
    if (!f[field]) problems.push(`featured.${field} is required`);
  }
  if (f.highlight && !(f.headline ?? '').includes(f.highlight)) {
    problems.push(`featured.highlight "${f.highlight}" does not appear in the headline`);
  }
  if ((f.pills ?? []).length > MAX_PILLS) problems.push(`featured.pills allows at most ${MAX_PILLS}`);
  if (f.characters?.length) problems.push('featured uses the flat style; characters belong in inline images');
  problems.push(...checkAlt(f.alt, 'featured'));
  return problems;
}

function checkInline(list, kit) {
  const [min, max] = kit.slots.inline.count;
  if (!Array.isArray(list)) return ['inline must be an array'];
  const problems = [];
  if (list.length < min || list.length > max) problems.push(`inline needs ${min}–${max} images, got ${list.length}`);
  const ids = new Set();
  list.forEach((img, i) => {
    const where = `inline[${i}]`;
    if (!SLUG_PATTERN.test(img.id ?? '') || img.id === 'featured') problems.push(`${where}.id must be a slug other than "featured"`);
    if (ids.has(img.id)) problems.push(`${where}.id "${img.id}" is repeated`);
    ids.add(img.id);
    for (const field of ['after_heading', 'purpose', 'scene']) {
      if (!img[field]) problems.push(`${where}.${field} is required`);
    }
    if (img.style && !kit.styles?.[img.style]) problems.push(`${where}.style "${img.style}" is not in the kit's styles`);
    (img.characters ?? []).forEach((key) => {
      if (!kit.characters?.[key]) problems.push(`${where}.characters: "${key}" is not in the brand kit`);
    });
    problems.push(...checkAlt(img.alt, where));
  });
  return problems;
}

/** Every slot of the plan, featured first, with its kind. */
export function slotList(plan) {
  return [
    { ...plan.featured, id: 'featured', kind: 'featured' },
    ...plan.inline.map((img) => ({ ...img, kind: 'inline' })),
  ];
}

/** Final SEO file name (without folder) for a slot. */
export function outputName(plan, slotId) {
  return `${plan.article.slug}-${slotId}.webp`;
}
