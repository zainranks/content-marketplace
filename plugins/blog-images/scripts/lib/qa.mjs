// Automated checks on the composed images. Errors block delivery; warnings
// go to the human/vision review. The vision review itself (does the picture
// break a brand rule?) is done by Claude looking at the files, per SKILL.md.

export const LEVEL = Object.freeze({ ERROR: 'error', WARN: 'warn' });

const KB = 1024;
const MIN_RAW_SHORT_SIDE_PX = 768;
const KNOCKOUT_MIN_SHARE = 0.15; // less removed → background was not plain
const KNOCKOUT_MAX_SHARE = 0.95; // more removed → the subject itself vanished

export function checkOutput({ file, bytes, maxKb, width, height, expected }) {
  const issues = [];
  if (width !== expected[0] || height !== expected[1]) {
    issues.push({ level: LEVEL.ERROR, file, code: 'WRONG_SIZE',
      message: `${width}×${height}, expected ${expected[0]}×${expected[1]}` });
  }
  if (bytes > maxKb * KB) {
    issues.push({ level: LEVEL.WARN, file, code: 'TOO_HEAVY',
      message: `${Math.round(bytes / KB)} KB, budget ${maxKb} KB even at the lowest quality` });
  }
  return issues;
}

export function checkRawResolution({ slot, width, height, target }) {
  const shortSide = Math.min(width, height);
  const needed = Math.min(MIN_RAW_SHORT_SIDE_PX, Math.min(...target));
  if (shortSide >= needed) return [];
  return [{ level: LEVEL.WARN, file: slot, code: 'RAW_LOWRES',
    message: `raw image is ${width}×${height}; it will be upscaled and look soft` }];
}

export function checkPalette({ slot, report, minShare }) {
  if (report.onPaletteShare >= minShare) return [];
  const off = report.topOffPalette.map((c) => `${c.hex} ${Math.round(c.share * 100)}%`).join(', ');
  return [{ level: LEVEL.WARN, file: slot, code: 'OFF_PALETTE',
    message: `only ${Math.round(report.onPaletteShare * 100)}% of pixels are brand colours `
      + `(min ${Math.round(minShare * 100)}%); main off-palette colours: ${off}` }];
}

export function checkKnockout({ slot, removedShare }) {
  if (removedShare > KNOCKOUT_MAX_SHARE) {
    return [{ level: LEVEL.ERROR, file: slot, code: 'ART_VANISHED',
      message: `background removal took ${Math.round(removedShare * 100)}% of the image; the subject is too close to the background colour` }];
  }
  if (removedShare < KNOCKOUT_MIN_SHARE) {
    return [{ level: LEVEL.WARN, file: slot, code: 'BACKGROUND_NOT_PLAIN',
      message: `only ${Math.round(removedShare * 100)}% of the art was background; it is probably not isolated on a plain colour and will show as a box` }];
  }
  return [];
}

export function checkFit({ fit }) {
  if (!fit.overflow) return [];
  return [{ level: LEVEL.ERROR, file: 'featured', code: 'TEXT_OVERFLOW',
    message: `headline/subline do not fit (headline ${fit.headlineLines} lines at ${fit.headlinePx}px); shorten the text in plan.json` }];
}

export function summarise(issues) {
  const errors = issues.filter((i) => i.level === LEVEL.ERROR).length;
  return { passed: errors === 0, errors, warnings: issues.length - errors, issues };
}
