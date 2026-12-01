// FreeCAD-Vorschau: Beispielmodelle, neues Projekt (Platzhalter), echte FreeCAD-Datei über "+ Datei" (nur gelesen)
const { chromium } = require('playwright');
const [, , html, echt, shots] = process.argv;
const log = [];
const ok = (c, t) => log.push(`${c ? 'OK ' : 'XX '} ${t}`);
process.on('exit', () => console.log(log.join('\n')));
(async () => {
  const b = await chromium.launch({ channel: 'chrome' });
  const page = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = []; page.on('pageerror', e => errs.push(e.message)); page.on('console', m => m.type() === 'error' && errs.push(m.text()));
  await page.goto('file://' + html);
  const fcstd = async (proj, shot, wait = 30000) => {
    await page.click(`tr[data-act="proj"][data-id="${proj}"]`);
    const t0 = Date.now();
    await page.click('#drawer [data-w="freecad"]');
    try { await page.waitForSelector('#wb canvas', { timeout: wait }); ok(true, `${proj}: FreeCAD-Vorschau nach ${Date.now() - t0} ms`); }
    catch { ok(false, `${proj}: ${await page.textContent('#wb')}`); }
    await page.waitForTimeout(800); await page.screenshot({ path: `${shots}/f_${shot}.png` });
    await page.keyboard.press('Escape'); await page.keyboard.press('Escape');
  };
  await fcstd('b1', 'haube');
  await fcstd('b2', 'deckplatte');
  // Neues Projekt: Modell ohne Datei im Klickdummy
  await page.click('[data-act="newproj"]'); await page.click('[data-act="pickrub"][data-k="blech"]');
  await page.fill('#f-name', 'Winkel'); await page.click('#f-ok');
  await page.click('#drawer [data-act="freecad"]');
  await page.waitForSelector('#drawer [data-w="freecad"]');
  await page.click('#drawer [data-w="freecad"]');
  ok((await page.textContent('#wb')).includes('Klickdummy'), `Neues Projekt: ${await page.textContent('#wb')}`);
  await page.keyboard.press('Escape');
  // Echte FreeCAD-Datei (GUI-gespeichert) in Inputs legen und ansehen
  const [fc] = await Promise.all([page.waitForEvent('filechooser'), page.click('#drawer [data-act="addfile"]')]);
  await fc.setFiles(echt);
  await page.waitForTimeout(300);
  const t0 = Date.now();
  await page.locator('#drawer .dc-file', { hasText: '.FCStd' }).first().click();
  try { await page.waitForSelector('#wb canvas', { timeout: 120000 }); ok(true, `Echte FreeCAD-Datei: Vorschau nach ${Date.now() - t0} ms`); }
  catch { ok(false, `Echte FreeCAD-Datei: ${await page.textContent('#wb')}`); }
  await page.waitForTimeout(1500); await page.screenshot({ path: `${shots}/f_echt.png` });
  ok(errs.length === 0, `Konsolenfehler: ${errs.join(' / ') || 'keine'}`);
  await b.close();
})().catch(e => { log.push('script error: ' + e.message.split('\n')[0]); process.exit(1); });
