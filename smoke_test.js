// Drives the built page the way a reader would, without a browser: node smoke_test.js docs/index.html   (needs npm ci)
// Every tab, every season, every sort, the ratings chart, a spread of teams and players, the search box, the favorite button, keyboard
// and address-bar routes. It fails (exit 1) on a script error, a rejected promise, text that reads NaN or undefined, or a link whose id is empty:
// a name marked data-team or data-pid that would open nothing. The team files are read from disk beside the page.
const { JSDOM, VirtualConsole } = require('jsdom'); const fs = require('fs'), path = require('path');
const page = process.argv[2]; if (!page) { console.log('usage: node smoke_test.js docs/index.html'); process.exit(2); }
const root = path.dirname(path.resolve(page)), html = fs.readFileSync(page, 'utf8');
const errors = []; const fail = m => { errors.push(m); console.log('ERROR:', m); };
const vc = new VirtualConsole(); vc.on('jsdomError', e => fail('jsdom: ' + (e && e.message))); vc.on('error', (...a) => fail('console.error: ' + a.join(' ').slice(0, 300)));
let fetched = 0, draws = 0;
const dom = new JSDOM(html, { runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc, url: 'https://example.test/index.html', beforeParse(w) {
  w.fetch = url => new Promise((res, rej) => { fetched++; fs.readFile(path.join(root, String(url).split('?')[0]), 'utf8', (e, t) => e ? res({ ok: false, status: 404, json: () => Promise.reject(e) }) : res({ ok: true, status: 200, json: () => Promise.resolve(JSON.parse(t)) })); });
  w.matchMedia = () => ({ matches: false, addEventListener() {}, addListener() {} }); w.scrollTo = () => {};
  // a drawing surface that accepts everything: render_test.js is the one that draws for real
  const ctx = new Proxy({}, { get: (t, k) => k in t ? t[k] : () => { draws++; }, set: (t, k, v) => { t[k] = v; return true; } });
  w.HTMLCanvasElement.prototype.getContext = () => ctx;
  w.addEventListener('error', e => fail('script error: ' + (e.error && e.error.stack || e.message)));
  w.addEventListener('unhandledrejection', e => fail('unhandled rejection: ' + (e.reason && e.reason.stack || e.reason)));
} });
process.on('unhandledRejection', e => fail('unhandled rejection: ' + (e && e.stack || e)));
const w = dom.window, d = w.document, $ = s => d.querySelector(s), $$ = s => Array.from(d.querySelectorAll(s));
const wait = (ms = 60) => new Promise(r => setTimeout(r, ms));
const until = async (test, what, ms = 4000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (test()) return true; await wait(20); } fail('timed out waiting for ' + what); return false; };
const click = el => el.dispatchEvent(new w.MouseEvent('click', { bubbles: true, cancelable: true }));
const change = (el, v) => { el.value = v; el.dispatchEvent(new w.Event('change', { bubbles: true })); };
const key = (el, k) => el.dispatchEvent(new w.KeyboardEvent('keydown', { key: k, bubbles: true, cancelable: true }));
const shown = () => $$('[role=tabpanel]').filter(s => !s.hidden).map(s => s.id.replace('view-', ''))[0];
let links = 0, emptyLinks = 0, scans = 0;
function scan(where) {
  scans++;
  const panel = $('#view-' + shown()), text = panel.textContent;
  const m = /\b(NaN|undefined|null|Infinity)\b/.exec(text); if (m) fail(where + ': the page reads "' + text.slice(Math.max(0, m.index - 40), m.index + 30).replace(/\s+/g, ' ') + '"');
  panel.querySelectorAll('[data-team],[data-pid]').forEach(el => {
    links++;
    const t = el.getAttribute('data-team'), p = el.getAttribute('data-pid'), of = el.getAttribute('data-of');
    if ((t !== null && !/^[1-9]\d*$/.test(t)) || (p !== null && (!/^[1-9]\d*$/.test(p) || !/^[1-9]\d*$/.test(of || '')))) { emptyLinks++; fail(where + ': a link with no usable id: ' + el.outerHTML.slice(0, 120)); }
    if (el.tagName === 'IMG' || el.querySelector('[data-team],[data-pid]')) fail(where + ': data-team or data-pid on a picture or a container: ' + el.outerHTML.slice(0, 120));
  });
}
const rows = sel => $$(sel + ' tbody tr').length;
// a season without shot locations has no shot profile on the Team tab and no chart on Shot Charts
const noShots = () => { const L = w.NCAA_APP.store.league[w.NCAA_APP.state.season]; return !!L && !L.shots; };
const teamReady = () => rows('#tm-sched table') > 0 && $('#tm-ptable') && (noShots() || rows('#tm-profile table') === 5);
const shotsReady = () => rows('#sh-zones table') === 11;      // ten zones and the total

