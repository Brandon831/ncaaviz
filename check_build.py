#!/usr/bin/env python3
"""
Is the built page whole?  python check_build.py docs/index.html

Reads the page and every file beside it in data/ and fails (exit 1) on anything that would put a wrong or empty page in front of a
reader: a marker the build did not fill, a script that does not parse, a team with no file, a record that does not add up, a game one
team has and its opponent does not, a shot off the court, ratings that are not centered. Things worth knowing that do not block a
publish are printed as notes. It needs nothing but the built files (and node, for the syntax check).
"""
import json, os, re, shutil, subprocess, sys, tempfile

PROBLEMS, NOTES = [], []
def bad(msg): PROBLEMS.append(msg)
def note(msg): NOTES.append(msg)


def load_page(path):
    with open(path, encoding='utf-8') as f: html = f.read()
    if '/*DATA*/' in html: bad('the /*DATA*/ marker is still in the page: template.html is newer than the build that filled it')
    m = re.search(r'<script>const DATA = (.*?);</script>', html, re.S)
    if not m: bad('no data block in the page'); return html, None
    try: return html, json.loads(m.group(1).replace('<\\/', '</'))
    except Exception as e: bad(f'the data block does not parse: {e}'); return html, None


def check_scripts(html):
    node = shutil.which('node')
    if not node: note('node is not installed, so the scripts were not checked for syntax'); return
    for i, m in enumerate(re.finditer(r'<script>(.*?)</script>', html, re.S)):
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f: f.write(m.group(1)); name = f.name
        r = subprocess.run([node, '--check', name], capture_output=True, text=True); os.remove(name)
        if r.returncode: bad(f'script {i + 1} does not parse: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "syntax error"}')


def finite(v): return isinstance(v, (int, float)) and v == v and abs(v) != float('inf')


def check_league(y, L):
    T = L.get('teams', [])
    if not 300 <= len(T) <= 400: bad(f'{y}: {len(T)} Division I teams (expected 300 to 400)')
    ids = [t['id'] for t in T]
    if len(set(ids)) != len(ids): bad(f'{y}: a team appears twice in the league table')
    m = L.get('model', {})
    for k, lo, hi in (('avg', 90, 120), ('home', 0, 6), ('pace', 60, 80), ('sigma', 8, 15)):
        if not finite(m.get(k)) or not lo <= m[k] <= hi: bad(f'{y}: model {k} is {m.get(k)} (expected {lo} to {hi})')
    for t in T:
        if not (t.get('short') and t.get('name') and t.get('abbr')): bad(f'{y}: team {t["id"]} has no name')
        if str(t.get('conf')) not in L['confs']: bad(f'{y}: {t.get("short")} is in conference {t.get("conf")}, which the table does not list')
        for k in ('off', 'def', 'pace'):
            if not finite(t.get(k)): bad(f'{y}: {t.get("short")} has no {k} rating')
        if not finite(t.get('sos')) and (t.get('n', 0) > 0 or t.get('sos') is not None): bad(f'{y}: {t.get("short")} has played {t.get("n")} rated games and has no schedule strength')
        if abs(t.get('off', 0) + t.get('def', 0)) > 60: bad(f'{y}: {t.get("short")} has a net rating of {t["off"] + t["def"]:.1f}')
        f = t.get('f')
        if t.get('n', 0) >= 5 and not (isinstance(f, list) and len(f) == 8 and all(finite(v) and 0 <= v <= 100 for v in f)): bad(f'{y}: {t.get("short")} has no four factors')
    if T:
        for k in ('off', 'def'):
            mean = sum(t[k] for t in T) / len(T)
            if abs(mean) > 0.05: bad(f'{y}: the {k} ratings average {mean:.3f}, not zero')
    if L.get('rated', 0) > L.get('games', 0): bad(f'{y}: more rated games than games')
    if not L.get('asof'): bad(f'{y}: no date of the latest result')
    sizes = {}
    for t in T: sizes[str(t['conf'])] = sizes.get(str(t['conf']), 0) + 1
    for c, v in L['confs'].items():
        if v.get('unnamed'): note(f'{y}: the source has not named conference {c} yet')
        if sizes.get(c, 0) < 2 and not v.get('none'): note(f'{y}: {v.get("short")} has {sizes.get(c, 0)} team')
    for c in L.get('grid', []):
        if len(c) != 6 or not (0 <= c[0] <= 50 and -6 <= c[1] <= 89) or c[3] > c[2] or c[5] > c[4]: bad(f'{y}: a cell of the league shot grid is wrong: {c}'); break
    if not L.get('shots') and L.get('grid'): bad(f'{y}: a season marked as having no shot locations has a shot grid')
    if L.get('shots') and not L.get('grid'): bad(f'{y}: a season marked as having shot locations has no shot grid')
    if not finite(L.get('boxed')) or L['boxed'] < 0.9: bad(f'{y}: box scores for only {L.get("boxed", 0):.0%} of the games between two Division I teams: too few to rate the season on')


