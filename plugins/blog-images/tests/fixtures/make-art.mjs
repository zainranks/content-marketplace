// Draws stand-in "AI" images for tests and smoke runs, so the pipeline can be
// exercised without an image-model API: a flat open book on cream (featured
// art) and a simple landscape scene (inline).

import { launchBrowser } from '../../scripts/lib/browser.mjs';

const BOOK_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
<rect width="1024" height="1024" fill="#FFFDF9"/>
<path d="M150 330 Q512 290 512 360 Q512 290 874 330 L874 720 Q512 680 512 750 Q512 680 150 720Z" fill="#EA580C"/>
<path d="M180 310 Q480 280 500 340 L500 700 Q480 650 180 690Z" fill="#FFF7ED"/>
<path d="M524 340 Q544 280 844 310 L844 690 Q544 650 524 700Z" fill="#FFF7ED"/>
${[400, 450, 500, 550, 600].map((y) => `<rect x="230" y="${y}" width="220" height="10" rx="5" fill="#FED7AA"/>
<rect x="574" y="${y}" width="220" height="10" rx="5" fill="#FED7AA"/>`).join('')}
</svg>`;

const SCENE_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="1536" height="1024" viewBox="0 0 1536 1024">
<rect width="1536" height="1024" fill="#FFEDD5"/>
<rect y="760" width="1536" height="264" fill="#FED7AA"/>
<rect x="560" y="420" width="420" height="270" rx="24" fill="#0F172A"/>
<rect x="590" y="450" width="360" height="210" rx="12" fill="#FFF7ED"/>
<circle cx="770" cy="540" r="50" fill="#EA580C"/>
<rect x="500" y="690" width="540" height="28" rx="14" fill="#1E293B"/>
<circle cx="1200" cy="260" r="90" fill="#F59E0B"/>
</svg>`;

async function svgToPng(page, svg, width, height) {
  await page.setViewportSize({ width, height });
  await page.setContent(`<body style="margin:0">${svg}</body>`);
  return page.screenshot({ type: 'png' });
}

export async function makeArt() {
  const browser = await launchBrowser();
  try {
    const page = await browser.newPage();
    return {
      book: await svgToPng(page, BOOK_SVG, 1024, 1024),
      scene: await svgToPng(page, SCENE_SVG, 1536, 1024),
    };
  } finally {
    await browser.close();
  }
}
