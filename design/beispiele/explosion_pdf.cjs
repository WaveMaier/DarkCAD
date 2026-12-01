// Explosionszeichnung (A4 quer) aus der FreeCAD-Projektion explosion.svg als PDF
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const dir = process.argv[2], out = process.argv[3], projekt = process.argv[4];

const svg = fs.readFileSync(path.join(dir, 'explosion.svg'), 'utf8');
const pos = JSON.parse(fs.readFileSync(path.join(dir, 'explosion_pos.json'), 'utf8'));
const ds = [...svg.matchAll(/d="([^"]+)"/g)].map(m => m[1]);
const nums = ds.join(' ').match(/-?\d+(\.\d+)?(e-?\d+)?/g).map(Number);
const xs = nums.filter((_, i) => i % 2 === 0), ys = nums.filter((_, i) => i % 2 === 1).map(y => -y);
pos.forEach(p => { xs.push(p.x + 14); ys.push(-p.y); });
const x0 = Math.min(...xs) - 4, x1 = Math.max(...xs) + 4, y0 = Math.min(...ys) - 4, y1 = Math.max(...ys) + 4;
const w = x1 - x0, h = y1 - y0;
const scale = [5, 4, 3, 2, 1].find(s => w * s <= 190 && h * s <= 150) || 1;

const balloons = pos.map(p => {
  const x = p.x, y = -p.y, bx = p.x + 10;
  return `<line x1="${x}" y1="${y}" x2="${bx - 2.2}" y2="${y}" stroke="#000" stroke-width="0.12"/>
    <circle cx="${x}" cy="${y}" r="0.45" fill="#000"/>
    <circle cx="${bx}" cy="${y}" r="2.2" fill="#fff" stroke="#000" stroke-width="0.15"/>
    <text x="${bx}" y="${y + 1}" font-size="2.8" text-anchor="middle" font-family="Helvetica, Arial, sans-serif">${p.nr}</text>`;
}).join('');

const html = `<!doctype html><html><head><meta charset="utf-8"><style>
@page { size: 297mm 210mm; margin: 0 }
html, body { margin: 0; font-family: Helvetica, Arial, sans-serif; color: #000 }
.page { position: relative; width: 297mm; height: 210mm; box-sizing: border-box; padding: 10mm }
.frame { position: absolute; inset: 10mm; border: 0.5mm solid #000 }
.draw { position: absolute; left: 20mm; top: 18mm; width: 190mm; height: 150mm; display: flex; align-items: center; justify-content: center }
table { position: absolute; right: 10mm; bottom: 10mm; border-collapse: collapse; font-size: 8.5pt; width: 110mm }
td, th { border: 0.25mm solid #000; padding: 1.4mm 2mm; text-align: left; font-weight: normal }
th { font-size: 7pt; color: #333 }
.t { font-size: 12pt; font-weight: bold }
</style></head><body><div class="page"><div class="frame"></div>
<div class="draw"><svg xmlns="http://www.w3.org/2000/svg" width="${(w * scale).toFixed(1)}mm" height="${(h * scale).toFixed(1)}mm" viewBox="${x0} ${y0} ${w} ${h}">
<g fill="none" stroke="#000" stroke-width="${(0.35 / scale).toFixed(3)}" stroke-linecap="round" transform="scale(1,-1)">${ds.map(d => `<path d="${d}"/>`).join('')}</g>
${balloons}</svg></div>
<table>
<tr><th>Pos.</th><th>Teil</th><th>Material</th></tr>
<tr><td>1</td><td>Deckel</td><td>Messing 0,3 mm</td></tr>
<tr><td>2</td><td>Rahmen</td><td>Messing 0,3 mm</td></tr>
<tr><td>3</td><td>Platine</td><td>aus Inputs/Platine.step</td></tr>
<tr><td colspan="3" class="t">Explosionszeichnung</td></tr>
<tr><td colspan="2">${projekt}</td><td>Maßstab ${scale}:1 · 01.12.2026</td></tr>
</table></div></body></html>`;

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.setContent(html);
  await page.pdf({ path: out, width: '297mm', height: '210mm', printBackground: true });
  await page.screenshot({ path: out.replace(/\.pdf$/, '.png'), fullPage: true });
  await browser.close();
  console.log(`scale ${scale}:1, drawing ${(w * scale).toFixed(0)}x${(h * scale).toFixed(0)} mm, ${ds.length} paths`);
})();
