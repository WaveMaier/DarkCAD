// Klicktest DarkCAD.html per file:// (wie Doppelklick): Beispiele, Vorschauen, Settings, Anlegen, CAD Lock
const { chromium, webkit } = require('playwright');
const [, , html, shots, engine = 'chrome'] = process.argv;
const log = [];
const ok = (c, t) => log.push(`${c ? 'OK ' : 'XX '} ${t}`);
process.on('exit', () => console.log(log.join('\n')));
(async () => {
  const browser = engine === 'webkit' ? await webkit.launch() : await chromium.launch({ channel: 'chrome' });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = [];
  page.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  page.on('pageerror', e => errs.push(e.message));
  const shot = n => page.screenshot({ path: `${shots}/k_${engine}_${n}.png` });
  await page.goto('file://' + html);
  const rows = await page.$$eval('tr[data-open] td.mono', t => t.map(x => x.textContent.trim()));
  ok(rows.length === 3, `Projektliste: ${rows.join(' | ')}`);
  await shot('1_liste');

  // Beispiel 1: gesperrtes Projekt mit Outputs
  await page.click('tr[data-act="proj"][data-id="b1"]');
  const files = await page.$$eval('#drawer .dc-file .name', t => t.map(x => x.textContent));
  ok(files.length === 9 + 1, `Projekt 1 Dateien: ${files.length} (${files.slice(0, 3).join(', ')} …)`);
  ok(await page.$('#drawer [data-act="unlock"]') !== null, 'Projekt 1 gesperrt, Entsperren da');
  const hist = await page.$$eval('#drawer .tile', t => t.length);
  ok(hist === 4, `Historie: ${hist} Einträge`);
  await shot('2_projekt1');

  const viewFile = async (name, sel, wait = 30000) => {
    const btn = page.locator('#drawer .dc-file', { hasText: name }).first();
    await btn.click();
    try { await page.waitForSelector(`#wb ${sel}`, { timeout: wait }); ok(true, `Vorschau ${name}: ${sel}`); }
    catch { ok(false, `Vorschau ${name}: ${await page.textContent('#wb')}`); }
    await page.waitForTimeout(800);
  };
  await viewFile('Platine.step', 'canvas'); await shot('3_platine'); await page.keyboard.press('Escape');
  await viewFile('1_Abschirmhaube_Rev1_0.step', 'canvas'); await shot('4_haube'); await page.keyboard.press('Escape');
  await viewFile('Explosionszeichnung.pdf', 'iframe'); await page.waitForTimeout(1500); await shot('5_pdf'); await page.keyboard.press('Escape');
  await viewFile('_Vorne.dxf', 'svg.dc-dxf'); await shot('6_dxf_vorne');
  const paths = await page.$$eval('#wb svg path', p => p.length); ok(paths === 7, `DXF Vorne: ${paths} Linien`);
  await page.keyboard.press('Escape');
  await viewFile('_Unten.dxf', 'svg.dc-dxf'); await shot('7_dxf_unten'); await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');

  // Settings
  await page.click('[data-act="nav"][data-v="settings"]');
  await shot('8_settings');
  const href = await page.getAttribute('a.link', 'href');
  ok(href === 'https://github.com/spkane/freecad-addon-robust-mcp-server', `Bridge-Link: ${href}`);
  await page.click('[data-act="kiadd"][data-k="vscode"]');
  ok(await page.$('[data-act="kiadd"]') === null, 'VS Code eingetragen');
  await page.click('#mcp [data-act="connect"]');
  await page.waitForSelector('#view .badge.good:text("Läuft")', { timeout: 5000 });
  ok(true, 'Bridge: Läuft');
  await shot('9_settings_nach');

  // Neues Projekt: Nummer läuft weiter
  await page.click('[data-act="nav"][data-v="projects"]');
  await page.click('[data-act="newproj"]');
  await page.click('[data-act="pickrub"][data-k="blech"]');
  await page.fill('#f-name', 'Winkel');
  const pfad = await page.textContent('#f-path');
  ok(pfad === 'Projects/Blech/4_Winkel_Rev1_0/', `Ordner: ${pfad}`);
  await page.click('#f-ok');
  // In FreeCAD öffnen, dann CAD Lock
  await page.click('#drawer [data-act="freecad"]');
  await page.waitForSelector('#drawer [data-act="cadlock"]:not([disabled])');
  await page.click('#drawer [data-act="cadlock"]');
  await page.waitForSelector('#drawer [data-act="unlock"]', { timeout: 8000 });
  const outs = await page.$$eval('#drawer .dc-file .name', t => t.filter(x => /Winkel.*\.(step|pdf|dxf)$/.test(x.textContent)).length);
  ok(outs === 8, `CAD Lock: ${outs} Outputs`);
  // Entsperren mit falschem, dann richtigem Passwort
  await page.click('#drawer [data-act="unlock"]');
  await page.fill('#u-user', 'admin'); await page.fill('#u-pass', 'x'); await page.click('[data-act="unlockgo"]');
  ok((await page.textContent('#u-err')).includes('falsch'), 'Falsches Passwort abgelehnt');
  await page.fill('#u-pass', 'admin'); await page.click('[data-act="unlockgo"]');
  ok(await page.$('#drawer [data-act="cadlock"]') !== null, 'admin/admin entsperrt');
  await page.keyboard.press('Escape');
  await shot('10_liste_nach');

  ok(errs.length === 0, `Konsolenfehler: ${errs.length ? errs.join(' / ') : 'keine'}`);
  await browser.close();
})().catch(e => { log.push('script error: ' + e.message.split('\n')[0]); process.exit(1); });
