"""
Team ratings that allow for the schedule.

With 365 teams and schedules that barely overlap, points scored and allowed say as much about who a team played as about the team.
So each team gets an offense and a defense rating, in points per 100 possessions against an average Division I team on a neutral
floor, fitted to every game between two Division I teams at once:

    points per 100 possessions by A against B  =  average + offense(A) - defense(B) + home edge (plus at home, minus on the road)

and a pace rating the same way (possessions per 40 minutes = average + pace(A) + pace(B)). A game against a team from another
division counts in the record and nowhere here.

Three things keep a short season honest. Every offense and defense rating is pulled toward a starting point with the weight of
`LAMBDA` possessions (about four games), so a team that has played three games is not rated on three games alone. The starting point
is the team's rating of the season before, scaled by `CARRY`, not zero: a team new to Division I, or with no season before, starts
at average, and a team that has not played yet is rated at its starting point. And the home edge is pulled toward last season's
with the weight of `LAMBDA_HOME` possessions: in November the good teams are at home to the weak ones, and a home edge fitted
freely takes the credit (it comes out two to three times too large in the first week). Pace is pulled toward the average pace
with the weight of `LAMBDA_PACE` games and carries nothing over.
`rating_test.py` measures these choices on games the fit did not see; the numbers here are the ones it supports.
"""
import math
import numpy as np, pandas as pd

LAMBDA = 300.0     # possessions of pull toward the starting point, for offense and for defense
LAMBDA_HOME = 150000.0   # possessions of pull on the home edge toward last season's (a season has about 700,000 away from neutral floors)
LAMBDA_PACE = 3.0  # games of pull toward average pace
CARRY = 0.8        # share of last season's offense and defense rating a team starts from
SIGMA = 11.4       # spread, in points, of final margins about the predicted margin (rating_test.py measures it)
FT_POSS = 0.475    # share of free throws that end a possession (the usual college figure)
# The league's average efficiency and pace start from last season's too, with next to no weight (a few games' worth against a
# season's thousands): it only matters before a season's first games, when there is nothing else to say what an average team scores.
LAMBDA_AVG = 1000.0    # possessions
LAMBDA_TEMPO = 5.0     # games


def possessions(tb):
    return tb.fga - tb.oreb + tb.tov + FT_POSS * tb.fta


def game_rows(S, league):
    """One row per team per game between two Division I teams that has a box score: who had the ball, against whom, where, the
    possessions (the mean of the two teams' counts) and the points scored on them."""
    d1 = set(S.teams[S.teams.division == 'D1'].team_id)
    g = S.games[S.games.completed & S.games.home_id.isin(d1) & S.games.away_id.isin(d1)]
    tb = S.team_box.assign(poss=possessions(S.team_box))
    tb = tb[tb.game_id.isin(set(g.game_id))]
    both = tb.groupby('game_id').poss.agg(['mean', 'size'])
    tb = tb.merge(both[both['size'] == 2][['mean']].rename(columns={'mean': 'p'}), left_on='game_id', right_index=True)
    tb = tb.merge(g[['game_id', 'date', 'home_id', 'neutral', 'ot']], on='game_id')
    tb = tb[tb.p > 30]     # a box score with no shots in it is not a game
    minutes = league['periods'] * league['period_minutes'] + league['ot_minutes'] * tb.ot
    return pd.DataFrame({'game_id': tb.game_id.values, 'date': tb.date.values, 'team': tb.team_id.values, 'opp': tb.opp_id.values,
                         'loc': np.where(tb.neutral, 0, np.where(tb.team_id == tb.home_id, 1, -1)), 'poss': tb.p.values, 'pts': tb.pts.values,
                         'eff': 100.0 * tb.pts.values / tb.p.values, 'pace': tb.p.values * 40.0 / minutes.values})