(async () => {
  await wait(150);
  const app = w.NCAA_APP; if (!app) { fail('the page did not start (no NCAA_APP)'); return done(); }
  const META = w.eval('DATA.meta'), cur = META.current, L = app.store.league[cur];
  console.log('page started: ' + META.name + ', seasons ' + META.seasons.join(', ') + ', ' + L.teams.length + ' teams this season');

  // Ratings: the table, the conference menu, the name filter, both column sets, every sort both ways
  if (shown() !== 'ratings') fail('the page did not open on Ratings');
  if (rows('#rt-table') !== L.teams.length) fail('Ratings shows ' + rows('#rt-table') + ' rows for ' + L.teams.length + ' teams');
  scan('Ratings');
  const confs = Object.keys(L.confs);
  for (const c of [confs[0], confs[Math.floor(confs.length / 2)], confs[confs.length - 1]]) {
    change($('#rt-conf'), c); const want = L.teams.filter(t => String(t.conf) === c).length;
    if (rows('#rt-table') !== want) fail('conference ' + c + ' shows ' + rows('#rt-table') + ' rows, has ' + want + ' teams'); scan('Ratings, conference ' + c);
  }
  change($('#rt-conf'), '');
  $('#rt-q').value = L.teams[0].short.slice(0, 4); $('#rt-q').dispatchEvent(new w.Event('input', { bubbles: true }));
  if (!rows('#rt-table') || rows('#rt-table') >= L.teams.length) fail('the name filter did not narrow the table'); scan('Ratings, filtered');
  $('#rt-q').value = 'zzzz no such team'; $('#rt-q').dispatchEvent(new w.Event('input', { bubbles: true })); scan('Ratings, nothing matches');
  $('#rt-q').value = ''; $('#rt-q').dispatchEvent(new w.Event('input', { bubbles: true }));
  let sorts = 0;
  for (const set of ['ratings', 'factors']) {
    const radio = $('input[name=rt-cols][value=' + set + ']'); radio.checked = true; radio.dispatchEvent(new w.Event('change', { bubbles: true }));
    for (const k of $$('#rt-table .sortbtn').map(b => b.getAttribute('data-k'))) for (let i = 0; i < 2; i++) { click($('#rt-table .sortbtn[data-k="' + k + '"]')); sorts++; if (rows('#rt-table') !== L.teams.length) fail('sorting by ' + k + ' lost rows'); }
    scan('Ratings, ' + set);
  }
  // the chart: a mark for every team, the conference menu and the name box pick teams out, a logo is a link and says who it is
  const pickCols = v => { const r = $('input[name=rt-cols][value=' + v + ']'); r.checked = true; r.dispatchEvent(new w.Event('change', { bubbles: true })); };
  const marks = () => $$('#rt-chart circle.d').length + $$('#rt-chart .sc-pt').length, picked = () => $$('#rt-chart circle.d.on').length + $$('#rt-chart .sc-pt').length;
  pickCols('chart');
  if ($('#rt-chartcard').hidden || !$('#rt-tablecard').hidden) fail('Chart did not take the table’s place');
  if (marks() !== L.teams.length) fail('the chart draws ' + marks() + ' teams of ' + L.teams.length);
  if (picked() !== L.teams.filter(t => t.rank <= 25).length) fail('the chart picks out ' + picked() + ' teams, not the 25 best');
  scan('Ratings, chart');
  const inConf = L.teams.filter(t => String(t.conf) === confs[0]).length; change($('#rt-conf'), confs[0]);
  if (marks() !== L.teams.length || picked() !== inConf) fail('the chart of a conference draws ' + marks() + ' teams and picks out ' + picked() + ' of its ' + inConf);
  scan('Ratings, chart of a conference');
  $('#rt-q').value = 'zzzz no such team'; $('#rt-q').dispatchEvent(new w.Event('input', { bubbles: true }));
  if (marks() !== L.teams.length || picked() !== 0) fail('the chart with a name nobody has picks out ' + picked() + ' teams'); scan('Ratings, chart, nothing matches');
  $('#rt-q').value = ''; $('#rt-q').dispatchEvent(new w.Event('input', { bubbles: true })); change($('#rt-conf'), '');
  const mark = $('#rt-chart .sc-pt'), markTeam = mark && L.byId[mark.getAttribute('data-team')];
  if (!mark) fail('the chart has no logo to open'); else {
    mark.dispatchEvent(new w.FocusEvent('focusin', { bubbles: true }));
    if ($('#rt-tip').hidden || $('#rt-tip').textContent.indexOf(markTeam.short) < 0) fail('a team on the chart does not say who it is when it has the focus');
    mark.dispatchEvent(new w.FocusEvent('focusout', { bubbles: true })); if (!$('#rt-tip').hidden) fail('the chart’s note stays when the focus has gone');
    // as a finger does it: the first press reads the team, the second opens it
    click(mark); if (shown() !== 'ratings' || $('#rt-tip').hidden || $('#rt-tip').textContent.indexOf(markTeam.short) < 0) fail('the first press on a team on the chart did not read it');
    click(mark); if (shown() !== 'team' || app.state.team !== markTeam.id) fail('the second press on a team on the chart did not open ' + markTeam.short);
    await until(teamReady, 'the team a logo on the chart opened'); click($('#tab-ratings'));
    if (app.state.cols !== 'chart' || marks() !== L.teams.length) fail('coming back to Ratings did not bring the chart back');
  }
  pickCols('ratings');
  // the copy of the headings that stays at the top of the window has the table's headings, and sorts
  if ($$('#rt-clone .sortbtn').length !== $$('#rt-table .sortbtn').length) fail('the headings that stay have ' + $$('#rt-clone .sortbtn').length + ' buttons, the table ' + $$('#rt-table .sortbtn').length);
  click($('#rt-clone .sortbtn[data-k="off"]')); if (app.state.sort !== 'off' || !$('#rt-clone .sortbtn[data-k="off"]').classList.contains('on')) fail('the headings that stay did not sort the table');
  // the default order is by net rating, best first, and the place printed at the left is that order
  click($('#rt-table .sortbtn[data-k="net"]')); if ($('#rt-table tbody tr td').textContent !== '1') click($('#rt-table .sortbtn[data-k="net"]'));
  // teams level on net rating share a place, and the next place is skipped: 1, 2, 2, 4
  const places = $$('#rt-table tbody tr').map(tr => +tr.cells[0].textContent); if (places.some((p, i) => p !== i + 1 && !(i && p === places[i - 1]))) fail('sorted by net rating, the places are not in order');
  const tied = L.teams.filter(t => L.teams.some(u => u !== t && u.net === t.net))[0];

  // every season: the table, then a team and its shots
  let teamsOpened = 0, playersOpened = 0, seasonsOpened = 0, without = 0, befores = 0;
  for (const y of META.seasons.slice().reverse()) {
    click($('#tab-ratings')); change($('#rt-season'), String(y));
    await until(() => app.store.league[y] && rows('#rt-table') >= 300, 'the ' + y + ' league table');
    const LY = app.store.league[y]; scan('Ratings ' + y);
    const byRank = LY.teams.slice().sort((a, b) => a.rank - b.rank), n = byRank.length, recent = y >= META.seasons[Math.max(0, META.seasons.length - 2)] || y === META.seasons[0];
    seasonsOpened++;
    // five teams in the two newest seasons and the oldest, the best and the worst in the others
    for (const t of recent ? [byRank[0], byRank[n - 1], byRank[Math.floor(n / 2)], byRank[Math.floor(n / 7)], byRank[Math.floor(5 * n / 7)]] : [byRank[0], byRank[n - 1]]) {
      click($('#tab-ratings'));
      const link = $('#rt-table [data-team="' + t.id + '"]'); if (!link) { fail(y + ': no link for ' + t.short); continue; }
      click(link);
      if (shown() !== 'team') fail(y + ': clicking ' + t.short + ' did not open the Team tab');
      if (!await until(teamReady, y + ' ' + t.short + '’s page')) continue;
      teamsOpened++;
      if ($('#tm-name').textContent !== t.name) fail(y + ': the Team tab shows ' + $('#tm-name').textContent + ', not ' + t.name);
      if ($$('#tm-tiles .tile').length !== 6) fail(y + ' ' + t.short + ': ' + $$('#tm-tiles .tile').length + ' tiles');
      if (parseInt($('#tm-tiles .tile i').textContent, 10) !== t.rank) fail(y + ' ' + t.short + ': place ' + t.rank + ' on Ratings, "' + $('#tm-tiles .tile i').textContent + '" on its own page');
      const T = app.store.team[y + '/' + t.id];
      if (rows('#tm-sched table') !== T.games.length) fail(y + ' ' + t.short + ': ' + rows('#tm-sched table') + ' schedule rows for ' + T.games.length + ' games');
      // a margin bar for every game with a result or a rated opponent; a place bar for each of the eight factors
      const barred = T.games.filter(g => g.r || LY.byId[g.o]).length;
      if ($$('#tm-sched td.mbc .mb').length !== barred) fail(y + ' ' + t.short + ': ' + $$('#tm-sched td.mbc .mb').length + ' margin bars for ' + barred + ' games with a margin');
      if (t.f && $$('#tm-factors .pb').length !== 8) fail(y + ' ' + t.short + ': ' + $$('#tm-factors .pb').length + ' place bars for the eight factors');
      // the next game in the band, in the season in progress only, and naming the opponent
      const today = new Date().toLocaleDateString('en-CA', { timeZone: 'America/New_York' }), from = LY.asof > today ? LY.asof : today;
      const next = y === cur ? T.games.filter(g => !g.r && g.d >= from)[0] : null;
      if ($('#tm-next').hidden !== !next) fail(y + ' ' + t.short + ': the next game is ' + (next ? 'missing from' : 'shown in') + ' the band');
      if (next && LY.byId[next.o] && ($('#tm-next').textContent.indexOf(LY.byId[next.o].short) < 0 || !/% to win/.test($('#tm-next').textContent))) fail(y + ' ' + t.short + ': the band’s next game reads "' + $('#tm-next').textContent + '"');
      // under each figure, the season before, where the page has it
      if (META.seasons.indexOf(y - 1) >= 0) {
        const before = META.labels[String(y - 1)];
        if (await until(() => app.store.league[y - 1] && $('#tm-tiles em[data-was=net]').textContent.trim().length > 1, y + ' ' + t.short + ': the season before under the tiles')) {
          const had = !!app.store.league[y - 1].byId[t.id], said = $$('#tm-tiles em[data-was]').filter(e => e.textContent.indexOf(before + ': ') === 0).length;
          if (said !== (had ? 6 : 0)) fail(y + ' ' + t.short + ': ' + said + ' tiles give ' + before + ', and the team ' + (had ? 'was' : 'was not') + ' in Division I then');
          befores++;
        }
      } else if ($$('#tm-tiles em[data-was]').some(e => e.textContent.trim())) fail(y + ' ' + t.short + ': a tile gives a season the page does not have');
      scan(y + ' ' + t.short);
      for (const k of $$('#tm-players .sortbtn').map(b => b.getAttribute('data-pk'))) { click($('#tm-players .sortbtn[data-pk="' + k + '"]')); sorts++; }
      scan(y + ' ' + t.short + ', players sorted');
      const pl = $('#tm-ptable [data-pid]');
      if (!LY.shots) {
        // no shot locations that season: no profile, no chart button, names that are not links, and Shot Charts says why
        without++;
        if (pl) fail(y + ' ' + t.short + ': a player’s name is a link in a season with no shot charts');
        if (!$('#tm-profile-card').hidden || !$('#tm-shots').hidden) fail(y + ' ' + t.short + ': the shot profile or the Shot chart button shows in a season with no shot locations');
        click($('#tab-shots')); if ($('#sh-none').hidden || !$('#sh-stage').hidden || $('#sh-none').textContent.length < 40) fail(y + ' ' + t.short + ': Shot Charts does not say that the season has no shot locations');
        scan(y + ' ' + t.short + ', no shot charts');
      } else if (pl) {
        const pid = pl.getAttribute('data-pid'); click(pl);
        if (shown() !== 'shots') fail(y + ' ' + t.short + ': a player’s name did not open Shot Charts');
        if (await until(() => shotsReady() && String(app.state.who) === pid, 'the shot chart of player ' + pid)) { playersOpened++; scan(y + ' ' + t.short + ', a player’s shots'); }
        for (const v of ['shots', 'zones']) { const rb = $('input[name=sh-view][value=' + v + ']'); rb.checked = true; rb.dispatchEvent(new w.Event('change', { bubbles: true })); await until(shotsReady, 'the ' + v + ' view'); }
        for (const who of ['opp', 'team']) { change($('#sh-who'), who); await until(() => shotsReady() && app.state.who === who, 'shots by ' + who); scan(y + ' ' + t.short + ', shots by ' + who); }
      } else if (T.players.length) fail(y + ' ' + t.short + ': players in the file and none in the table');
    }
  }
  change($('#sh-season'), String(cur)); await until(() => shotsReady() && app.state.season === cur, 'the season in progress again');

  // two teams level on net rating have the same place on Ratings and on their own pages
  if (tied) { app.state.team = tied.id; app.show('team'); await until(teamReady, 'a team level with another'); if (parseInt($('#tm-tiles .tile i').textContent, 10) !== tied.rank) fail(tied.short + ' is level with another team: place ' + tied.rank + ' on Ratings, "' + $('#tm-tiles .tile i').textContent + '" on its page'); }

  // Back returns to where the reader was: Ratings, a team, a player's chart, then back twice
  click($('#tab-ratings')); const bt = $('#rt-table [data-team]'); click(bt); await until(teamReady, 'a team before going back');
  const bp = $('#tm-ptable [data-pid]');
  if (bp) {
    click(bp); await until(() => shown() === 'shots' && shotsReady(), 'a player before going back');
    w.history.back(); if (await until(() => shown() === 'team' && String(app.state.team) === bt.getAttribute('data-team'), 'Back to return to the team')) await until(teamReady, 'the team after Back');
    w.history.back(); await until(() => shown() === 'ratings', 'Back to return to Ratings');
  }

  // a team with nothing in its file yet must still give a page: empty every list of one team and open it
  const some = L.teams[3], file = await (await w.fetch('data/' + cur + '/team-' + some.id + '.json')).json();
  app.store.team[cur + '/' + some.id] = { id: some.id, season: cur, games: [], opps: {}, players: [], shots: [], against: [] };
  app.state.team = some.id; app.show('team'); await until(() => $('#tm-sched table') && $('#tm-ptable'), 'a team with an empty file'); scan('a team with no games');
  app.state.who = 'team'; app.show('shots'); await until(shotsReady, 'the shot chart of a team with no shots'); scan('a team with no shots');
  // a coming game against a side not yet decided (ESPN's id for it is below zero), and one against a team from another division
  app.store.team[cur + '/' + some.id] = { id: some.id, season: cur, games: [{ d: '2099-03-20', o: -2, s: 'N', n: 'A bracket' }, { d: '2099-03-21', o: 987654, s: 'H' }], opps: { '-2': { short: 'To be decided', abbr: 'TBD' }, '987654': { short: 'Elsewhere', abbr: 'ELS' } }, players: [], shots: [], against: [] };
  app.show('team'); await until(() => rows('#tm-sched table') === 2, 'a schedule with an undecided opponent'); scan('an undecided opponent');
  if (!/To be decided/.test($('#tm-sched').textContent) || /Team -2/.test($('#tm-sched').textContent)) fail('an undecided opponent is not named "To be decided"');
  app.store.team[cur + '/' + some.id] = file;

  // the search box, the favorite button, the keyboard, the address bar
  const target = L.teams[10]; $('#mast-q').value = target.short; $('#mast-q').dispatchEvent(new w.Event('change', { bubbles: true }));
  await until(() => shown() === 'team' && $('#tm-name').textContent === target.name && teamReady(), 'the search box to open ' + target.short);
  click($('#tm-fav')); if (w.localStorage.getItem('ncaa-fav') !== String(target.id)) fail('the favorite button did not store the team');
  // a name nobody has: the box says so and nothing moves; part of a name, typed with a straight apostrophe or without capitals, finds a team
  $('#mast-q').value = 'zzzz no such team'; $('#mast-q').dispatchEvent(new w.Event('change', { bubbles: true }));
  if (!$('.mast-search').classList.contains('miss') || $('#tm-name').textContent !== target.name) fail('a name that matches no team was not refused');
  const part = L.teams.filter(t => /\s/.test(t.short) && L.teams.filter(u => u.short.toLowerCase().indexOf(t.short.split(' ').pop().toLowerCase()) >= 0).length === 1)[0];
  if (part) { $('#mast-q').value = part.short.split(' ').pop().toLowerCase(); $('#mast-q').dispatchEvent(new w.Event('change', { bubbles: true })); await until(() => $('#tm-name').textContent === part.name && teamReady(), 'the search box to find ' + part.short + ' by the last word of its name'); }
  $('#mast-q').value = target.short; $('#mast-q').dispatchEvent(new w.Event('change', { bubbles: true })); await until(() => $('#tm-name').textContent === target.name && teamReady(), 'the search box again');
  click($('#tab-ratings')); if ($$('#rt-table tr.fav').length !== 1) fail('the favorite team’s row is not marked');
  pickCols('chart'); if ($$('#rt-chart .sc-pt.fav').length !== 1 || $('#rt-chart .sc-pt.fav').getAttribute('data-team') !== String(target.id)) fail('the favorite team is not ringed on the chart'); pickCols('ratings');
  const first = $('#rt-table [data-team]'), firstId = first.getAttribute('data-team'); key(first, 'Enter');
  await until(() => shown() === 'team' && String(app.state.team) === firstId && teamReady(), 'Enter on a team’s name');
  click($('#tm-fav')); click($('#tm-fav')); click($('#tm-fav')); if (w.localStorage.getItem('ncaa-fav') !== firstId) fail('the favorite button did not toggle');
  const pl = $('#tm-ptable [data-pid]'); if (pl) { key(pl, ' '); await until(() => shown() === 'shots' && String(app.state.who) === pl.getAttribute('data-pid') && shotsReady(), 'Space on a player’s name'); }
  click($('#tm-shots')); click($('#tab-team')); await until(teamReady, 'the Team tab again'); click($('#tm-shots')); await until(() => shown() === 'shots' && app.state.who === 'team' && shotsReady(), 'the Shot chart button');
  const old = META.seasons[0];
  for (const [hash, test, what] of [['#team?t=' + target.id + '&s=' + old, () => shown() === 'team' && app.state.season === old && $('#tm-name').textContent.length > 1 && teamReady(), 'a team in an earlier season by address'],
                                    ['#shots?t=' + target.id + '&p=opp&v=shots', () => shown() === 'shots' && app.state.who === 'opp' && app.state.view === 'shots' && shotsReady(), 'a defense chart by address'],
                                    ['#ratings?c=' + confs[0] + '&v=factors', () => shown() === 'ratings' && app.state.cols === 'factors' && rows('#rt-table') > 0 && rows('#rt-table') < 40, 'a conference by address'],
                                    ['#ratings?v=chart', () => shown() === 'ratings' && app.state.cols === 'chart' && !$('#rt-chartcard').hidden && $$('#rt-chart circle.d').length > 300, 'the chart by address'],
                                    ['#team?t=999999999', () => shown() === 'team' && teamReady() && !$('#tm-swap').hidden && $('#tm-swap').textContent.length > 20, 'a team that does not exist by address, with a note saying so'],
                                    ['#shots?t=' + target.id + '&p=1', () => shown() === 'shots' && app.state.who === 'team' && shotsReady(), 'a player that does not exist by address'],
                                    ['#about', () => shown() === 'about' && $('#about-body').textContent.length > 800, 'About by address']]) {
    w.location.hash = hash; await wait(30); if (await until(test, what)) scan(what);
  }
  if (!/How well they predict/.test($('#about-body').textContent)) console.log('note: About says nothing about how the ratings predict (static/ratingtest.json was not there at build time)');
  console.log('seasons: ' + seasonsOpened + ' (' + without + ' team pages in seasons without shot charts) | tabs and states read: ' + scans + ' | teams opened: ' + teamsOpened + ' | players opened: ' + playersOpened + ' | team pages with the season before: ' + befores + ' | sorts: ' + sorts + ' | files fetched: ' + fetched + ' | drawing calls: ' + draws);
  if (!draws) fail('the shot chart never drew');
  if (teamsOpened < 2 * seasonsOpened || seasonsOpened !== META.seasons.length) fail('only ' + teamsOpened + ' team pages opened in ' + seasonsOpened + ' of ' + META.seasons.length + ' seasons');
  if (META.seasons.some(y => !META.has[String(y)].shots) && !without) fail('no season without shot charts was opened');
  done();
})().catch(e => { fail('the test itself failed: ' + (e && e.stack || e)); done(); });

function done() {
  console.log('links by team or player id: ' + links + ', without a usable id: ' + emptyLinks);
  console.log('\nERRORS: ' + errors.length);
  process.exit(errors.length ? 1 : 0);
}
