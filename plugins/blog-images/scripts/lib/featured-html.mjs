// HTML for the featured image ("split-circle" layout): text column on the
// left, AI illustration inside a soft backdrop circle on the right, optional
// letter badges and sparkles, footer wordmark or real logo bottom-left.
// All sizes are in design units of a 1280×640 canvas, scaled by --u.

const DESIGN_WIDTH = 1280;
const DESIGN_HEIGHT = 640;
const HEADLINE_MAX_LINES = 3;
const HEADLINE_MIN_PX = 44;
const BADGE_POSITIONS = [
  { left: 830, top: 104 }, { left: 1150, top: 92 },
  { left: 800, top: 486 }, { left: 1140, top: 470 },
];
const SPARKLES = [
  { left: 1060, top: 52, size: 26 }, { left: 744, top: 300, size: 20 }, { left: 1200, top: 300, size: 18 },
];

export function escapeHtml(text) {
  return String(text)
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#39;');
}

function headlineHtml(headline, highlight) {
  if (!highlight) return escapeHtml(headline);
  const at = headline.indexOf(highlight);
  return escapeHtml(headline.slice(0, at))
    + `<span class="hl">${escapeHtml(highlight)}</span>`
    + escapeHtml(headline.slice(at + highlight.length));
}

function footerHtml(footer, logoDataUrl) {
  if (footer.type === 'logo') return `<img class="logo" src="${logoDataUrl}" alt="">`;
  const parts = footer.parts
    .map((p) => `<span style="color:${p.color}">${escapeHtml(p.text)}</span>`)
    .join(' ');
  return `<div class="wordmark">${parts}</div>`;
}

function sparkleSvg(color, { left, top, size }) {
  return `<svg class="spark" style="left:calc(var(--u)*${left}px);top:calc(var(--u)*${top}px);`
    + `width:calc(var(--u)*${size}px);height:calc(var(--u)*${size}px)" viewBox="0 0 24 24">`
    + `<path fill="${color}" d="M12 0C13 7 17 11 24 12C17 13 13 17 12 24C11 17 7 13 0 12C7 11 11 7 12 0Z"/></svg>`;
}

function decorationsHtml(template, badges) {
  const badgeHtml = badges.map((b, i) => {
    const pos = BADGE_POSITIONS[i];
    return `<div class="badge" style="left:calc(var(--u)*${pos.left}px);top:calc(var(--u)*${pos.top}px);`
      + `background:${b.bg};color:${b.color}">${escapeHtml(b.text)}</div>`;
  }).join('');
  const sparkColor = template.sparkle_color;
  const sparks = sparkColor ? SPARKLES.map((s) => sparkleSvg(sparkColor, s)).join('') : '';
  return badgeHtml + sparks;
}

// Scale so the whole 1280×640 design fits; other ratios (OG) get centred.
function unit(size) {
  return Math.min(size.width / DESIGN_WIDTH, size.height / DESIGN_HEIGHT);
}

