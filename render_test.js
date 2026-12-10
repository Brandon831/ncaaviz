// Draws the shot chart with the page's own code on a real canvas: node render_test.js docs/index.html   (needs npm ci)
// jsdom has no canvas, so smoke_test.js cannot see what is drawn. Here every <canvas> gets a real surface (@napi-rs/canvas), each
// drawing command is recorded, and the test fails (exit 1) if a command carries NaN or Infinity (which a browser skips in silence,
// leaving a hole in the chart), if a view draws nothing, or if the picture comes out blank. The pictures are saved in the system's
// temporary folder: court-<view>.png.
const { JSDOM, VirtualConsole } = require('jsdom'); const fs = require('fs'), path = require('path'), os = require('os'); const { createCanvas } = require('@napi-rs/canvas');
const page = process.argv[2]; if (!page) { console.log('usage: node render_test.js docs/index.html'); process.exit(2); }
const root = path.dirname(path.resolve(page)), html = fs.readFileSync(page, 'utf8');
const problems = []; const fail = m => { problems.push(m); console.log('PROBLEM:', m); };
const vc = new VirtualConsole(); vc.on('jsdomError', e => fail('jsdom: ' + (e && e.message)));
let log = [], width = 628;      // the width the page finds for the chart: a desk, or 330 for a phone
const surfaces = new WeakMap();
const dom = new JSDOM(html, { runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc, url: 'https://example.test/index.html', beforeParse(w) {
  function surface(el) { let s = surfaces.get(el); if (!s) { s = createCanvas(el.width || 300, el.height || 150); surfaces.set(el, s); } return s; }
  // the surface is resized at the moment the page sets width or height (that is when a canvas is cleared), not later
  ['width', 'height'].forEach(prop => { const desc = Object.getOwnPropertyDescriptor(w.HTMLCanvasElement.prototype, prop);
    Object.defineProperty(w.HTMLCanvasElement.prototype, prop, { get() { return desc.get.call(this); }, set(v) { desc.set.call(this, v); surface(this)[prop] = v; } }); });
  w.HTMLCanvasElement.prototype.getContext = function () {
    const ctx = surface(this).getContext('2d');
    if (!ctx.__logged) { ctx.__logged = true;
      ['moveTo', 'lineTo', 'arc', 'rect', 'fillRect', 'strokeRect', 'fillText', 'translate', 'rotate', 'setTransform', 'setLineDash', 'beginPath', 'closePath', 'fill', 'stroke', 'clip', 'save', 'restore'].forEach(m => {
        const orig = ctx[m].bind(ctx); ctx[m] = (...a) => { log.push([m, a]); return orig(...a); }; });
    }
    return ctx; };
  w.HTMLCanvasElement.prototype.toPNG = function () { return surface(this).toBuffer('image/png'); };
  w.HTMLCanvasElement.prototype.pixels = function () { const s = surface(this); return s.getContext('2d').getImageData(0, 0, s.width, s.height).data; };
  w.fetch = url => new Promise(res => fs.readFile(path.join(root, String(url).split('?')[0]), 'utf8', (e, t) => e ? res({ ok: false, status: 404, json: () => Promise.reject(e) }) : res({ ok: true, status: 200, json: () => Promise.resolve(JSON.parse(t)) })));
  w.matchMedia = () => ({ matches: false, addEventListener() {}, addListener() {} }); w.scrollTo = () => {};
  Object.defineProperty(w.HTMLElement.prototype, 'clientWidth', { get() { return width; } });
  w.addEventListener('error', e => fail('script error: ' + (e.error && e.error.stack || e.message)));
  w.addEventListener('unhandledrejection', e => fail('unhandled rejection: ' + (e.reason && e.reason.stack || e.reason)));
} });
const w = dom.window, d = w.document;
const wait = (ms = 60) => new Promise(r => setTimeout(r, ms));
const until = async (test, what, ms = 4000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (test()) return true; await wait(20); } fail('timed out waiting for ' + what); return false; };
const flat = a => a.reduce((o, v) => o.concat(Array.isArray(v) ? flat(v) : [v]), []);

