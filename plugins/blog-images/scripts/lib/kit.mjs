// Loads and validates a client's brand kit (brand.yaml + the asset files it
// points to). Every path in brand.yaml is relative to the kit folder.

import { readFile } from 'node:fs/promises';
import { existsSync, realpathSync } from 'node:fs';
import path from 'node:path';
import YAML from 'yaml';
import { isHex } from './color.mjs';

export const MAX_BADGES = 4;
const LANGUAGE_PATTERN = /^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$/;
const FONT_FAMILY_PATTERN = /^[\p{L}\p{N} _-]+$/u; // goes into CSS, so no quotes or punctuation
const SLOT_KINDS = ['featured', 'inline'];
const TEMPLATE_COLORS = [
  'background', 'headline', 'highlight', 'subline', 'backdrop', 'backdrop_edge',
  'eyebrow_bg', 'eyebrow_text', 'pill_text', 'pill_border',
];

export class KitError extends Error {}

export async function loadKit(kitDir) {
  const dir = path.resolve(kitDir);
  const file = path.join(dir, 'brand.yaml');
  if (!existsSync(file)) throw new KitError(`No brand.yaml in ${dir}`);
  let kit;
  try {
    kit = YAML.parse(await readFile(file, 'utf8'));
  } catch (err) {
    throw new KitError(`brand.yaml is not valid YAML: ${err.message}`);
  }
  const problems = validateKit(kit, dir);
  if (problems.length) {
    throw new KitError(`brand.yaml has ${problems.length} problem(s):\n- ${problems.join('\n- ')}`);
  }
  return Object.freeze({ ...kit, dir });
}

function realOrSelf(target) {
  try {
    return realpathSync(target);
  } catch {
    return target; // not there yet: compare the plain path
  }
}

/**
 * Resolves `relative` against `dir` (following symlinks) and returns it only
 * if it stays inside `dir`; null otherwise.
 */
export function resolveInside(dir, relative) {
  if (typeof relative !== 'string' || !relative) return null;
  const base = realOrSelf(path.resolve(dir));
  const resolved = realOrSelf(path.resolve(dir, relative));
  const rel = path.relative(base, resolved);
  return rel && !rel.startsWith('..') && !path.isAbsolute(rel) ? resolved : null;
}

export function kitPath(kit, relative) {
  const resolved = resolveInside(kit.dir, relative);
  if (!resolved) throw new KitError(`brand.yaml path leaves the kit folder: ${relative}`);
  return resolved;
}

export function validateKit(kit, dir) {
  if (!kit || typeof kit !== 'object') return ['brand.yaml is empty'];
  const fileExists = (rel) => {
    const resolved = resolveInside(dir, rel);
    return resolved !== null && existsSync(resolved);
  };
  return [
    ...checkBasics(kit),
    ...checkStyles(kit, fileExists),
    ...checkCharacters(kit, fileExists),
    ...checkSlots(kit),
    ...checkTemplate(kit, fileExists),
    ...(fileExists(kit.typography?.font_file) ? [] : ['typography.font_file is missing, not found or outside the kit folder']),
  ];
}

function checkBasics(kit) {
  const problems = [];
  if (!/^[a-z0-9-]+$/.test(kit.client?.id ?? '')) problems.push('client.id must be a lowercase slug');
  if (kit.client?.language !== undefined && !LANGUAGE_PATTERN.test(kit.client.language)) {
    problems.push('client.language must be a language code such as en or ar');
  }
  if (kit.typography?.arabic_family !== undefined && !FONT_FAMILY_PATTERN.test(kit.typography.arabic_family)) {
    problems.push('typography.arabic_family may hold only letters, digits, spaces, - and _');
  }
  if (!Array.isArray(kit.palette) || !kit.palette.length) problems.push('palette must list at least one colour');
  (kit.palette ?? []).forEach((c, i) => {
    if (!isHex(c?.hex)) problems.push(`palette[${i}].hex is not #RRGGBB`);
  });
  const qa = kit.qa ?? {};
  if (!(qa.max_delta_e > 0)) problems.push('qa.max_delta_e must be a positive number');
  if (!(qa.min_palette_share > 0 && qa.min_palette_share <= 1)) problems.push('qa.min_palette_share must be in (0, 1]');
  if (!Array.isArray(kit.rules?.dont) || !kit.rules.dont.length) problems.push('rules.dont must list the brand\'s forbidden items');
  return problems;
}

