#!/usr/bin/env node
// Usage: node prompts.mjs --kit <brand-kit dir> --job <article job dir>
// Writes job/prompts.json and job/prompts.md and creates job/raw/.
import { parseArgs } from 'node:util';
import { writeFile, mkdir } from 'node:fs/promises';
import path from 'node:path';
import { loadKit } from './lib/kit.mjs';
import { loadPlan, slotList } from './lib/plan.mjs';
import { buildAllPrompts, promptsMarkdown } from './lib/prompts.mjs';

const { values } = parseArgs({ options: { kit: { type: 'string' }, job: { type: 'string' } } });
if (!values.kit || !values.job) {
  console.error('Usage: node prompts.mjs --kit <brand-kit dir> --job <article job dir>');
  process.exit(2);
}
try {
  const kit = await loadKit(values.kit);
  const plan = await loadPlan(path.join(values.job, 'plan.json'), kit);
  const prompts = buildAllPrompts(kit, slotList(plan));
  await mkdir(path.join(values.job, 'raw'), { recursive: true });
  await writeFile(path.join(values.job, 'prompts.json'), JSON.stringify(prompts, null, 2));
  await writeFile(path.join(values.job, 'prompts.md'), promptsMarkdown(plan, prompts));
  console.log(`${prompts.length} prompt(s) written to ${values.job}`);
} catch (err) {
  console.error(err.message);
  process.exit(1);
}
