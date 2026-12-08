// Regression snapshot: load scenario + rules through the app's own paths, rerun the simulation,
// render every page, and write a JSON "photo". Usage: node snap.js <scenario> <rules> <out.json> [app.html]
const { chromium } = require('playwright');
const fs = require('fs');
const [SC, RULES, OUT, APP = '/home/user/AVILA_ROLL/AVILA_Roll.html'] = process.argv.slice(2);
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1600, height: 1000 } }); const p = await ctx.newPage();
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  p.on('dialog', d => d.dismiss().catch(() => {}));
  await p.clock.setFixedTime(new Date('2026-12-08T18:00:00'));
  await p.goto('file://' + APP, { waitUntil: 'load' });
  await p.addScriptTag({ path: (process.env.XLSX_JS || require.resolve('xlsx/dist/xlsx.full.min.js')) });
  await p.waitForTimeout(800);
  await p.evaluate(rules => { document.getElementById('ac-gate')?.remove(); _xlAdoptRules(rules); },
    JSON.parse(fs.readFileSync(RULES, 'utf8')));
  await p.setInputFiles('#import-json-input', SC);
  await p.waitForFunction(() => DB.elements.length > 0 && !!S.simResults, null, { timeout: 180000 });
  await p.waitForTimeout(1500);
  const loadErrs = errs.length;

  // 1) Simulation, rerun from scratch, both passes as runSimulation does (autoPropose off → pass 2 only).
  const sim = await p.evaluate(() => {
    const H = _simEffectiveHorizon();
    const r = simulate(getFacElements(), getFacConnections(), H, true);
    S.simResults = r; S.simResults.simHorizon = H;
    const o = {};
    for (const k of Object.keys(r)) if (k !== 'runId') o[k] = r[k];
    return JSON.parse(JSON.stringify(o));
  });

  // 2) Data state after load (counts + a stable hash per table), so silent data changes show.
  const data = await p.evaluate(() => {
    const h = s => { let x = 0x811c9dc5; for (let i = 0; i < s.length; i++) { x ^= s.charCodeAt(i); x = Math.imul(x, 0x01000193); } return (x >>> 0).toString(16); };
    const o = {};
    for (const k of Object.keys(DB)) { const v = DB[k]; const s = JSON.stringify(v) || ''; o[k] = { n: Array.isArray(v) ? v.length : (v && typeof v === 'object' ? Object.keys(v).length : 0), h: h(s) }; }
    o.__XLMAP = { h: h(JSON.stringify(XLMAP)) };
    return o;
  });

  // 2b) Network Sourcing Check (weekly report) for the last 4 weeks — leans on product and site names.
  const sourcing = await p.evaluate(() => {
    const out = {}; const last = (DB.real_shipments_daily || []).reduce((m, r) => r.date > m ? r.date : m, '');
    for (let w = 0; w < 4; w++) { const d = _addDays(last, 1 - 7 * w); try { out[d] = JSON.parse(JSON.stringify(geoSourcingCheck(d))); } catch (e) { out[d] = 'ERR ' + e.message; } }
    return out;
  });
  // 3) Every page's visible text.
  const pages = {};
  const grab = async (name, fn) => {
    const before = errs.length;
    try { await p.evaluate(fn); await p.waitForTimeout(350); } catch (e) { errs.push(name + ': ' + e.message); }
    const t = await p.evaluate(() => document.body.innerText.replace(/Build [0-9a-f]{7}/g, ''));
    pages[name] = t;
    if (errs.length > before) pages[name + ' !errors'] = errs.slice(before).join('\n');
  };
  for (const sec of ['production', 'demand', 'logistics', 'results', 'configuration']) {
    const labels = await p.evaluate(s => { switchTopSection(s); return [...document.querySelectorAll('#second-row .sec-tab')].map(b => b.textContent.trim()); }, sec);
    for (let i = 0; i < labels.length; i++) {
      if (/↗|Push to BI|Rules/.test(labels[i]) && !/Simulation Rules/.test(labels[i])) continue;
      await grab(`${sec}/${labels[i]}`, new Function(`switchTopSection('${sec}');document.querySelectorAll('#second-row .sec-tab')[${i}].click()`));
    }
  }
  await grab('configuration/AI Agent', () => { switchTopSection('configuration'); switchView('cfgpanel'); renderCfgPanel('ai'); });
  // Sister pages read the saved scenario from this browser's storage.
  await p.evaluate(() => { try { autoSave(); } catch (e) {} });
  await p.waitForTimeout(3000);
  for (const [nm, url] of [['SALES', 'AVILA_Sales.html'], ['MILLS', 'AVILA_Mills.html']]) {
    const q = await ctx.newPage();
    q.on('pageerror', e => errs.push(nm + ': ' + e.message));
    q.on('dialog', d => d.dismiss().catch(() => {}));
    await q.clock.setFixedTime(new Date('2026-12-08T18:00:00'));
    await q.goto('file://' + APP.replace('AVILA_Roll.html', url), { waitUntil: 'load' });
    await q.addScriptTag({ path: (process.env.XLSX_JS || require.resolve('xlsx/dist/xlsx.full.min.js')) }).catch(() => {});
    await q.waitForTimeout(6000);
    await q.evaluate(() => document.getElementById('ac-gate')?.remove()).catch(() => {});
    pages[nm] = await q.evaluate(() => document.body.innerText.replace(/Build [0-9a-f]{7}/g, ''));
    await q.close();
  }
  fs.writeFileSync(OUT, JSON.stringify({ app: APP, loadErrs, errors: errs, data, sim, sourcing, pages }));
  console.log('pages', Object.keys(pages).length, 'errors', errs.length, errs.slice(0, 5));
  await b.close();
})();
