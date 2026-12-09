"""
How well do the ratings predict games they have not seen?  python rating_test.py [--raw raw] [--seasons 2024 2025 2026]

For each season and each of five dates (Nov 15, Dec 1, Jan 1, Feb 1, Mar 1) the ratings are fitted on the games before the date
and asked for the margin of every game between two Division I teams from that date to the next one (to the end of March for the
last), so no game is asked about twice. The table compares the pull toward the starting point (LAMBDA), the share of last season's
rating a team starts from (CARRY) and the pull on the home edge (LAMBDA_HOME) with two simpler ways to rate a team: its raw points
per 100 possessions for and against, with no allowance for the schedule, and no rating at all (the home team by the average home
edge). It prints, it changes nothing: the constants at the top of ratings.py are set by hand from what this shows. Rerun it before
changing them, at most once a season.
"""
import argparse, math, sys
import numpy as np, pandas as pd
import source_espn as src, ratings

def raw_fit(rows):
    """No allowance for the schedule: each team's own points per 100 possessions, for and against, about the average."""
    avg = (rows.pts.sum() / rows.poss.sum()) * 100
    f = rows.groupby('team').agg(pts=('pts', 'sum'), poss=('poss', 'sum')); a = rows.groupby('opp').agg(pts=('pts', 'sum'), poss=('poss', 'sum'))
    g = rows.drop_duplicates('game_id'); pace = pd.concat([g[['team', 'pace']], g[['opp', 'pace']].rename(columns={'opp': 'team'})]).groupby('team').pace.mean()
    home = rows[rows['loc'] != 0]; h = ((home.eff * home['loc']).mean()) if len(home) else 0.0
    return {'avg': avg, 'home': h, 'pace': g.pace.mean(), 'teams': {t: {'off': 100 * f.pts[t] / f.poss[t] - avg, 'def': avg - 100 * a.pts[t] / a.poss[t], 'pace': (pace[t] - g.pace.mean()) / 2, 'n': 0} for t in f.index if t in a.index}}

