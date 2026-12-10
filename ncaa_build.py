#!/usr/bin/env python3
"""
Builds the college basketball dashboard: docs/index.html (the page, with the season in progress inside it) and, for every season
shown, docs/data/<year>/league.json (the ratings table) and docs/data/<year>/team-<id>.json (one team's schedule, players and shots),
which the page loads when a reader asks for them.

    python ncaa_build.py --raw raw --out docs/index.html

--raw      where the source files are kept between runs (downloaded on demand: 3 to 6 MB a season, up to 100 MB for one with shots)
--since    the first season to show, as the year it ends (default and earliest: the first whose conferences are its own, 2013-14)
--seasons  or: how many seasons to show, ending with the one in progress (2 is enough for work on the page, and quick)
--current  the season in progress, as the year it ends, if the build should not find it itself
--league   which competition in source_espn.LEAGUES (default mbb, the only one built so far)

The page cannot hold 365 teams' shots in one file the way the NBA dashboard holds 30, so the page carries the league table and each
team is a file of its own. Everything the page shows is in those files; the page computes the rest (per-game figures, percentages,
ranks, zone totals, the chance to win an upcoming game) so that there is one implementation of each.
"""
import argparse, datetime, json, math, os, shutil, sys
import numpy as np, pandas as pd
import source_espn as src, ratings

CURRENT = 2027        # the earliest the season in progress can be; current_season() moves on from here by itself
HERE = os.path.dirname(os.path.abspath(__file__))


def label(y):
    return f'{y - 1}-{str(y)[2:]}'


def current_season(raw, league, floor, refresh=True, today=None):
    """The season in progress: `floor`, or a later one once the source has games for it. A new season is looked for from mid-October
    of the year the last one ended, so the build asks for files that cannot exist yet only in the weeks they are about to."""
    today = today or datetime.date.today(); y = floor
    while today >= datetime.date(y, 10, 15) and src.season_ready(raw, league, y + 1, refresh): y += 1
    return y


