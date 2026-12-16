#!/usr/bin/env node
// Usage: node draw.mjs --kit <brand-kit dir> --job <article job dir> [--only featured,<id>…]
// Renders job/source/<slot>.svg → job/raw/<slot>-vN.png (next free version).
import { parseArgs } from 'node:util';
import { drawSources } from './lib/draw-lib.mjs';

const { values } = parseArgs({ options: { kit: { type: 'string' }, job: { type: 'string' }, only: { type: 'string' } } });
if (!values.kit || !values.job) {
  console.error('Usage: node draw.mjs --kit <brand-kit dir> --job <article job dir> [--only featured,<id>…]');
  process.exit(2);
}
try {
  const only = values.only?.split(',').map((s) => s.trim()).filter(Boolean);
  const written = await drawSources({ kitDir: values.kit, jobDir: values.job, only });
  written.forEach((w) => console.log(`${w.slot} → ${w.file}`));
} catch (err) {
  console.error(err.message);
  process.exit(1);
}
