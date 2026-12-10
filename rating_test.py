"""
How well do the ratings predict games they have not seen?  python rating_test.py [--raw raw] [--seasons 2024 2025 2026] [--write]

For each season and each of six dates (Nov 1, Nov 15, Dec 1, Jan 1, Feb 1, Mar 1) the ratings are fitted on the games before the
date and asked for the margin of every game between two Division I teams from that date to the next one (to the end of March for
the last), so no game is asked about twice. On November 1 no game has been played: that window tests the starting point alone.
Each season starts from the season before, fitted with the same settings, exactly as the build chains them.

The table compares the settings in ratings.py with others near them: the pull toward the starting point (LAMBDA), the share of
last season's rating a team starts from (CARRY) and the pull on the home edge (LAMBDA_HOME). It also has two simpler ways to rate
a team: its raw points per 100 possessions for and against, with no allowance for the schedule, and no rating at all (the home
team by the average home edge). Then, for each alternative, in how many seasons it beat the settings in use: a difference that
shows in every season is worth acting on, one that shows on average and in half the seasons is not.

It prints, it changes nothing: the constants at the top of ratings.py are set by hand from what this shows. With no --seasons it
runs every finished season the ratings can be fitted on (source_espn's `rated_from`; a few minutes); it needs only the schedules and box scores, which it
downloads if they are not in raw/. Rerun it before changing a constant, at most once a season, and with --write, which saves the
result for the settings in use to static/ratingtest.json for the About tab to quote.
"""
import argparse, datetime, json, math, os
import numpy as np, pandas as pd
import source_espn as src, ratings

CUTS = [('Nov 1', '-11-01', -1), ('Nov 15', '-11-15', -1), ('Dec 1', '-12-01', -1), ('Jan 1', '-01-01', 0), ('Feb 1', '-02-01', 0), ('Mar 1', '-03-01', 0), ('end', '-04-01', 0)]


def raw_fit(rows):
    """No allowance for the schedule: each team's own points per 100 possessions, for and against, about the average. With no games
    yet (a date before a season's first game) it knows nothing: every team average, no home edge."""
    if not len(rows): return {'avg': 0.0, 'home': 0.0, 'pace': 68.0, 'teams': {}}
    avg = (rows.pts.sum() / rows.poss.sum()) * 100
    f = rows.groupby('team').agg(pts=('pts', 'sum'), poss=('poss', 'sum')); a = rows.groupby('opp').agg(pts=('pts', 'sum'), poss=('poss', 'sum'))
    g = rows.drop_duplicates('game_id'); pace = pd.concat([g[['team', 'pace']], g[['opp', 'pace']].rename(columns={'opp': 'team'})]).groupby('team').pace.mean()
    home = rows[rows['loc'] != 0]; h = (home.eff * home['loc']).mean() if len(home) else 0.0      # half the home side's lead over the road side: the edge each way
    return {'avg': avg, 'home': h, 'pace': g.pace.mean(), 'teams': {t: {'off': 100 * f.pts[t] / f.poss[t] - avg, 'def': avg - 100 * a.pts[t] / a.poss[t], 'pace': (pace[t] - g.pace.mean()) / 2, 'n': 0} for t in f.index if t in a.index}}


def score(R, test):
    g = test[test['loc'] >= 0].drop_duplicates('game_id')     # the home side's row, or either row of a neutral game
    opp = test.set_index(['game_id', 'team']).pts
    err, right, ll = [], [], []
    for gid, a, b, loc, pts in zip(g.game_id, g.team, g.opp, g['loc'], g.pts):
        m, p, _ = ratings.predict(R, a, b, neutral=(loc == 0)); actual = pts - opp[(gid, b)]
        # a margin of exactly nothing (a method that knows nothing yet) picks no winner: half right
        err.append(actual - m); right.append(0.5 if m == 0 else float((m > 0) == (actual > 0))); p = min(max(p, 1e-6), 1 - 1e-6); ll.append(-math.log(p if actual > 0 else 1 - p))
    e = np.array(err)
    return {'n': len(e), 'mae': float(np.abs(e).mean()), 'sq': float((e ** 2).mean()), 'acc': float(np.mean(right)), 'll': float(np.mean(ll))}


def run(rows, seasons, kind, lam=None, carry=None, lam_home=None):
    """{season: {date: score}} for one way of rating. kind is 'fit' (the ratings, with these settings), 'raw' or 'home'."""
    R = ratings.fit(rows[seasons[0] - 1], lam=lam, prior=None) if kind == 'fit' else None
    per = {}
    for y in seasons:
        by = {}; teams = set(rows[y].team)
        for (label, md, dy), (_, md1, dy1) in zip(CUTS[:-1], CUTS[1:]):
            d0 = f'{y + dy}{md}'; d1 = f'{y + dy1}{md1}'
            train = rows[y][rows[y].date < d0]; test = rows[y][(rows[y].date >= d0) & (rows[y].date < d1)]
            if not len(test): continue
            if kind == 'home': M = {'avg': 0.0, 'home': raw_fit(train)['home'], 'pace': raw_fit(train)['pace'], 'teams': {}}
            elif kind == 'raw': M = raw_fit(train)
            else: M = ratings.fit(train, lam=lam, prior=R, carry=carry, lam_home=lam_home, teams=teams)
            by[label] = score(M, test) | {'home': M['home']}
        per[y] = by
        if kind == 'fit': R = ratings.fit(rows[y], lam=lam, prior=R, carry=carry, lam_home=lam_home, teams=teams)
    return per


