// Colour maths for the palette check: hex → RGB → CIE Lab, ΔE76 distance,
// and a report of how much of an image sits on the brand's allowed colours.

const HEX_PATTERN = /^#[0-9a-fA-F]{6}$/;
const BIN_STEP = 32; // quantisation step used to group off-palette pixels
const TOP_OFF_COLORS = 5;

export function isHex(value) {
  return typeof value === 'string' && HEX_PATTERN.test(value);
}

export function hexToRgb(hex) {
  if (!isHex(hex)) throw new Error(`Not a #RRGGBB colour: ${hex}`);
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export function rgbToHex([r, g, b]) {
  return '#' + [r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('').toUpperCase();
}

function linearise(channel) {
  const c = channel / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

function labPivot(t) {
  return t > 216 / 24389 ? Math.cbrt(t) : (24389 / 27 * t + 16) / 116;
}

// sRGB (D65) → CIE Lab
export function rgbToLab([r, g, b]) {
  const [lr, lg, lb] = [r, g, b].map(linearise);
  const x = (lr * 0.4124 + lg * 0.3576 + lb * 0.1805) / 0.95047;
  const y = lr * 0.2126 + lg * 0.7152 + lb * 0.0722;
  const z = (lr * 0.0193 + lg * 0.1192 + lb * 0.9505) / 1.08883;
  const [fx, fy, fz] = [x, y, z].map(labPivot);
  return [116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)];
}

export function deltaE(labA, labB) {
  return Math.hypot(labA[0] - labB[0], labA[1] - labB[1], labA[2] - labB[2]);
}

function binKey([r, g, b]) {
  const q = (v) => Math.min(255, Math.floor(v / BIN_STEP) * BIN_STEP + BIN_STEP / 2);
  return rgbToHex([q(r), q(g), q(b)]);
}

function topEntries(counts, total) {
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, TOP_OFF_COLORS)
    .map(([hex, n]) => ({ hex, share: round(n / total) }));
}

function round(value) {
  return Math.round(value * 1000) / 1000;
}

/**
 * pixels: array of [r,g,b]. allowedHexes: brand colours (+ style extras).
 * Returns the share of pixels within maxDeltaE of an allowed colour and the
 * most common off-palette colour groups.
 */
export function paletteReport(pixels, allowedHexes, maxDeltaE) {
  if (!pixels.length) throw new Error('paletteReport: no pixels to analyse');
  const allowed = allowedHexes.map((h) => rgbToLab(hexToRgb(h)));
  const offCounts = new Map();
  let onPalette = 0;
  for (const px of pixels) {
    const lab = rgbToLab(px);
    const nearest = Math.min(...allowed.map((a) => deltaE(lab, a)));
    if (nearest <= maxDeltaE) {
      onPalette += 1;
    } else {
      const key = binKey(px);
      offCounts.set(key, (offCounts.get(key) ?? 0) + 1);
    }
  }
  return {
    onPaletteShare: round(onPalette / pixels.length),
    topOffPalette: topEntries(offCounts, pixels.length),
  };
}