def check_teams(y, L, folder):
    by_id = {t['id']: t for t in L['teams']}
    want = {f'team-{i}.json' for i in by_id}; have = {f for f in os.listdir(folder) if f.startswith('team-')}
    for f in sorted(want - have)[:5]: bad(f'{y}: {f} is missing')
    for f in sorted(have - want)[:5]: bad(f'{y}: {f} belongs to no team in the league table')
    files = {}
    for i in by_id:
        p = os.path.join(folder, f'team-{i}.json')
        if not os.path.exists(p): continue
        try:
            with open(p, encoding='utf-8') as f: files[i] = json.load(f)
        except Exception as e: bad(f'{y}: team-{i}.json does not parse: {e}')
    made = fgm = shots = pts_players = pts_games = low = 0
    results = {}
    for i, T in files.items():
        t = by_id[i]; name = t['short']
        g = T.get('games', [])
        if [x['d'] for x in g] != sorted(x['d'] for x in g): bad(f'{y}: {name}: the games are out of order')
        w = sum(1 for x in g if 'r' in x and x['r'][0] > x['r'][1]); l = sum(1 for x in g if 'r' in x and x['r'][0] < x['r'][1])
        cw = sum(1 for x in g if 'r' in x and x.get('c') and x['r'][0] > x['r'][1]); cl = sum(1 for x in g if 'r' in x and x.get('c') and x['r'][0] < x['r'][1])
        if (w, l, cw, cl) != (t['w'], t['l'], t['cw'], t['cl']): bad(f'{y}: {name}: the table says {t["w"]}-{t["l"]} ({t["cw"]}-{t["cl"]}), its games say {w}-{l} ({cw}-{cl})')
        for x in g:
            if x.get('s') not in ('H', 'A', 'N'): bad(f'{y}: {name}: a game has no site')
            if x['o'] not in by_id and str(x['o']) not in T.get('opps', {}): bad(f'{y}: {name}: opponent {x["o"]} has no name')
            if 'r' in x: results[(i, x['o'], x['d'], x['r'][0], x['r'][1], x['s'])] = 1; pts_games += x['r'][0]
        P = T.get('players', [])
        for p in P:
            if p['gp'] < 1 or p['min'] < 1 or p['fgm'] > p['fga'] or p['fg3m'] > p['fg3a'] or p['ftm'] > p['fta'] or p['fg3a'] > p['fga'] or min(p[k] for k in ('pts', 'oreb', 'dreb', 'ast', 'stl', 'blk', 'tov', 'pf')) < 0:
                bad(f'{y}: {name}: {p["name"]} has a box score line that cannot be'); break
        if bool(L.get('shots')) != ('shots' in T and 'against' in T): bad(f'{y}: {name}: the file and the league table disagree on whether the season has shot locations')
        s = T.get('shots', []); a = T.get('against', [])
        if len(s) % 4 or len(a) % 3: bad(f'{y}: {name}: the shot lists are cut short')
        for j in range(0, len(s) - 3, 4):
            if not (0 <= s[j] <= 50 and -6 <= s[j + 1] <= 89 and 0 <= s[j + 2] <= 3 and -1 <= s[j + 3] < len(P)): bad(f'{y}: {name}: a shot is off the court or belongs to no player: {s[j:j + 4]}'); break
        for j in range(0, len(a) - 2, 3):
            if not (0 <= a[j] <= 50 and -6 <= a[j + 1] <= 89 and 0 <= a[j + 2] <= 3): bad(f'{y}: {name}: an opponent’s shot is off the court: {a[j:j + 3]}'); break
        m = sum(1 for j in range(2, len(s), 4) if s[j] & 1); f = sum(p['fgm'] for p in P)
        made += m; fgm += f; shots += len(s) // 4; pts_players += sum(p['pts'] for p in P)
        if f >= 50 and m < 0.9 * f: low += 1
    # Conference games are played inside a conference. A team most of whose conference games are against teams filed elsewhere is
    # filed under the wrong conference: the source gives older seasons' teams the conference they are in today.
    astray = []
    for i, T in files.items():
        cg = [x for x in T.get('games', []) if x.get('c') and x['o'] in by_id]
        if len(cg) >= 4 and sum(1 for x in cg if by_id[x['o']]['conf'] == by_id[i]['conf']) < 0.75 * len(cg): astray.append(by_id[i]['short'])
    if len(astray) > 3: bad(f'{y}: {len(astray)} teams play their conference games against teams of other conferences ({", ".join(astray[:5])}...): the conferences are not this season\u2019s own')
    elif astray: note(f'{y}: conference games mostly against other conferences: {", ".join(astray)}')
    # every result between two Division I teams is in both teams' files, the same game seen from each side
    flip = {'H': 'A', 'A': 'H', 'N': 'N'}; missing = 0
    for (a, b, d, pf, pa, s) in results:
        if b in by_id and b in files and (b, a, d, pa, pf, flip[s]) not in results: missing += 1
    if missing: bad(f'{y}: {missing} results are in one team’s file and not in its opponent’s')
    if L.get('shots'):
        if fgm and not 0.97 <= made / fgm <= 1.03: bad(f'{y}: the shot lists hold {made} makes and the box scores {fgm} ({made / fgm:.1%}): the shots have come apart from the box scores')
        grid = sum(c[2] + c[4] for c in L.get('grid', []))
        if grid != shots: bad(f'{y}: the league shot grid holds {grid} shots and the team files {shots}')
        if low: note(f'{y}: {low} team{"s" if low != 1 else ""} with under 90% of their makes located')
    # players' points against final scores: equal where every game has its players' lines, and short by the missing share where not
    if pts_games:
        share = pts_players / pts_games; want = L.get('pboxed', 1)
        if abs(share - want) > (0.01 if want >= 0.995 else 0.03): bad(f'{y}: players’ points are {share:.1%} of the final scores, where the players’ lines cover {want:.1%} of the games')
    return len(files), shots


