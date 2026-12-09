// Screenshots of a built page, for a person or the verifier agent to look at, with a count of what went wrong while it loaded.
// It serves the page's folder over http itself (from file:// the page cannot fetch its team files) and opens each view asked for.
//
//   node page_shots.js docs/index.html [--views ratings,team] [--out DIR] [--width 1280] [--dark] [--team 130] [--block-espn]
//                                      [--full] [--scale 1] [--element SELECTOR]
//
// The options combine (a phone in dark mode with ESPN refused is --width 390 --dark --block-espn). One run is one width and one mode.
//
//   --views       what to open, comma separated. A name is a tab (ratings, team, shots, about); anything with a # is an address as
//                 the page writes it, for one state of a tab: "#shots?t=130&p=opp&v=shots", "#team?t=130&s=2026", "#ratings?c=7".
//                 All four tabs if left out.
//   --width       1280 for a desk, 390 for a phone
//   --dark        the page in dark mode
//   --team        the favorite team's id, as the page keeps it in localStorage['ncaa-fav'] (the Team and Shot Charts tabs open on it)
//   --block-espn  refuse every request to ESPN's image server, to see the page without logos and photos
//   --full        the whole length of each view, not only the first screen
//   --scale       2 for a picture twice as sharp, when a detail has to be judged
//   --element     a close-up of the first thing in each view that matches this CSS selector (for example "#tm-tiles"), in place of
//                 the screen
//   --help        print this
//
// Needs Playwright and a Chromium: both are preinstalled in a Claude Code cloud session and deliberately not in package.json (a second
// copy would not find the session's browser). Elsewhere: npm install --no-save playwright, then npx playwright install chromium.
// Exits 1 if the page threw an error or the document is wider than the window in any view, 2 if it could not run.
const fs = require('fs'), path = require('path'), http = require('http'), os = require('os');
const argv = process.argv.slice(2), opt = { views: 'ratings,team,shots,about', out: path.join(os.tmpdir(), 'page_shots'), width: 1280, scale: 1 };
let pageFile = null;
function stop(m) { console.log(m); process.exit(2); }
if (argv.indexOf('--help') >= 0 || argv.indexOf('-h') >= 0) {   // the comment at the top of this file is the help
  const lines = fs.readFileSync(__filename, 'utf8').split('\n'), end = lines.findIndex(l => l.slice(0, 2) !== '//');
  console.log(lines.slice(0, end).map(l => l.replace(/^\/\/ ?/, '')).join('\n')); process.exit(0);
}
for (let i = 0; i < argv.length; i++) {
  const a = argv[i];
  if (a === '--dark') opt.dark = true; else if (a === '--block-espn') opt.blockEspn = true; else if (a === '--full') opt.full = true;
  else if (a.slice(0, 2) === '--') { if (i + 1 >= argv.length) stop('missing value for ' + a); opt[a.slice(2)] = argv[++i]; }
  else pageFile = a;
}
if (!pageFile || !fs.existsSync(pageFile)) stop('usage: node page_shots.js docs/index.html [options]; --help lists them');
let chromium; try { chromium = require('playwright').chromium; } catch (e) { stop('Playwright is not installed (see the top of this file)'); }
const root = path.dirname(path.resolve(pageFile)), width = +opt.width || 1280, phone = width < 600;
const types = { '.html': 'text/html; charset=utf-8', '.json': 'application/json' };
const srv = http.createServer((q, r) => { const f = path.join(root, decodeURIComponent(q.url.split('?')[0]).replace(/^\/+/, '') || path.basename(pageFile));
  if (f.indexOf(root) !== 0) { r.writeHead(403); return r.end(); }
  fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); r.end(b); }); });
srv.listen(0, '127.0.0.1', async () => {
  fs.mkdirSync(opt.out, { recursive: true });
  const b = await chromium.launch(), ctx = await b.newContext({ viewport: { width, height: phone ? 844 : 900 }, deviceScaleFactor: +opt.scale || 1, colorScheme: opt.dark ? 'dark' : 'light' });
  if (opt.team) await ctx.addInitScript(t => { try { localStorage.setItem('ncaa-fav', t); } catch (e) {} }, String(opt.team));
  const base = 'http://127.0.0.1:' + srv.address().port + '/' + path.basename(pageFile), tag = width + (opt.dark ? '-dark' : '') + (opt.blockEspn ? '-noespn' : '');
  let failed = false;
  for (const v of String(opt.views).split(',').map(s => s.trim()).filter(Boolean)) {
    const hash = v[0] === '#' ? v : '#' + v, name = hash.slice(1).replace(/[^a-z0-9]+/gi, '-').replace(/-$/, '');
    const p = await ctx.newPage(), errs = [], lost = []; let espn = 0, espnBad = 0;
    p.on('pageerror', e => errs.push(String(e).split('\n')[0]));
    p.on('console', m => { if (m.type() === 'error' && !/Failed to load resource|espncdn/.test(m.text())) errs.push('console: ' + m.text().slice(0, 200)); });
    p.on('requestfailed', q => { if (/espncdn/.test(q.url())) espnBad++; else lost.push(q.url().slice(0, 120)); });
    p.on('response', r => { if (/espncdn/.test(r.url())) { espn++; if (r.status() >= 400) espnBad++; } else if (r.status() >= 400) lost.push(r.status() + ' ' + r.url().slice(0, 120)); });
    if (opt.blockEspn) await p.route(/espncdn\.com/, r => r.abort());
    await p.goto(base + hash); await p.waitForTimeout(1800);
    if (opt.full) { await p.evaluate(async () => { for (let y = 0; y < document.documentElement.scrollHeight; y += 700) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 120)); } window.scrollTo(0, 0); }); await p.waitForTimeout(600); }
    const wide = await p.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    const file = path.join(opt.out, tag + '-' + name + '.png');
    if (opt.element) { const l = p.locator(opt.element).first(); if (await l.count()) { await l.scrollIntoViewIfNeeded(); await p.waitForTimeout(400); await l.screenshot({ path: file }); } else console.log('  nothing matches ' + opt.element + ' in ' + hash); }
    else await p.screenshot({ path: file, fullPage: !!opt.full });
    console.log(hash + ' -> ' + file + ' | errors: ' + (errs.length ? errs.join(' | ') : 'none') + ' | own requests that failed: ' + (lost.length ? lost.join(', ') : 'none') +
      ' | requests to ESPN: ' + (espn + espnBad) + ', ' + espnBad + ' failed' + ' | wider than the window: ' + (wide[0] > wide[1] + 1 ? wide[0] + ' > ' + wide[1] : 'no'));
    if (errs.length || lost.length || wide[0] > wide[1] + 1) failed = true;
    await p.close();
  }
  await b.close(); srv.close(); process.exit(failed ? 1 : 0);
});
