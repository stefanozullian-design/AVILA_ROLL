# Regression check for AVILA_Roll.html

Proves that a change to the app leaves the results the same. It loads a scenario and the
demand rules through the app's own import, reruns the simulation, runs the Network Sourcing
Check for the last four weeks, opens every page, and writes all of it to one JSON "photo".
Two photos are compared value by value.

Scenario files and photos hold plant data: keep them OUT of this repository (it is public).

```bash
# photo of the version on main (copy main's three html files to a folder first)
node tools/regress/snap.js <scenario.json> <Avila_Demand_Rules.json> /tmp/base.json /path/to/main/AVILA_Roll.html
# photo of the working copy
node tools/regress/snap.js <scenario.json> <Avila_Demand_Rules.json> /tmp/new.json
node tools/regress/compare.js /tmp/base.json /tmp/new.json
```

Needs Playwright with Chromium. The page cannot load its CDN libraries offline, so the
SheetJS file is injected: install `xlsx` where Node finds it, or set `XLSX_JS` to the path
of `xlsx.full.min.js`. The clock is frozen at 2026-12-08 18:00 so dates do not drift.

`compare.js` reports page errors, tables whose content changed, every simulation or
sourcing value that differs, and the lines each page gained or lost. "No hard differences"
means the simulation and the sourcing check are identical.
