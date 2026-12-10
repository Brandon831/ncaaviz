#!/usr/bin/env python3
"""
Does the page do the same arithmetic as the build?  python check_ratings.py docs/index.html

The page works out an upcoming game's margin and chance to win itself (MODEL.predict, between the MODEL-START and MODEL-END marks in
template.html); ratings.py does the same for the tests. This runs both on the same matchups, from the numbers in the built files, and
fails if they differ. It also checks three things the page takes on trust from those files: that the settings in them are the ones
ratings.py has now, that every square of the league's shot grid falls in one of the page's zones, and that each team's schedule
strength can be worked out again from its own file of games. Needs node.
"""
import json, math, os, re, shutil, subprocess, sys, tempfile
import ratings

def main():
    if len(sys.argv) != 2: sys.exit('usage: python check_ratings.py docs/index.html')
    page = sys.argv[1]
    with open(page, encoding='utf-8') as f: html = f.read()
    m = re.search(r'/\*MODEL-START\*/(.*?)/\*MODEL-END\*/', html, re.S)
    d = re.search(r'<script>const DATA = (.*?);</script>', html, re.S)
    if not m or not d: sys.exit('PROBLEM: the page has no MODEL block or no data block')
    D = json.loads(d.group(1).replace('<\\/', '</')); meta = D['meta']
    data = os.path.join(os.path.dirname(os.path.abspath(page)), 'data')
    node = shutil.which('node')
    if not node: sys.exit('PROBLEM: node is not installed')
    problems = []; checked = 0
    for y in meta['seasons']:
        with open(os.path.join(data, str(y), 'league.json'), encoding='utf-8') as f: L = json.load(f)
        lab = meta['labels'][str(y)]; mod = L['model']; T = L['teams']
        if (mod['sigma'], mod['lambda'], mod['carry']) != (ratings.SIGMA, ratings.LAMBDA, ratings.CARRY):
            problems.append(f'{lab}: built with sigma {mod["sigma"]}, lambda {mod["lambda"]}, carry {mod["carry"]}; ratings.py now has {ratings.SIGMA}, {ratings.LAMBDA}, {ratings.CARRY}')
        # 60 matchups spread over the table, home, away and neutral in turn; two of them against a team the ratings do not know
        n = len(T); pairs = [(T[(7 * i) % n], T[(13 * i + 5) % n], 'HAN'[i % 3]) for i in range(60)]
        js = m.group(1) + '\nvar L = ' + json.dumps({'model': mod, 'teams': T, 'grid': L['grid']}) + ';\nvar by = {}; L.teams.forEach(function(t){ by[t.id] = t; });\n' + \
            'var out = ' + json.dumps([[a['id'], b['id'], s] for a, b, s in pairs]) + '.map(function(p){ var r = MODEL.predict(L.model, by[p[0]], by[p[1]], p[2]); return [r.margin, r.win, r.poss]; });\n' + \
            'var none = MODEL.predict(L.model, by[' + str(T[0]['id']) + '], null, "H");\n' + \
            'var z = MODEL.ZONES.map(function(){ return 0; }), stray = 0; L.grid.forEach(function(c){ var a = MODEL.zone(c[0], c[1], 0), b = MODEL.zone(c[0], c[1], 2); if (!MODEL.ZONES[a] || MODEL.ZONES[a].three || !MODEL.ZONES[b] || !MODEL.ZONES[b].three) stray++; else { z[a] += c[2]; z[b] += c[4]; } });\n' + \
            'console.log(JSON.stringify({out: out, none: [none.margin, none.win, none.poss], z: z, stray: stray, zones: MODEL.ZONES.length}));\n'
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f: f.write(js); name = f.name
        r = subprocess.run([node, name], capture_output=True, text=True); os.remove(name)
        if r.returncode: sys.exit(f'PROBLEM: the page’s MODEL block does not run: {r.stderr.strip()[-400:]}')
        res = json.loads(r.stdout)
        R = {'avg': mod['avg'], 'home': mod['home'], 'pace': mod['pace'], 'teams': {t['id']: {'off': t['off'], 'def': t['def'], 'pace': t['pace']} for t in T}}
        for (a, b, s), got in zip(pairs, res['out']):
            if s == 'A': mg, p, poss = ratings.predict(R, b['id'], a['id']); mg, p = -mg, 1 - p      # a on the road is b at home
            else: mg, p, poss = ratings.predict(R, a['id'], b['id'], neutral=(s == 'N'))
            checked += 1
            if abs(mg - got[0]) > 1e-6 or abs(p - got[1]) > 1e-6 or abs(poss - got[2]) > 1e-6:
                problems.append(f'{lab}: {a["short"]} {"at" if s == "A" else "vs"} {b["short"]}{" (neutral)" if s == "N" else ""}: the page says {got[0]:.4f} points, {got[1]:.5f}; ratings.py says {mg:.4f}, {p:.5f}')
        mg, p, poss = ratings.predict(R, T[0]['id'], -1)
        if abs(mg - res['none'][0]) > 1e-6 or abs(p - res['none'][1]) > 1e-6: problems.append(f'{lab}: against a team with no rating the page says {res["none"][0]:.4f} points, ratings.py {mg:.4f}')
        if res['stray']: problems.append(f'{lab}: {res["stray"]} squares of the shot grid fall in no zone')
        if sum(res['z']) != sum(c[2] + c[4] for c in L['grid']): problems.append(f'{lab}: the zones hold {sum(res["z"])} shots and the grid {sum(c[2] + c[4] for c in L["grid"])}')
        # schedule strength again, from each team's own games: the average net rating of the Division I opponents it has played
        net = {t['id']: t['off'] + t['def'] for t in T}; off = 0; worst = (0, '')
        for t in T:
            with open(os.path.join(data, str(y), f'team-{t["id"]}.json'), encoding='utf-8') as f: g = json.load(f)['games']
            opp = [net[x['o']] for x in g if 'r' in x and x['o'] in net and not x.get('x')]      # x marks a game with no box score, which the ratings do not have
            if not opp: continue
            diff = abs(sum(opp) / len(opp) - t['sos'])
            if diff > worst[0]: worst = (diff, t['short'])
            if diff > 0.02: off += 1
        if off: problems.append(f'{lab}: schedule strength cannot be reproduced from the team files for {off} teams (worst: {worst[1]}, off by {worst[0]:.2f})')
        print(f'{lab}: {len(pairs) + 1} matchups agree to 1e-6; ' + (f'shots by zone {res["z"]}; ' if L.get('shots') else '') + f'schedule strength reproduced (largest gap {worst[0]:.3f})' if not problems else f'{lab}: checked')
    if problems:
        print('PROBLEMS:'); [print(' -', p) for p in problems[:30]]; sys.exit(1)
    print(f'OK: the page’s arithmetic and ratings.py agree on {checked} matchups')

if __name__ == '__main__':
    main()