def total(cells):
    n = sum(c['n'] for c in cells)
    return {'n': n, 'mae': sum(c['mae'] * c['n'] for c in cells) / n, 'sd': math.sqrt(sum(c['sq'] * c['n'] for c in cells) / n),
            'acc': sum(c['acc'] * c['n'] for c in cells) / n, 'll': sum(c['ll'] * c['n'] for c in cells) / n}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--raw', default='raw'); ap.add_argument('--league', default='mbb'); ap.add_argument('--seasons', type=int, nargs='*')
    ap.add_argument('--write', action='store_true', help='also save the result for the settings ratings.py uses to static/ratingtest.json, which the About tab quotes')
    a = ap.parse_args(); L = src.LEAGUES[a.league]
    if not a.seasons:
        import ncaa_build
        a.seasons = list(range(L['rated_from'] + 1, ncaa_build.CURRENT))      # every finished season the ratings can be fitted on that has one before it to start from
    seasons = sorted(a.seasons)
    if seasons != list(range(seasons[0], seasons[-1] + 1)): raise SystemExit('the seasons have to follow one another: each starts from the one before')
    rows = {y: ratings.game_rows(src.load_season(a.raw, a.league, y, shots=False), L) for y in range(seasons[0] - 1, seasons[-1] + 1)}
    LAM, CARRY, HOME = ratings.LAMBDA, ratings.CARRY, ratings.LAMBDA_HOME
    configs = [('home edge only', 'home', None, None, None), ('raw, no schedule', 'raw', None, None, None), (f'in use: lambda {LAM:g}, carry {CARRY:g}', 'fit', LAM, CARRY, HOME)]
    configs += [(f'lambda {lam:g}, carry {c:g}', 'fit', lam, c, HOME) for c in (0, 0.5, 0.8, 1.0) for lam in (150, 300, 450) if (lam, c) != (LAM, CARRY)]
    configs += [(f'in use, home pull {h:g}', 'fit', LAM, CARRY, h) for h in (0, 600000) if h != HOME]
    dates = [c[0] for c in CUTS[:-1]]; out = []
    for name, kind, lam, carry, lam_home in configs:
        per = run(rows, seasons, kind, lam, carry, lam_home)
        allc = total([c for by in per.values() for c in by.values()])
        byd = {d: total([by[d] for by in per.values() if d in by]) for d in dates if any(d in by for by in per.values())}
        bys = {y: total(list(by.values())) for y, by in per.items() if by}
        out.append({'name': name, 'all': allc, 'dates': byd, 'seasons': bys, 'home': {d: float(np.mean([by[d]['home'] for by in per.values() if d in by])) for d in byd}})
        print(f'{name:<32} miss {allc["mae"]:.2f}, right {allc["acc"]:.1%}, log loss {allc["ll"]:.3f}, spread {allc["sd"]:.1f} | ' + ' | '.join(f'{d}: {r["mae"]:.2f} {r["acc"]:.1%}' for d, r in byd.items()), flush=True)
    now = out[2]
    print(f'\ngames predicted: {now["all"]["n"]} over {len(seasons)} seasons, {seasons[0] - 1}-{str(seasons[0])[2:]} to {seasons[-1] - 1}-{str(seasons[-1])[2:]} (each date: the games from it to the next date)')
    print('the home edge fitted at each date, per 100 possessions each way: ' + ', '.join(f'{d} {h:.2f}' for d, h in now['home'].items()))
    print(f'\nagainst the settings in use (miss {now["all"]["mae"]:.3f}), season by season:')
    for o in out:
        if o is now: continue
        d = [now['seasons'][y]['mae'] - o['seasons'][y]['mae'] for y in seasons if y in o['seasons'] and y in now['seasons']]
        print(f'  {o["name"]:<32} better in {sum(1 for x in d if x > 0):>2} of {len(d)} seasons, by {np.mean(d):+.3f} points on average (from {min(d):+.3f} to {max(d):+.3f})')
    print(f'\nratings.py: LAMBDA {LAM:g}, CARRY {CARRY:g}, LAMBDA_HOME {HOME:g}; the spread of the misses is {now["all"]["sd"]:.1f} and SIGMA is {ratings.SIGMA}')
    if a.write:
        pick = lambda o: {'miss': round(o['all']['mae'], 2), 'right': round(100 * o['all']['acc'], 1), 'spread': round(o['all']['sd'], 1)}
        best = min(out[2:], key=lambda o: o['all']['mae'])
        res = {'run': str(datetime.date.today()), 'seasons': seasons, 'games': now['all']['n'], 'lambda': LAM, 'carry': CARRY, 'homePull': HOME, 'ratings': pick(now),
               'noSchedule': pick(out[1]), 'homeOnly': pick(out[0]), 'best': {'name': best['name']} | pick(best),
               'byDate': {d: {'miss': round(r['mae'], 2), 'right': round(100 * r['acc'], 1)} for d, r in now['dates'].items()}}
        os.makedirs('static', exist_ok=True)
        with open(os.path.join('static', 'ratingtest.json'), 'w') as f: json.dump(res, f, indent=1)
        print('wrote static/ratingtest.json')


if __name__ == '__main__':
    main()
