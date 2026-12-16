// Headless Chrome helpers: launching, WebP encoding and pixel sampling all
// run on a <canvas> so the skill needs no native image library.

import { chromium } from 'playwright-core';

const WEBP_START_QUALITY = 0.92;
const WEBP_MIN_QUALITY = 0.5;
const WEBP_QUALITY_STEP = 0.07;
const SAMPLE_SIDE_PX = 96;

export async function launchBrowser() {
  try {
    return await chromium.launch({ channel: 'chrome', headless: true });
  } catch (chromeErr) {
    try {
      return await chromium.launch({ headless: true });
    } catch {
      throw new Error(`Cannot start a browser (Chrome: ${chromeErr.message.split('\n')[0]}). `
        + 'Install Google Chrome or run `npx playwright-core install chromium` in scripts/.');
    }
  }
}

/**
 * A page for rendering content we did not write ourselves (plans, kits, SVG
 * drawn from an article): the page's own scripts are off and every network
 * request is refused, so only inline data: content renders. Our evaluate()
 * calls still run, because Playwright injects them outside the page.
 */
export async function newSafePage(browser) {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.route('**/*', (route) => route.abort());
  return page;
}

function mimeOf(buffer) {
  if (buffer[0] === 0x89 && buffer[1] === 0x50) return 'image/png';
  if (buffer[0] === 0xff && buffer[1] === 0xd8) return 'image/jpeg';
  if (buffer.subarray(8, 12).toString() === 'WEBP') return 'image/webp';
  throw new Error('Unsupported image format (expected PNG, JPEG or WebP)');
}

export function toDataUrl(buffer) {
  return `data:${mimeOf(buffer)};base64,${buffer.toString('base64')}`;
}

/** Natural size of an image. */
export async function imageSize(page, buffer) {
  return page.evaluate(async (src) => {
    const img = new Image();
    img.src = src;
    await img.decode();
    return { width: img.naturalWidth, height: img.naturalHeight };
  }, toDataUrl(buffer));
}

/**
 * Cover-fit the image into width×height and encode as WebP, lowering the
 * quality until it fits maxBytes (or the floor is reached).
 */
export async function encodeWebp(page, buffer, { width, height, maxBytes }) {
  const result = await page.evaluate(async ({ src, width, height, maxBytes, start, floor, step }) => {
    const img = new Image();
    img.src = src;
    await img.decode();
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    const scale = Math.max(width / img.naturalWidth, height / img.naturalHeight);
    const w = img.naturalWidth * scale;
    const h = img.naturalHeight * scale;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(img, (width - w) / 2, (height - h) / 2, w, h);
    let quality = start;
    let dataUrl = canvas.toDataURL('image/webp', quality);
    const bytesOf = (url) => Math.floor((url.length - url.indexOf(',') - 1) * 3 / 4);
    while (bytesOf(dataUrl) > maxBytes && quality - step >= floor) {
      quality -= step;
      dataUrl = canvas.toDataURL('image/webp', quality);
    }
    return { base64: dataUrl.slice(dataUrl.indexOf(',') + 1), quality };
  }, { src: toDataUrl(buffer), width, height, maxBytes,
    start: WEBP_START_QUALITY, floor: WEBP_MIN_QUALITY, step: WEBP_QUALITY_STEP });
  const out = Buffer.from(result.base64, 'base64');
  return { buffer: out, bytes: out.length, quality: Math.round(result.quality * 100) / 100 };
}

/** Downsampled opaque pixels as [r,g,b] triples, for the palette check. */
export async function samplePixels(page, buffer) {
  return page.evaluate(async ({ src, side }) => {
    const img = new Image();
    img.src = src;
    await img.decode();
    const canvas = document.createElement('canvas');
    canvas.width = side;
    canvas.height = side;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(img, 0, 0, side, side);
    const data = ctx.getImageData(0, 0, side, side).data;
    const pixels = [];
    for (let i = 0; i < data.length; i += 4) {
      if (data[i + 3] > 200) pixels.push([data[i], data[i + 1], data[i + 2]]);
    }
    return pixels;
  }, { src: toDataUrl(buffer), side: SAMPLE_SIDE_PX });
}

const KNOCKOUT_TOLERANCE = 28; // max RGB distance from the background colour
const KNOCKOUT_FEATHER = 14;   // soft edge band beyond the tolerance

/**
 * Makes the background of an illustration transparent by flood-filling from
 * the image border: only pixels connected to the edge and close to the edge
 * colour are removed, so light areas inside the subject survive.
 * Returns { buffer (PNG), removedShare }.
 */
export async function knockOutBackground(page, buffer) {
  const result = await page.evaluate(async ({ src, tol, feather }) => {
    const img = new Image();
    img.src = src;
    await img.decode();
    const w = img.naturalWidth;
    const h = img.naturalHeight;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(img, 0, 0);
    const image = ctx.getImageData(0, 0, w, h);
    const d = image.data;
    const corners = [0, w - 1, (h - 1) * w, h * w - 1];
    const bg = [0, 1, 2].map((c) => corners.reduce((s, p) => s + d[p * 4 + c], 0) / corners.length);
    const dist = (p) => Math.hypot(d[p * 4] - bg[0], d[p * 4 + 1] - bg[1], d[p * 4 + 2] - bg[2]);
    const seen = new Uint8Array(w * h);
    const stack = [];
    for (let x = 0; x < w; x++) stack.push(x, (h - 1) * w + x);
    for (let y = 0; y < h; y++) stack.push(y * w, y * w + w - 1);
    let removed = 0;
    while (stack.length) {
      const p = stack.pop();
      if (seen[p]) continue;
      seen[p] = 1;
      const delta = dist(p);
      if (delta > tol + feather) continue;
      d[p * 4 + 3] = delta <= tol ? 0 : Math.round(255 * (delta - tol) / feather);
      removed += 1;
      if (delta > tol) continue; // feather pixels are an edge: don't spread past them
      const x = p % w;
      if (x > 0) stack.push(p - 1);
      if (x < w - 1) stack.push(p + 1);
      if (p >= w) stack.push(p - w);
      if (p < (h - 1) * w) stack.push(p + w);
    }
    ctx.putImageData(image, 0, 0);
    const url = canvas.toDataURL('image/png');
    return { base64: url.slice(url.indexOf(',') + 1), removedShare: removed / (w * h) };
  }, { src: toDataUrl(buffer), tol: KNOCKOUT_TOLERANCE, feather: KNOCKOUT_FEATHER });
  return { buffer: Buffer.from(result.base64, 'base64'), removedShare: result.removedShare };
}
