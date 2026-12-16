// One-page contact sheet of every final image with its file name, size and
// alt text, rendered to review.png for the vision and human review.

import { escapeHtml } from './featured-html.mjs';

const SHEET_COLUMN_PX = 640;

function card(img) {
  const where = typeof img.placement === 'string' ? img.placement : `after “${img.placement.after_heading}”`;
  return `<figure>
  <img src="${img.src}" alt="">
  <figcaption><b>${escapeHtml(img.slot)}</b> · ${escapeHtml(where)} · ${img.width}×${img.height} · ${img.kb} KB
  <br><span>alt: ${escapeHtml(img.alt)}</span></figcaption>
</figure>`;
}

export function reviewSheetHtml(article, images) {
  return `<!doctype html><html><head><meta charset="utf-8"><style>
*{margin:0;box-sizing:border-box}
body{font-family:-apple-system,Helvetica,sans-serif;background:#f4f4f5;padding:28px;color:#18181b}
h1{font-size:22px;margin-bottom:18px}
.grid{display:grid;grid-template-columns:repeat(2,${SHEET_COLUMN_PX}px);gap:24px}
figure{background:#fff;border-radius:12px;padding:12px;box-shadow:0 1px 3px rgba(0,0,0,.1)}
figure img{width:100%;display:block;border-radius:6px;border:1px solid #e4e4e7}
figcaption{font-size:13px;margin-top:8px;line-height:1.45}
figcaption span{color:#52525b}
</style></head><body>
<h1>${escapeHtml(article.title)}</h1>
<div class="grid">${images.map(card).join('')}</div>
</body></html>`;
}
