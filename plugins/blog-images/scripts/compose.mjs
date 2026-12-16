#!/usr/bin/env node
// Usage: node compose.mjs --kit <brand-kit dir> --job <article job dir> [--only featured,<id>…]
import { parseArgs } from 'node:util';
import { compose } from './lib/compose-lib.mjs';

const { values } = parseArgs({ options: { kit: { type: 'string' }, job: { type: 'string' }, only: { type: 'string' } } });
if (!values.kit || !values.job) {
  console.error('Usage: node compose.mjs --kit <brand-kit dir> --job <article job dir> [--only featured,<id>…]');
  process.exit(2);
}
try {
  const { manifest, report } = await compose({
    kitDir: values.kit, jobDir: values.job, only: values.only?.split(',').map((s) => s.trim()).filter(Boolean),
  });
  console.log(`${manifest.images.length} image(s) written · ${report.errors} error(s) · ${report.warnings} warning(s)`);
  report.issues.forEach((i) => console.log(`[${i.level}] ${i.file} ${i.code}: ${i.message}`));
  process.exit(report.passed ? 0 : 1);
} catch (err) {
  console.error(err.message);
  process.exit(1);
}