function styles(kit, fonts, size) {
  const c = kit.template.colors;
  const t = kit.typography;
  return `
@font-face{font-family:"Brand";src:url(${fonts.brand}) format("woff2");font-weight:100 900}
${fonts.arabic ? `@font-face{font-family:"BrandArabic";src:url(${fonts.arabic})}` : ''}
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:${size.width}px;height:${size.height}px;overflow:hidden}
body{--u:${unit(size)};position:relative;background:${c.background};
  font-family:"Brand",sans-serif;-webkit-font-smoothing:antialiased}
.frame{position:absolute;width:calc(var(--u)*${DESIGN_WIDTH}px);height:calc(var(--u)*${DESIGN_HEIGHT}px);
  left:calc((${size.width}px - var(--u)*${DESIGN_WIDTH}px)/2);top:calc((${size.height}px - var(--u)*${DESIGN_HEIGHT}px)/2)}
.text{position:absolute;left:calc(var(--u)*72px);top:0;bottom:calc(var(--u)*90px);
  width:calc(var(--u)*590px);display:flex;flex-direction:column;justify-content:center;gap:calc(var(--u)*22px)}
.eyebrow{align-self:flex-start;background:${c.eyebrow_bg};color:${c.eyebrow_text};font-weight:800;
  font-size:calc(var(--u)*19px);letter-spacing:.08em;text-transform:uppercase;border-radius:999px;
  padding:calc(var(--u)*9px) calc(var(--u)*22px)}
h1{color:${c.headline};font-weight:800;letter-spacing:-.02em;line-height:1.1;font-size:calc(var(--u)*70px)}
h1 .hl{color:${c.highlight}}
.sub{color:${c.subline};font-weight:500;font-size:calc(var(--u)*28px);line-height:1.35}
.pills{display:flex;gap:calc(var(--u)*12px);flex-wrap:wrap}
.pill{color:${c.pill_text};border:calc(var(--u)*2px) solid ${c.pill_border};border-radius:999px;font-weight:700;
  font-size:calc(var(--u)*19px);padding:calc(var(--u)*8px) calc(var(--u)*20px);background:${c.background}}
.footer{position:absolute;left:calc(var(--u)*72px);bottom:calc(var(--u)*44px)}
.wordmark{font-weight:800;font-size:calc(var(--u)*28px);letter-spacing:-.01em}
.logo{height:calc(var(--u)*52px);display:block}
.circle{position:absolute;left:calc(var(--u)*690px);top:calc(var(--u)*-20px);width:calc(var(--u)*620px);
  height:calc(var(--u)*620px);border-radius:50%;
  background:radial-gradient(circle at 50% 50%,${c.backdrop} 0%,${c.backdrop} 55%,${c.backdrop_edge} 100%)}
.art{position:absolute;left:calc(var(--u)*785px);top:calc(var(--u)*75px);width:calc(var(--u)*430px);
  height:calc(var(--u)*430px);object-fit:contain}
.badge{position:absolute;width:calc(var(--u)*72px);height:calc(var(--u)*72px);border-radius:50%;display:flex;
  align-items:center;justify-content:center;font-family:"BrandArabic","${t.arabic_family ?? 'Geeza Pro'}",sans-serif;
  font-size:calc(var(--u)*34px);font-weight:700;box-shadow:0 calc(var(--u)*6px) calc(var(--u)*18px) rgba(0,0,0,.08)}
.spark{position:absolute}`;
}

/**
 * featured: plan.featured. assets: { art, brandFont, arabicFont?, logo? } as data URLs.
 * size: { width, height } of the output.
 */
export function buildFeaturedHtml(kit, featured, assets, size) {
  const badges = featured.badges ?? kit.template.badges ?? [];
  const pills = (featured.pills ?? []).map((p) => `<span class="pill">${escapeHtml(p)}</span>`).join('');
  const fonts = { brand: assets.brandFont, arabic: assets.arabicFont };
  return `<!doctype html><html lang="${escapeHtml(kit.client.language ?? 'en')}"><head><meta charset="utf-8">
<style>${styles(kit, fonts, size)}</style></head><body><div class="frame">
<div class="circle"></div>
<img class="art" src="${assets.art}" alt="">
${decorationsHtml(kit.template, badges)}
<div class="text">
  ${featured.eyebrow ? `<div class="eyebrow">${escapeHtml(featured.eyebrow)}</div>` : ''}
  <h1>${headlineHtml(featured.headline, featured.highlight)}</h1>
  ${featured.subline ? `<p class="sub">${escapeHtml(featured.subline)}</p>` : ''}
  ${pills ? `<div class="pills">${pills}</div>` : ''}
</div>
<div class="footer">${footerHtml(kit.template.footer, assets.logo)}</div>
</div></body></html>`;
}

/**
 * Runs in the page: shrinks the headline until it fits HEADLINE_MAX_LINES and
 * reports whether the text column still overflows.
 */
export const FIT_SCRIPT = `(() => {
  const h1 = document.querySelector('h1');
  const u = parseFloat(getComputedStyle(document.body).getPropertyValue('--u'));
  const lineHeight = () => parseFloat(getComputedStyle(h1).lineHeight);
  let px = parseFloat(getComputedStyle(h1).fontSize);
  while (h1.offsetHeight > lineHeight() * ${HEADLINE_MAX_LINES} + 1 && px > ${HEADLINE_MIN_PX} * u) {
    px -= 2 * u;
    h1.style.fontSize = px + 'px';
  }
  const text = document.querySelector('.text');
  const lines = Math.round(h1.offsetHeight / lineHeight());
  return { headlineLines: lines, headlinePx: Math.round(px / u),
    overflow: text.scrollHeight > text.clientHeight + 1 || lines > ${HEADLINE_MAX_LINES} };
})()`;