function checkStyles(kit, fileExists) {
  const styles = kit.styles ?? {};
  if (!Object.keys(styles).length) return ['styles must define at least one style'];
  const problems = [];
  for (const [key, style] of Object.entries(styles)) {
    for (const field of ['lead', 'prompt', 'negative']) {
      if (!style?.[field]) problems.push(`styles.${key}.${field} is required`);
    }
    (style?.extra_colors ?? []).forEach((hex) => {
      if (!isHex(hex)) problems.push(`styles.${key}.extra_colors has a bad colour: ${hex}`);
    });
    (style?.refs ?? []).forEach((ref) => {
      if (!fileExists(ref)) problems.push(`styles.${key}.refs file not found inside the kit: ${ref}`);
    });
  }
  return problems;
}

function checkCharacters(kit, fileExists) {
  const problems = [];
  for (const [key, ch] of Object.entries(kit.characters ?? {})) {
    if (!ch?.name || !ch?.descriptor) problems.push(`characters.${key} needs name and descriptor`);
    if (!fileExists(ch?.ref)) problems.push(`characters.${key}.ref file not found inside the kit: ${ch?.ref}`);
  }
  return problems;
}

function isSize(value) {
  return Array.isArray(value) && value.length === 2 && value.every((n) => Number.isInteger(n) && n > 0);
}

function checkSlots(kit) {
  const problems = [];
  for (const kind of SLOT_KINDS) {
    const slot = kit.slots?.[kind];
    if (!slot) { problems.push(`slots.${kind} is required`); continue; }
    if (!kit.styles?.[slot.style]) problems.push(`slots.${kind}.style "${slot.style}" is not in styles`);
    if (!isSize(slot.size)) problems.push(`slots.${kind}.size must be [width, height]`);
    if (!(slot.max_kb > 0)) problems.push(`slots.${kind}.max_kb must be a positive number`);
  }
  const f = kit.slots?.featured ?? {};
  if (f.og_size && !isSize(f.og_size)) problems.push('slots.featured.og_size must be [width, height]');
  if (!isSize(f.art_size)) problems.push('slots.featured.art_size must be [width, height]');
  const count = kit.slots?.inline?.count;
  if (!isSize(count) || count[0] > count[1]) problems.push('slots.inline.count must be [min, max]');
  return problems;
}

function checkTemplate(kit, fileExists) {
  const t = kit.template ?? {};
  const problems = TEMPLATE_COLORS
    .filter((key) => !isHex(t.colors?.[key]))
    .map((key) => `template.colors.${key} is missing or not #RRGGBB`);
  const footer = t.footer ?? {};
  if (footer.type === 'logo' && !fileExists(footer.file)) problems.push('template.footer.file not found inside the kit');
  if (footer.type === 'wordmark' && !(footer.parts ?? []).every((p) => p.text && isHex(p.color))) {
    problems.push('template.footer.parts need text and a #RRGGBB color');
  }
  if (!['logo', 'wordmark'].includes(footer.type)) problems.push('template.footer.type must be logo or wordmark');
  if ((t.badges ?? []).length > MAX_BADGES) problems.push(`template.badges allows at most ${MAX_BADGES}`);
  (t.badges ?? []).forEach((b, i) => {
    if (!b.text || !isHex(b.bg) || !isHex(b.color)) problems.push(`template.badges[${i}] needs text, bg and color`);
  });
  return problems;
}

export function allowedColors(kit, styleKey) {
  return [
    ...kit.palette.map((c) => c.hex),
    ...(kit.styles[styleKey]?.extra_colors ?? []),
  ];
}