def score(R, test):
    g = test[test['loc'] >= 0].drop_duplicates('game_id')     # the home side's row, or either row of a neutral game
    opp = test.set_index(['game_id', 'team']).pts
    err, right, ll = [], [], []
    for gid, a, b, loc, pts in zip(g.game_id, g.team, g.opp, g['loc'], g.pts):
        m, p, _ = ratings.predict(R, a, b, neutral=(loc == 0)); actual = pts - opp[(gid, b)]
        err.append(actual - m); right.append((m > 0) == (actual > 0)); p = min(max(p, 1e-6), 1 - 1e-6); ll.append(-math.log(p if actual > 0 else 1 - p))
    e = np.array(err)
    return {'n': len(e), 'mae': np.abs(e).mean(), 'sd': e.std(), 'acc': np.mean(right), 'll': np.mean(ll)}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--raw', default='raw'); ap.add_argument('--league', default='mbb'); ap.add_argument('--seasons', type=int, nargs='*', default=[2024, 2025, 2026])
    ap.add_argument('--write', action='store_true', help='also save the result for the settings ratings.py uses to static/ratingtest.json, which the About tab quotes')
    a = ap.parse_args(); L = src.LEAGUES[a.league]
    rows = {y: ratings.game_rows(src.load_season(a.raw, a.league, y, shots=False), L) for y in sorted(set(a.seasons) | {y - 1 for y in a.seasons})}
    prior = {y: ratings.fit(rows[y - 1], prior=None) for y in a.seasons}
    cuts = [('Nov 15', '-11-15', -1), ('Dec 1', '-12-01', -1), ('Jan 1', '-01-01', 0), ('Feb 1', '-02-01', 0), ('Mar 1', '-03-01', 0), ('end', '-04-01', 0)]
    H = ratings.LAMBDA_HOME
    configs = [('home edge only', None, None, 0), ('raw, no schedule', 'raw', None, 0)] + \
              [(f'lambda {lam:>3}, carry {c}', lam, c, H) for c in (0, 0.3, 0.5, 0.7) for lam in (25, 75, 150, 300, 600)] + \
              [(f'lambda {int(ratings.LAMBDA)}, carry {ratings.CARRY}, home pull {h:g}', ratings.LAMBDA, ratings.CARRY, h) for h in (0, 30000, 150000, 600000) if h != H]
    out = []
    for name, lam, carry, lam_home in configs:
        res = {}
        for (label, md, dy), (_, md1, dy1) in zip(cuts[:-1], cuts[1:]):
            parts = []
            for y in a.seasons:
                d0 = f'{y + dy}{md}'; d1 = f'{y + dy1}{md1}'
                train = rows[y][rows[y].date < d0]; test = rows[y][(rows[y].date >= d0) & (rows[y].date < d1)]
                if not len(test): continue
                if lam is None: R = {'avg': 0, 'home': raw_fit(train)['home'], 'pace': train.drop_duplicates('game_id').pace.mean(), 'teams': {}}
                elif lam == 'raw': R = raw_fit(train)
                else: R = ratings.fit(train, lam=lam, prior=prior[y], carry=carry, lam_home=lam_home, teams=set(rows[y].team))
                parts.append(score(R, test) | {'home': R['home']})
            n = sum(p['n'] for p in parts)
            res[label] = {k: sum(p[k] * p['n'] for p in parts) / n for k in ('mae', 'sd', 'acc', 'll', 'home')} | {'n': n}
        tot = sum(r['n'] for r in res.values())
        allr = {k: sum(r[k] * r['n'] for r in res.values()) / tot for k in ('mae', 'sd', 'acc', 'll')}
        out.append((name, res, allr, tot))
        print(f'{name:<24} all: miss {allr["mae"]:.2f} pts, right {allr["acc"]:.1%}, log loss {allr["ll"]:.3f}, spread {allr["sd"]:.1f} | ' + ' | '.join(f'{k}: {r["mae"]:.2f} {r["acc"]:.1%}' for k, r in res.items()), flush=True)
    print(f'\ngames predicted: {out[0][3]} over seasons {a.seasons} (each date: the games from it to the next date)')
    best = min(out, key=lambda o: o[2]['mae']); print(f'smallest average miss: {best[0].strip()} ({best[2]["mae"]:.2f} points; spread of the misses {best[2]["sd"]:.1f})')
    now = next((o for o in out if o[0] == f'lambda {int(ratings.LAMBDA):>3}, carry {ratings.CARRY}'), None)
    if now: print('the home edge fitted at each date, per 100 possessions each way: ' + ', '.join(f'{k} {r["home"]:.2f}' for k, r in now[1].items()))
    if now: print(f'ratings.py uses lambda {int(ratings.LAMBDA)}, carry {ratings.CARRY}: miss {now[2]["mae"]:.2f}, right {now[2]["acc"]:.1%}, spread {now[2]["sd"]:.1f} (SIGMA is {ratings.SIGMA})')
    if a.write and now:
        import datetime, json, os
        pick = lambda o: {'miss': round(o[2]['mae'], 2), 'right': round(100 * o[2]['acc'], 1), 'spread': round(o[2]['sd'], 1)}
        res = {'run': str(datetime.date.today()), 'seasons': a.seasons, 'games': now[3], 'lambda': ratings.LAMBDA, 'carry': ratings.CARRY, 'homePull': ratings.LAMBDA_HOME, 'ratings': pick(now),
               'noSchedule': pick(out[1]), 'homeOnly': pick(out[0]), 'best': {'name': best[0].strip()} | pick(best),
               'byDate': {k: {'miss': round(r['mae'], 2), 'right': round(100 * r['acc'], 1)} for k, r in now[1].items()}}
        os.makedirs('static', exist_ok=True)
        with open(os.path.join('static', 'ratingtest.json'), 'w') as f: json.dump(res, f, indent=1)
        print('wrote static/ratingtest.json')

if __name__ == '__main__': main()
