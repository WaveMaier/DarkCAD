// Projekt 2 im schmalen Fenster wie im Screenshot (584 breit): welche Dateien sind anklickbar, geht die Vorschau?
const { chromium } = require('playwright');
const [, , html, shots] = process.argv;
(async () => {
  const b = await chromium.launch({ channel: 'chrome' });
  const page = await b.newPage({ viewport: { width: 584, height: 1180 } });
  const errs = []; page.on('pageerror', e => errs.push(e.message)); page.on('console', m => m.type() === 'error' && errs.push(m.text()));
  await page.goto('file://' + html);
  await page.click('tr[data-act="proj"][data-id="b2"]');
  const rows = await page.$$eval('#drawer .dc-file', r => r.map(x => `${x.tagName === 'BUTTON' ? 'klickbar' : 'nicht klickbar'}: ${x.querySelector('.name').textContent}`));
  console.log(rows.join('\n'));
  await page.screenshot({ path: shots + '/s_1.png' });
  await page.click('#drawer button.dc-file');
  try { await page.waitForSelector('#wb canvas', { timeout: 30000 }); console.log('STEP-Vorschau: da'); } catch { console.log('STEP-Vorschau: ' + await page.textContent('#wb')); }
  await page.waitForTimeout(800);
  await page.screenshot({ path: shots + '/s_2.png' });
  console.log('Fehler: ' + (errs.join(' / ') || 'keine'));
  await b.close();
})();