def main():
    if len(sys.argv) != 2: sys.exit('usage: python check_build.py docs/index.html')
    page = sys.argv[1]; html, D = load_page(page)
    check_scripts(html)
    if not re.search(r'/\*MODEL-START\*/.*?/\*MODEL-END\*/', html, re.S): bad('the MODEL block is not in the page (check_ratings.py reads it)')
    summary = []
    if D:
        meta = D.get('meta', {}); seasons = meta.get('seasons', [])
        if not seasons or meta.get('current') not in seasons: bad('the page lists no seasons, or not the one in progress')
        for n in meta.get('notes') or []: note(n)
        if not meta.get('test'): note('static/ratingtest.json was not there, so the About tab says nothing about how the ratings predict')
        data = os.path.join(os.path.dirname(os.path.abspath(page)), 'data')
        for y in seasons:
            p = os.path.join(data, str(y), 'league.json')
            if not os.path.exists(p): bad(f'{y}: league.json is missing'); continue
            with open(p, encoding='utf-8') as f: L = json.load(f)
            if y == meta.get('current') and L != D.get('league'): bad(f'{y}: the league table inside the page is not the one in league.json')
            if (meta.get('has') or {}).get(str(y), {}).get('shots') != L.get('shots'): bad(f'{y}: the page’s list of seasons and league.json disagree on whether the season has shot locations')
            lab = meta.get('labels', {}).get(str(y), str(y))
            check_league(lab, L)
            n, shots = check_teams(lab, L, os.path.join(data, str(y)))
            summary.append(f'{meta["labels"][str(y)]}: {len(L["teams"])} teams, {n} files, {L["games"]} games, ' + (f'{shots} shots' if L.get('shots') else 'no shot locations'))
    print(f'{page}: {os.path.getsize(page) / 1e6:.2f} MB, {len(summary)} seasons'); [print('  ' + x) for x in summary]
    for n in NOTES: print('note:', n)
    if PROBLEMS:
        print('PROBLEMS:'); [print(' -', p) for p in PROBLEMS[:40]]
        if len(PROBLEMS) > 40: print(f'   and {len(PROBLEMS) - 40} more')
        sys.exit(1)
    print('OK')


if __name__ == '__main__':
    main()