(async () => {
  await wait(150);
  const app = w.NCAA_APP; if (!app) { fail('the page did not start'); return done(0); }
  const cur = w.eval('DATA.meta.current'), L = app.store.league[cur], team = L.teams.filter(t => t.rank === 1)[0];
  const T = await (await w.fetch('data/' + cur + '/team-' + team.id + '.json')).json();
  const counts = {}; for (let i = 3; i < T.shots.length; i += 4) counts[T.shots[i]] = (counts[T.shots[i]] || 0) + 1;
  const top = Object.keys(counts).filter(k => +k >= 0).sort((a, b) => counts[b] - counts[a])[0], player = T.players[+top];
  const none = T.players.filter((p, j) => !counts[j])[0];
  const views = [['team-zones', 'team', 'zones'], ['team-shots', 'team', 'shots'], ['defense-zones', 'opp', 'zones'], ['player-zones', player.id, 'zones'], ['player-shots', player.id, 'shots']];
  if (none) views.push(['no-shots', none.id, 'zones']);
  views.push(['phone-zones', 'team', 'zones', 330], ['phone-shots', player.id, 'shots', 330]);
  let checked = 0;
  for (const [name, who, view, wide] of views) {
    width = wide || 628; log = []; app.state.team = team.id; app.state.who = who; app.state.view = view; app.state.last = null; app.show('shots');
    if (!await until(() => app.state.last && d.querySelectorAll('#sh-zones tbody tr').length === 11, name)) continue;
    const cv = d.getElementById('court');
    const nums = log.map(c => [c[0], flat(c[1]).filter(v => typeof v === 'number')]);
    const badCmd = nums.filter(c => c[1].some(v => !isFinite(v)));
    if (badCmd.length) fail(name + ': ' + badCmd.length + ' drawing commands carry NaN or Infinity, the first is ' + badCmd[0][0] + '(' + badCmd[0][1].join(', ') + ')');
    const paths = log.filter(c => /^(moveTo|lineTo|arc|rect|fillRect|strokeRect)$/.test(c[0])).length, texts = log.filter(c => c[0] === 'fillText').length;
    if (paths < 15) fail(name + ': only ' + paths + ' path commands: the court was not drawn');
    // a desk chart writes a percentage and a share of the shots in each of ten zones; a phone's leaves the share out of the two corners and the
    // rim, and out of any other zone it would run over (that depends on the typeface this machine has, so a range)
    if (view === 'zones' && (wide ? texts < 10 || texts > 17 : texts < 18 || texts > 20)) fail(name + ': ' + texts + ' labels drawn, expected ' + (wide ? '10 to 17' : '18 to 20'));
    if (!/\S/.test(d.getElementById('sh-legend').textContent)) fail(name + ': the key under the chart is empty');
    // one player's shots are drawn one by one; a whole team's as a dot for each square foot shots came from
    const arcs = log.filter(c => c[0] === 'arc').length, L0 = app.state.last;
    if (view === 'shots' && !L0.map && L0.shots.length && arcs < L0.shots.length - L0.tl.far) fail(name + ': fewer dots than shots');
    if (view === 'shots' && L0.map && L0.shots.length && arcs < new Set(L0.shots.map(s => s[0] + ',' + s[1])).size) fail(name + ': fewer dots than places shots came from');
    const px = cv.pixels(); const seen = new Set(); for (let i = 0; i < px.length; i += 4 * 97) seen.add(px[i] + ',' + px[i + 1] + ',' + px[i + 2] + ',' + px[i + 3]);
    if (seen.size < 3) fail(name + ': the picture is blank (' + seen.size + ' colors)');
    fs.writeFileSync(path.join(os.tmpdir(), 'court-' + name + '.png'), cv.toPNG());
    checked += nums.length;
    console.log(name + ': ' + cv.width + ' x ' + cv.height + ', ' + log.length + ' commands (' + paths + ' path, ' + texts + ' text), ' + app.state.last.shots.length + ' shots, ' + seen.size + ' colors sampled');
  }
  done(checked);
})().catch(e => { fail('the test itself failed: ' + (e && e.stack || e)); done(0); });

function done(checked) {
  console.log('pictures saved in ' + os.tmpdir() + ' (court-*.png)');
  if (problems.length) { console.log('PROBLEMS: ' + problems.length); process.exit(1); }
  console.log('canvas commands checked: ' + checked + ', none with NaN or Infinity');
  process.exit(0);
}