def dumps(o):
    return json.dumps(o, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def r1(v): return round(float(v), 1)
def r2(v): return round(float(v), 2)


def team_games(S):
    """Every game from each team's side: one row per team per game, completed or still to come."""
    g = S.games
    a = pd.DataFrame({'game_id': g.game_id, 'date': g.date, 'team': g.home_id, 'opp': g.away_id, 'site': np.where(g.neutral, 'N', 'H'), 'done': g.completed,
                      'pf': g.home_pts, 'pa': g.away_pts, 'ot': g.ot, 'conf': g.conf_game, 'note': g.note, 'rank': g.home_rank, 'opp_rank': g.away_rank, 'post': g.phase == 'post'})
    b = pd.DataFrame({'game_id': g.game_id, 'date': g.date, 'team': g.away_id, 'opp': g.home_id, 'site': np.where(g.neutral, 'N', 'A'), 'done': g.completed,
                      'pf': g.away_pts, 'pa': g.home_pts, 'ot': g.ot, 'conf': g.conf_game, 'note': g.note, 'rank': g.away_rank, 'opp_rank': g.home_rank, 'post': g.phase == 'post'})
    return pd.concat([a, b]).sort_values(['date', 'game_id']).reset_index(drop=True)


def four_factors(S, rows):
    """Each Division I team's shooting, turnovers, offensive rebounding and free-throw rate, for and against, over the games the
    ratings use (both teams Division I). In percent, except the free-throw rate, which is attempts per 100 field-goal attempts."""
    tb = S.team_box[S.team_box.game_id.isin(set(rows.game_id))]
    m = tb.merge(tb, left_on=['game_id', 'opp_id'], right_on=['game_id', 'team_id'], suffixes=('', '_o'))
    m['poss'] = ratings.possessions(m); m['poss_o'] = m.fga_o - m.oreb_o + m.tov_o + ratings.FT_POSS * m.fta_o
    t = m.groupby('team_id')[['fgm', 'fga', 'fg3m', 'fta', 'oreb', 'dreb', 'tov', 'poss', 'fgm_o', 'fga_o', 'fg3m_o', 'fta_o', 'oreb_o', 'dreb_o', 'tov_o', 'poss_o']].sum()
    out = {}
    for tid, v in t.iterrows():
        if v.fga <= 0 or v.fga_o <= 0: continue
        out[int(tid)] = [r1(100 * (v.fgm + 0.5 * v.fg3m) / v.fga), r1(100 * v.tov / v.poss), r1(100 * v.oreb / max(v.oreb + v.dreb_o, 1)), r1(100 * v.fta / v.fga),
                         r1(100 * (v.fgm_o + 0.5 * v.fg3m_o) / v.fga_o), r1(100 * v.tov_o / v.poss_o), r1(100 * v.oreb_o / max(v.oreb_o + v.dreb, 1)), r1(100 * v.fta_o / v.fga_o)]
    return out


def name_conferences(own, by_year, y):
    """Names for season y's conferences: its own where the source gives one, else the nearest season's that does (later seasons
    first: the source names more of them in recent years)."""
    out = dict(own)
    for other in sorted(by_year, key=lambda o: (abs(o - y), -o)):
        for cid, v in by_year[other].items(): out.setdefault(cid, v)
    return out


def build_season(S, R, rows, league, outdir, conf_names, with_shots):
    """Writes the files of one season and returns its league payload. `conf_names` is this season's conference names, filled from
    other seasons where the source does not name one here (it names a conference on its conference games only: in November there
    are none yet, and in older seasons some go unnamed). `with_shots` is whether this season has shot locations to show; without
    them the files carry no shots at all."""
    L = src.LEAGUES[league]
    d1 = S.teams[S.teams.division == 'D1']
    done = S.games[S.games.completed]
    asof = done.date.max() if len(done) else ''
    tg = team_games(S)
    tg = tg[tg.done | (tg.date >= asof)]          # a game dated before the latest result that was never played was called off
    fac = four_factors(S, rows)
    net = {t: v['off'] + v['def'] for t, v in R['teams'].items()}
    sos = rows.assign(on=rows.opp.map(net)).groupby('team').on.mean()

    info = S.teams.set_index('team_id')
    teams = []
    for tid, t in d1.set_index('team_id').iterrows():
        mine = tg[tg.team == tid]; fin = mine[mine.done]; r = R['teams'].get(tid, {'off': 0.0, 'def': 0.0, 'pace': 0.0, 'n': 0})
        poll = mine[~mine.post]      # in a postseason game ESPN's "rank" is the tournament seed, not the poll
        nxt = poll[~poll.done]; fp = poll[poll.done]; ap = int(nxt['rank'].iloc[0]) if len(nxt) else (int(fp['rank'].iloc[-1]) if len(fp) else 0)
        teams.append({'id': int(tid), 'abbr': t.abbr, 'short': t.short, 'name': t['name'], 'mascot': t.mascot, 'color': t.color, 'alt': t.alt_color, 'conf': int(t.conf_id), 'ap': ap,
                      'w': int((fin.pf > fin.pa).sum()), 'l': int((fin.pf < fin.pa).sum()), 'cw': int(((fin.pf > fin.pa) & fin.conf).sum()), 'cl': int(((fin.pf < fin.pa) & fin.conf).sum()),
                      'n': int(r['n']), 'off': r2(r['off']), 'def': r2(r['def']), 'pace': r2(r['pace']), 'sos': r2(sos[tid]) if tid in sos.index else None, 'f': fac.get(int(tid))})      # no schedule strength before a first rated game

    # the league's shots on a one-foot grid, twos and threes apart: the page takes its Division I averages by zone from this
    grid = []
    if with_shots:
        sh = S.shots[S.shots.team_id.isin(set(d1.team_id))].copy()
        sh['yr'] = np.round(sh.y - src.HOOP).astype(int); sh['xi'] = np.round(sh.x).astype(int)
        cell = sh.groupby(['xi', 'yr']).apply(lambda d: [int((~d.three).sum()), int((~d.three & d.made).sum()), int(d.three.sum()), int((d.three & d.made).sum())], include_groups=False)
        grid = [[int(x), int(y)] + v for (x, y), v in cell.items()]
    # how much of the season the box scores cover: the games between two Division I teams the ratings could use, and the games
    # (any opponent) with a line for each player
    d1set = set(d1.team_id); both = done[done.home_id.isin(d1set) & done.away_id.isin(d1set)]; rated = set(rows.game_id)
    any_d1 = done[done.home_id.isin(d1set) | done.away_id.isin(d1set)]
    boxed = len(rated) / max(len(both), 1); pboxed = S.player_box[S.player_box.game_id.isin(set(any_d1.game_id))].game_id.nunique() / max(len(any_d1), 1)

    def named(c):
        if c in conf_names: return conf_names[c]
        if c == L.get('independents'): return {'name': 'Independents', 'short': 'Independent', 'none': 1}
        return {'name': f'Conference {c}', 'short': f'Conf. {c}', 'unnamed': 1}
    confs = {str(int(c)): named(int(c)) for c in sorted(set(d1.conf_id))}
    payload = {'season': S.year, 'label': label(S.year), 'asof': asof, 'games': int(len(done)), 'rated': int(rows.game_id.nunique()),
               'model': {'avg': r2(R['avg']), 'home': r2(R['home']), 'pace': r2(R['pace']), 'sigma': ratings.SIGMA, 'lambda': ratings.LAMBDA, 'carry': ratings.CARRY,
                         'paceGames': ratings.LAMBDA_PACE},
               'boxed': round(boxed, 4), 'pboxed': round(pboxed, 4), 'shots': bool(with_shots), 'confs': confs, 'teams': teams, 'grid': grid}

    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, 'league.json'), 'w', encoding='utf-8') as f: f.write(dumps(payload))

    # one file per Division I team
    d1ids = set(d1.team_id)
    pb = S.player_box[S.player_box.team_id.isin(d1ids)]
    stat = ['min', 'pts', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'oreb', 'dreb', 'ast', 'stl', 'blk', 'tov', 'pf']
    tot = pb.groupby(['team_id', 'athlete_id'])[stat].sum()
    meta = pb.sort_values('game_id').groupby(['team_id', 'athlete_id']).agg(name=('name', 'last'), pos=('pos', 'last'), no=('jersey', 'last'), gp=('game_id', 'nunique'), gs=('starter', 'sum'))
    by_team, by_def = {}, {}
    if with_shots:
        side = S.games.set_index('game_id')
        shots = S.shots.assign(yr=np.round(S.shots.y - src.HOOP).astype(int), xi=np.round(S.shots.x).astype(int), f=S.shots.made.astype(int) + 2 * S.shots.three.astype(int))
        shots['defender'] = np.where(shots.team_id.values == side.home_id.reindex(shots.game_id).values, side.away_id.reindex(shots.game_id).values, side.home_id.reindex(shots.game_id).values)
        by_team = {k: v for k, v in shots.groupby('team_id')}; by_def = {k: v for k, v in shots.groupby('defender')}
    by_games = {k: v for k, v in tg.groupby('team')}
    for tid in sorted(d1ids):
        players = []
        if tid in tot.index.get_level_values(0):
            tt = tot.loc[tid].join(meta.loc[tid]).sort_values(['min', 'pts'], ascending=False)
            for aid, p in tt.iterrows():
                players.append({'id': int(aid), 'name': p['name'], 'pos': p.pos, 'no': p.no, 'gp': int(p.gp), 'gs': int(p.gs)} | {k: int(p[k]) for k in stat})
        pix = {p['id']: i for i, p in enumerate(players)}
        games, opps = [], {}
        for g in by_games.get(tid, tg.iloc[0:0]).itertuples():
            o = int(g.opp)
            if o <= 0: opps[str(o)] = {'short': 'To be decided', 'abbr': 'TBD'}      # ESPN's id for a side of a bracket not yet known
            elif o not in d1ids and o in info.index: opps[str(o)] = {'short': info.short[o], 'abbr': info.abbr[o]}
            row = {'d': g.date, 'o': o, 's': g.site}
            if g.done: row['r'] = [int(g.pf), int(g.pa)]
            if g.done and o in d1ids and g.game_id not in rated: row['x'] = 1      # played, but with no box score: not in the ratings
            if g.done and g.ot: row['ot'] = int(g.ot)
            if g.conf: row['c'] = 1
            if g.note: row['n'] = g.note
            if g.opp_rank: row['sd' if g.post else 'k'] = int(g.opp_rank)      # the opponent's poll rank, or its seed in the postseason
            if g.post: row['p'] = 1
            games.append(row)
        out = {'id': int(tid), 'season': S.year, 'games': games, 'opps': opps, 'players': players}
        if with_shots:
            own = by_team.get(tid); ag = by_def.get(tid)
            out['shots'] = [] if own is None else [int(v) for row in zip(own.xi, own.yr, own.f, own.athlete_id.map(pix).fillna(-1).astype(int)) for v in row]
            out['against'] = [] if ag is None else [int(v) for row in zip(ag.xi, ag.yr, ag.f) for v in row]
        with open(os.path.join(outdir, f'team-{int(tid)}.json'), 'w', encoding='utf-8') as f: f.write(dumps(out))
    return payload


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--raw', default='raw'); ap.add_argument('--out', default='docs/index.html'); ap.add_argument('--league', default='mbb', choices=sorted(src.LEAGUES))
    ap.add_argument('--since', type=int); ap.add_argument('--seasons', type=int); ap.add_argument('--current', type=int); ap.add_argument('--no-refresh', action='store_true')
    a = ap.parse_args()
    L = src.LEAGUES[a.league]; refresh = not a.no_refresh
    cur = a.current or current_season(a.raw, a.league, CURRENT, refresh)
    # no season before the first whose conferences are its own (source_espn's `first`), whichever option asks
    if cur < L['first']: sys.exit(f'{label(cur)} is before {label(L["first"])}, the first season this can show (see README, "How far back it goes")')
    first = max(cur - max(a.seasons, 1) + 1 if a.seasons else (a.since or L['first']), L['first'])
    shown = list(range(min(first, cur), cur + 1))
    print(f'{L["name"]}: season in progress {label(cur)}; showing {label(shown[0])} to {label(cur)} ({len(shown)} seasons)', file=sys.stderr)

    notes = []
    # the season before the first one shown is read for its ratings only: they are where the first one's ratings start
    before = src.load_season(a.raw, a.league, shown[0] - 1, shots=False, settle=refresh)
    R = ratings.fit(ratings.game_rows(before, L), prior=None)
    names_by_year = {y: src.conference_names(a.raw, a.league, y, refresh and y == cur, settle=refresh) for y in [shown[0] - 1] + shown}
    docs = os.path.dirname(os.path.abspath(a.out)); data = os.path.join(docs, 'data')
    if os.path.isdir(data): shutil.rmtree(data)
    payloads = {}
    for y in shown:
        # the play-by-play is read only for the seasons in which the source locates the shots
        read_shots = L.get('shots_since') is None or y >= L['shots_since']
        S = src.load_season(a.raw, a.league, y, refresh=refresh and y == cur, shots=read_shots, settle=refresh)
        rows = ratings.game_rows(S, L)
        # every Division I team is rated, one that has not played yet at its starting point
        R = ratings.fit(rows, prior=R, teams=set(S.teams[S.teams.division == 'D1'].team_id))
        conf_names = name_conferences(S.confs, names_by_year, y)
        cover = len(S.shots) / max(S.team_box.fga.sum(), 1)
        with_shots = read_shots and cover >= 0.9      # a season with a sample of its shots located would mislead: all or nothing
        payloads[y] = build_season(S, R, rows, a.league, os.path.join(data, str(y)), conf_names, with_shots)
        p = payloads[y]
        unnamed = [k for k, v in p['confs'].items() if v.get('unnamed')]
        if unnamed: notes.append(f'{label(y)}: the source has not named conference {", ".join(unnamed)} yet.')
        if read_shots and cover < 0.97: notes.append(f'{label(y)}: only {cover:.0%} of field-goal attempts have a shot location' + ('.' if with_shots else ', so the season has no shot charts.'))
        if p['boxed'] < 0.98: notes.append(f'{label(y)}: box scores for {p["boxed"]:.0%} of the games between two Division I teams; the ratings rest on those.')
        print(f'{label(y)}: {p["games"]} games through {p["asof"]}, {p["rated"]} rated ({p["boxed"]:.0%} of those between two Division I teams); {len(p["teams"])} teams in {len(p["confs"])} conferences; '
              + (f'{len(S.shots)} shots ({cover:.1%} of the box scores’ attempts)' if read_shots else 'no shot locations'), file=sys.stderr)

    test = None
    tp = os.path.join(HERE, 'static', 'ratingtest.json')
    if os.path.exists(tp):
        with open(tp, encoding='utf-8') as f: test = json.load(f)
    meta = {'league': a.league, 'name': L['name'], 'short': L['short'], 'built': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'current': cur,
            'seasons': shown, 'labels': {str(y): label(y) for y in shown}, 'periods': L['periods'], 'arc': L['arc'], 'corner': L['corner'], 'hoop': src.HOOP,
            # what each season has, for the menus and the About tab: games, the share with box scores, whether shots are located
            'has': {str(y): {'games': payloads[y]['games'], 'boxed': payloads[y]['boxed'], 'pboxed': payloads[y]['pboxed'], 'shots': payloads[y]['shots']} for y in shown},
            'headshots': L['headshots'], 'notes': notes, 'test': test}
    with open(os.path.join(HERE, 'template.html'), encoding='utf-8') as f: html = f.read()
    if html.count('/*DATA*/') != 1: sys.exit('template.html must contain the /*DATA*/ marker exactly once')
    html = html.replace('/*DATA*/', dumps({'meta': meta, 'league': payloads[cur]}).replace('</', '<\\/'))
    os.makedirs(docs, exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as f: f.write(html)
    size = sum(os.path.getsize(os.path.join(dp, fn)) for dp, _, fns in os.walk(data) for fn in fns)
    print(f'wrote {a.out} ({os.path.getsize(a.out) / 1e6:.2f} MB) and {sum(len(fns) for _, _, fns in os.walk(data))} data files ({size / 1e6:.1f} MB); data through {payloads[cur]["asof"]}')
    for n in notes: print('note:', n)


if __name__ == '__main__':
    main()
