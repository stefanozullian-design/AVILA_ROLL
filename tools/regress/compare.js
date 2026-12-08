// Compare two snapshots. Usage: node compare.js base.json new.json [--quiet]
const fs = require('fs');
const [A, B] = process.argv.slice(2).map(f => JSON.parse(fs.readFileSync(f, 'utf8')));
let fails = 0;
const out = (...a) => console.log(...a);

// 1) Errors
if (B.errors.length) { fails++; out('ERRORS in new run:'); B.errors.slice(0, 10).forEach(e => out('  ', e.split('\n')[0].slice(0, 220))); }

// 2) Data tables
const dt = [];
for (const k of new Set([...Object.keys(A.data), ...Object.keys(B.data)])) {
  const a = A.data[k], b = B.data[k];
  if (!a) dt.push(`+ ${k} (new, ${b.n} rows)`); else if (!b) dt.push(`- ${k} (gone, had ${a.n} rows)`);
  else if (a.h !== b.h) dt.push(`~ ${k}: ${a.n} → ${b.n} rows`);
}
if (dt.length) { out('DATA tables changed:'); dt.forEach(x => out('  ', x)); }

// 3) Simulation: deep diff with numeric tolerance
const diffs = [];
const walk = (x, y, path) => {
  if (diffs.length > 4000) return;
  if (typeof x === 'number' && typeof y === 'number') { if (Math.abs(x - y) > 1e-6 * Math.max(1, Math.abs(x))) diffs.push([path, x, y]); return; }
  if (x === null || y === null || typeof x !== 'object' || typeof y !== 'object') { if (JSON.stringify(x) !== JSON.stringify(y)) diffs.push([path, x, y]); return; }
  const ks = new Set([...Object.keys(x), ...Object.keys(y)]);
  for (const k of ks) walk(x[k], y[k], path + '.' + k);
};
walk(A.sim, B.sim, 'sim');
const simN = diffs.length; if (A.sourcing || B.sourcing) walk(A.sourcing || {}, B.sourcing || {}, 'sourcing');
if (diffs.length) {
  fails++;
  const byTop = {};
  diffs.forEach(([p]) => { const t = p.split('.').slice(0, 3).join('.'); byTop[t] = (byTop[t] || 0) + 1; });
  out(`SIM differs at ${diffs.length}${diffs.length > 4000 ? '+' : ''} values:`);
  Object.entries(byTop).sort((a, b) => b[1] - a[1]).slice(0, 25).forEach(([t, n]) => out('   ', n, t));
  diffs.slice(0, 12).forEach(([p, x, y]) => out('    e.g.', p, JSON.stringify(x)?.slice(0, 60), '→', JSON.stringify(y)?.slice(0, 60)));
} else out('SIM identical');

// 4) Pages
for (const k of new Set([...Object.keys(A.pages), ...Object.keys(B.pages)])) {
  const cl = t => (t || '').replace(/build [0-9a-f]{7}/gi, 'build X'); const a = cl(A.pages[k]).split('\n'), b = cl(B.pages[k]).split('\n');
  if (a.join('\n') === b.join('\n')) continue;
  const sa = new Set(a), sb = new Set(b);
  const gone = a.filter(l => !sb.has(l)), added = b.filter(l => !sa.has(l));
  out(`PAGE ${k}: -${gone.length} +${added.length} lines`);
  gone.slice(0, 6).forEach(l => out('     -', l.slice(0, 160)));
  added.slice(0, 6).forEach(l => out('     +', l.slice(0, 160)));
}
out(fails ? `\n${fails} hard difference(s)` : '\nNo hard differences');