def fit(rows, lam=LAMBDA, lam_pace=LAMBDA_PACE, prior=None, carry=CARRY, lam_home=LAMBDA_HOME, teams=None):
    """The ratings from a table of game rows. `prior` is a fit of the season before (or None): its offense and defense ratings, times
    `carry`, are where each team starts, and its home edge is where the home edge starts. `teams` names teams to rate even if they
    have no game in `rows` yet (they get their starting point). Returns {'avg', 'home', 'pace', 'teams': {id: {'off', 'def', 'pace',
    'n'}}} where off and def are points per 100 possessions above average (a good defense is positive), pace is possessions per 40
    minutes above average, and n is the number of games fitted."""
    teams = sorted(set(rows.team) | set(rows.opp) | set(teams or [])); ix = {t: i for i, t in enumerate(teams)}; n = len(teams)
    if not n: return {'avg': 0.0, 'home': 0.0, 'pace': 0.0, 'teams': {}}
    po = np.zeros(n); pd_ = np.zeros(n)
    if prior:
        for t, i in ix.items():
            r = prior['teams'].get(t)
            if r: po[i] = carry * r['off']; pd_[i] = carry * r['def']
    a = rows.team.map(ix).values; b = rows.opp.map(ix).values; w = rows.poss.values.astype(float); m = len(rows)
    # unknowns: average, home edge, then each team's offense and defense, each as a distance from its starting point
    h0 = float(prior['home']) if prior else 0.0; a0 = float(prior['avg']) if prior else 0.0; t0 = float(prior['pace']) if prior else 0.0
    X = np.zeros((m, 2 + 2 * n)); r = np.arange(m)
    X[:, 0] = 1; X[:, 1] = rows['loc'].values; X[r, 2 + a] = 1; X[r, 2 + n + b] = -1
    y = rows.eff.values - a0 - (po[a] - pd_[b]) - h0 * rows['loc'].values
    P = np.zeros(2 + 2 * n); P[2:] = lam; P[1] = lam_home if prior else 0.0; P[0] = LAMBDA_AVG if prior else 0.0
    XtW = X.T * w
    beta = np.linalg.solve(XtW @ X + np.diag(P) + 1e-9 * np.eye(2 + 2 * n), XtW @ y)
    off = po + beta[2:2 + n]; de = pd_ + beta[2 + n:]
    # the average is defined as the average team: the ratings are centered and the constant takes up the difference
    avg = a0 + beta[0] + off.mean() - de.mean(); off = off - off.mean(); de = de - de.mean()

    # pace: one row per game, both teams
    g = rows.drop_duplicates('game_id')
    ga = g.team.map(ix).values; gb = g.opp.map(ix).values; k = len(g); rr = np.arange(k)
    Z = np.zeros((k, 1 + n)); Z[:, 0] = 1; Z[rr, 1 + ga] += 1; Z[rr, 1 + gb] += 1
    Q = np.zeros(1 + n); Q[1:] = lam_pace; Q[0] = LAMBDA_TEMPO if prior else 0.0
    tb = np.linalg.solve(Z.T @ Z + np.diag(Q) + 1e-9 * np.eye(1 + n), Z.T @ (g.pace.values - t0))
    pace = tb[1:]; tau = t0 + tb[0] + 2 * pace.mean(); pace = pace - pace.mean()
    games = rows.groupby('team').size()
    return {'avg': float(avg), 'home': float(h0 + beta[1]), 'pace': float(tau),
            'teams': {t: {'off': float(off[i]), 'def': float(de[i]), 'pace': float(pace[i]), 'n': int(games.get(t, 0))} for t, i in ix.items()}}


def predict(R, home, away, neutral=False):
    """(expected margin for `home`, its chance to win, expected possessions) for a 40-minute game. A team the fit has not seen is an
    average team."""
    z = {'off': 0.0, 'def': 0.0, 'pace': 0.0}
    a = R['teams'].get(home, z); b = R['teams'].get(away, z)
    poss = R['pace'] + a['pace'] + b['pace']
    edge = 0.0 if neutral else 2 * R['home']
    margin = poss / 100.0 * ((a['off'] + a['def']) - (b['off'] + b['def']) + edge)
    return margin, 0.5 * (1 + math.erf(margin / (SIGMA * math.sqrt(2)))), poss
