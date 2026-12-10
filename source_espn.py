"""
Where the data comes from: ESPN's play-by-play, box scores and schedules for college basketball, republished every day as parquet
files by the sportsdataverse project (github.com/sportsdataverse/sportsdataverse-data, the same source the NBA dashboard uses).

This is the only module that knows ESPN's column names. It turns one season's four files into six plain tables (`Season`, below),
and everything else in the build reads those tables. A second source, for a division ESPN does not cover, is a second module with
the same `load_season` that returns the same tables; the build does not need to know which one filled them.

What ESPN covers: every game that involves a Division I team. A school from another division appears only as an opponent, a handful
of times a season, so a team's division is read from the data: a team ESPN files under a conference, with a real schedule that
season, is Division I ('D1'); any other team is 'other'. There are no games between two such teams here.
"""
import datetime, os, sys, time, urllib.request, urllib.error
from collections import namedtuple
import numpy as np, pandas as pd

RELEASES = 'https://github.com/sportsdataverse/sportsdataverse-data/releases/download'

# One entry per competition. `tag` and `sched` name the release files; the rest is what differs on the court.
# The men's three-point line is 22 ft 1.75 in from the hoop (since 2019-20), straight in the corners 3 ft 4.125 in from the sideline.
# 'wbb' is here to show what a second competition takes; it has not been built or tested yet.
#
# What the source holds, season by season (men, measured in December 2026 by reading every file):
#   results           from 2002-03 (not every game: two of the nineteen champions from 2006 to 2025 are a game short of their record)
#   box scores        none for 2002-03 and 2003-04; 86% of games in 2004-05; 95% in 2005-06; 99 to 100% from 2007-08
#   neutral floors    not recorded before 2007-08 (every game has a home side, the NCAA tournament included); in 2007-08 every
#                     game with an event name is marked neutral, about 190 of them in the home side's own building; sound from 2008-09
#   conferences       the season's own from 2013-14. Before that ESPN has no group for five conferences (Big South, Ohio Valley,
#                     Southland, Summit, Great West) and files 15 to 41 of their teams a season under a conference they joined
#                     years later (Murray State in the Missouri Valley in 2005-06)
#   play-by-play      a fifth of games in 2005-06, two thirds by 2009-10, 86% from 2013-14, 98% from 2021-22
#   shot locations    none before 2013-14; 6 to 14% of shots from then to 2023-24; 27% in 2024-25; every shot from 2025-26
#   substitutions     a quarter of games in 2024-25; every game from 2025-26
# `first` is the first season the page shows: the first whose conferences are its own. `rated_from` is the first season the
# ratings can be fitted on (box scores for nearly every game, neutral floors soundly recorded): rating_test.py starts its chain
# there and tests every season after it, since a rating does not need a conference. `shots_since` is the first season with nearly every shot located: the build
# reads the play-by-play (by far the largest file) from there only.
# `independents` is ESPN's group for teams in no conference; it has no name in the files.
LEAGUES = {
    'mbb': {'name': 'NCAA Division I men’s basketball', 'short': 'Men’s college basketball', 'tag': 'espn_mens_college_basketball',
            'sched': 'mbb_schedule_{y}.parquet', 'periods': 2, 'period_minutes': 20, 'ot_minutes': 5, 'headshots': 'mens-college-basketball',
            'arc': 22.146, 'corner': 3.344, 'first': 2014, 'rated_from': 2009, 'shots_since': 2026, 'independents': 43},
    'wbb': {'name': 'NCAA Division I women’s basketball', 'short': 'Women’s college basketball', 'tag': 'espn_womens_college_basketball',
            'sched': 'wbb_schedule_{y}.parquet', 'periods': 4, 'period_minutes': 10, 'ot_minutes': 5, 'headshots': 'womens-college-basketball',
            'arc': 22.146, 'corner': 3.344, 'first': 2026, 'rated_from': 2026, 'shots_since': 2026},
}
HOOP = 5.25           # feet from the baseline to the center of the hoop
MIN_GAMES = 4         # a Division I team has at least this many games on its schedule (see load_season)
SHOT_TYPES = ['JumpShot', 'LayUpShot', 'DunkShot', 'TipShot', 'Shot']

# The tables every source returns. Column lists are the contract; `load_season` fills exactly these.
#   games       one row per game: game_id, date (the US Eastern calendar day, 'YYYY-MM-DD'), start (UTC, ISO), phase ('regular' or
#               'post': the NCAA tournament, the NIT and the like), tournament (any bracket game, conference tournaments included),
#               note (the event's name, '' if none), neutral, conf_game (a game that counts in the conference standings),
#               completed, home_id, away_id, home_pts, away_pts, ot (overtime periods played), home_rank, away_rank (AP poll, 0 if unranked)
#   teams       one row per team seen this season: team_id, abbr, short ('Michigan'), name ('Michigan Wolverines'), mascot, color,
#               alt_color (six hex digits, '' if unknown), conf_id (0 if none), division ('D1' or 'other')
#   confs       conference id -> {'name', 'short'}
#   team_box    one row per team per completed game: game_id, team_id, opp_id, pts, fgm, fga, fg3m, fg3a, ftm, fta, oreb, dreb, tov,
#               ast, stl, blk, pf
#   player_box  one row per player who played: game_id, team_id, athlete_id, name, pos, jersey, starter, min, pts, fgm, fga, fg3m,
#               fg3a, ftm, fta, oreb, dreb, ast, stl, blk, tov, pf
#   shots       one row per field-goal attempt with a location: game_id, team_id (the shooting team), athlete_id (0 if unknown), x
#               (feet across the court, 0 to 50, 25 is the middle), y (feet from the baseline; the hoop is at 5.25), made, three
Season = namedtuple('Season', 'year games teams confs team_box player_box shots')
GAME_COLS = ['game_id', 'date', 'start', 'phase', 'tournament', 'note', 'neutral', 'conf_game', 'completed', 'home_id', 'away_id',
             'home_pts', 'away_pts', 'ot', 'home_rank', 'away_rank']
TEAM_COLS = ['team_id', 'abbr', 'short', 'name', 'mascot', 'color', 'alt_color', 'conf_id', 'division']
TBOX_COLS = ['game_id', 'team_id', 'opp_id', 'pts', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'oreb', 'dreb', 'tov', 'ast', 'stl', 'blk', 'pf']
PBOX_COLS = ['game_id', 'team_id', 'athlete_id', 'name', 'pos', 'jersey', 'starter', 'min', 'pts', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm',
             'fta', 'oreb', 'dreb', 'ast', 'stl', 'blk', 'tov', 'pf']
SHOT_COLS = ['game_id', 'team_id', 'athlete_id', 'x', 'y', 'made', 'three']


def download(url, local, tries=3):
    """Fetch url into local (whole, or not at all), asking up to `tries` times. A 404 is not asked again. Raises the last error."""
    err = None
    for i in range(tries):
        try:
            print('downloading', url, file=sys.stderr)
            urllib.request.urlretrieve(url, local + '.tmp'); os.replace(local + '.tmp', local)
            return local
        except Exception as e:
            err = e
            if isinstance(e, urllib.error.HTTPError) and e.code == 404: break
            if i + 1 < tries: time.sleep(3 * (i + 1))
    if os.path.exists(local + '.tmp'): os.remove(local + '.tmp')
    raise err


_REFRESHED = set()   # files downloaded afresh in this run
def fetch(raw, league, kind, y, refresh=False, settle=False):
    """The local path of one source file, downloading it if it is not in raw/ (or again, with refresh, for the season in progress).
    A refresh that fails keeps the copy from the last run and says so: the page is then rebuilt on yesterday's data.
    With settle, a copy of a finished season that was downloaded while that season was still being played (before July of the year
    it ended) is downloaded once more: raw/ is kept between runs, and without this the season that has just ended would stay as it
    stood on the day its copy was made."""
    L = LEAGUES[league]
    name = {'pbp': f'play_by_play_{y}.parquet', 'box': f'player_box_{y}.parquet', 'tbox': f'team_box_{y}.parquet', 'sched': L['sched'].format(y=y)}[kind]
    tag = L['tag'] + {'pbp': '_pbp', 'box': '_player_boxscores', 'tbox': '_team_boxscores', 'sched': '_schedules'}[kind]
    local = os.path.join(raw, f'{league}-{kind}{y}.parquet')
    have = os.path.exists(local)
    early = have and settle and datetime.date.fromtimestamp(os.path.getmtime(local)) < datetime.date(y, 7, 1) <= datetime.date.today()
    if ((refresh or early) and local not in _REFRESHED) or not have:
        os.makedirs(raw, exist_ok=True)
        try:
            download(f'{RELEASES}/{tag}/{name}', local)
            _REFRESHED.add(local)
        except Exception as e:
            if not ((refresh or early) and have) or (isinstance(e, urllib.error.HTTPError) and e.code == 404): raise
            print(f'::warning::could not refresh {name} ({e}); using the copy from the last run')
    return local


def _hex(v):
    v = str(v or '').strip().lstrip('#').lower()
    return v if len(v) == 6 and all(c in '0123456789abcdef' for c in v) else ''


def _int(s, default=0):
    return pd.to_numeric(s, errors='coerce').fillna(default).astype(int)


def _text(s):
    """Names as the page prints them: trimmed, with a typographic apostrophe where ESPN types a straight one (St John's, Men's)."""
    return s.fillna('').astype(str).str.strip().str.replace("'", '\u2019', regex=False)


def _col(d, name, default=0):
    """A column that not every season's file has (the poll ranks are missing before 2022-23)."""
    return d[name] if name in d.columns else pd.Series(default, index=d.index)


def season_ready(raw, league, y, refresh=True):
    """True when season y has begun in the source: a schedule with a finished game, and box scores for at least one game. A season
    that has not started has no files at all (a 404), or a schedule with nothing finished."""
    try:
        s = pd.read_parquet(fetch(raw, league, 'sched', y, refresh), columns=['status_type_completed'])
        if not s.status_type_completed.fillna(False).astype(bool).any(): return False
        b = pd.read_parquet(fetch(raw, league, 'box', y, refresh), columns=['game_id'])
        t = pd.read_parquet(fetch(raw, league, 'tbox', y, refresh), columns=['game_id'])
        return len(b) > 0 and len(t) > 0
    except urllib.error.HTTPError as e:
        if e.code == 404: return False
        raise


def _conf_tournament(s, y):
    """Which rows of a schedule ESPN flags as conference games but which do not count in the standings: conference-tournament
    games it did not type as tournament games, and games between two members of a conference in an early-season event.

    From 2023-24 ESPN types every game (an ordinary one is 'STD', a tournament or event game 'TRNMNT'), and that is trusted as it
    stands. Before, nearly every game is typed 'N/A' and such a game is told only by carrying its event's name. A name alone is
    not enough: ESPN also puts venues, television titles and make-up notes there (Clemson's 2015-16 home games are all named
    "AT GREENVILLE SC"). So, in those seasons, a named game that ESPN flags as a conference game is left out when it is

    - played from February 25 on (no conference tournament in these files begins earlier), and either its event has at least
      three such games or its name says playoff, tournament or championship (the Ivy League's one-game playoff of 2015); or
    - played before February 25 on a neutral floor, and either before January 1 or in an event with at least three such games
      (Butler and Georgetown in the Battle 4 Atlantis of 2014; the twelve games of the Southland Tip-Off in January 2022).

    Measured on 2013-14 to 2022-23, this leaves out every conference-tournament game and 21 event games, keeps every named
    regular-season game, and wrongly leaves out one (a December 2021 game between two conference members on a neutral floor)."""
    typ = s.type_abbreviation.astype(str)
    if (typ == 'STD').mean() > 0.5: return pd.Series(False, index=s.index)
    note = s.notes_headline.fillna('').astype(str).str.strip(); event = note.str.split(' - ').str[0].str.upper()
    day = s.game_date.astype(str).str[:10]; named = s.conference_competition.fillna(False).astype(bool) & (note != '')
    late = named & (day >= f'{y}-02-25')
    tournament = late & ((event.map(event[late].value_counts()).fillna(0) >= 3) | note.str.contains('playoff|tournament|championship', case=False, regex=True))
    away = named & ~late & s.neutral_site.fillna(False).astype(bool)
    showcase = away & ((day < f'{y}-01-01') | (event.map(event[away].value_counts()).fillna(0) >= 3))
    return tournament | showcase


def conference_names(raw, league, y, refresh=False, settle=False):
    """Conference id -> {'name', 'short'} as season y's schedule names them. ESPN names a conference on its conference games only, and
    in older seasons not on all of them, so a season's own list can be short; the build fills it from the seasons around it."""
    s = pd.read_parquet(fetch(raw, league, 'sched', y, refresh, settle), columns=['groups_id', 'groups_name', 'groups_short_name'])
    g = s[s.groups_id.notna() & s.groups_name.notna()]; out = {}
    for cid, name, short in zip(_int(g.groups_id), g.groups_name.astype(str), g.groups_short_name.astype(str)):
        if cid > 0 and cid not in out: out[int(cid)] = {'name': name.replace("'", '\u2019'), 'short': short.replace("'", '\u2019')}
    return out


def load_season(raw, league, y, refresh=False, shots=True, settle=False):
    """Season y (the year it ends: 2026 is 2025-26) as the tables described above. With shots=False the play-by-play, by far the
    largest file, is neither downloaded nor read, and the shots table is empty: the ratings need only the other three files."""
    L = LEAGUES[league]
    s = pd.read_parquet(fetch(raw, league, 'sched', y, refresh, settle))
    s = s.drop_duplicates('game_id')
    done = s.status_type_completed.fillna(False).astype(bool)
    games = pd.DataFrame({
        'game_id': _int(s.game_id), 'date': s.game_date.astype(str).str[:10], 'start': s.date.astype(str),
        'phase': np.where(_int(s.season_type, 2) == 3, 'post', 'regular'), 'tournament': (s.type_abbreviation.astype(str) == 'TRNMNT').values,
        'note': _text(s.notes_headline), 'neutral': s.neutral_site.fillna(False).astype(bool).values,
        'conf_game': (s.conference_competition.fillna(False).astype(bool) & (s.type_abbreviation.astype(str) != 'TRNMNT') & ~_conf_tournament(s, y)).values,
        'completed': done.values, 'home_id': _int(s.home_id), 'away_id': _int(s.away_id),
        'home_pts': np.where(done, _int(s.home_score), 0), 'away_pts': np.where(done, _int(s.away_score), 0),
        'ot': np.where(done, np.maximum(_int(s.status_period, L['periods']) - L['periods'], 0), 0),
        'home_rank': _int(_col(s, 'home_current_rank')).where(lambda r: r.between(1, 25), 0), 'away_rank': _int(_col(s, 'away_current_rank')).where(lambda r: r.between(1, 25), 0),
    })[GAME_COLS].sort_values(['date', 'start', 'game_id']).reset_index(drop=True)
    # a completed game with no score, or with a tie, is not a result
    bad = games.completed & ((games.home_pts <= 0) | (games.away_pts <= 0) | (games.home_pts == games.away_pts))
    games.loc[bad, 'completed'] = False

    # the teams, from both sides of the schedule; the newest row for a team wins, so a mid-season change of colors is today's
    sides = []
    for side in ('home', 'away'):
        t = s[[f'{side}_id', f'{side}_abbreviation', f'{side}_short_display_name', f'{side}_display_name', f'{side}_name', f'{side}_color',
               f'{side}_alternate_color', f'{side}_conference_id', 'date']].copy()
        t.columns = ['team_id', 'abbr', 'short', 'name', 'mascot', 'color', 'alt_color', 'conf_id', 'date']
        sides.append(t)
    t = pd.concat(sides).sort_values('date')
    t['team_id'] = _int(t.team_id); t['conf_id'] = _int(t.conf_id)
    conf = t[t.conf_id > 0].groupby('team_id').conf_id.agg(lambda v: int(v.iloc[-1]))
    t = t.drop_duplicates('team_id', keep='last').drop(columns='date')
    t['conf_id'] = t.team_id.map(conf).fillna(0).astype(int)
    for c in ('abbr', 'short', 'name', 'mascot'): t[c] = _text(t[c])
    t['short'] = t.short.where(t.short != '', t.name); t['abbr'] = t.abbr.where(t.abbr != '', t.short.str.upper().str[:4])
    t['color'] = t.color.map(_hex); t['alt_color'] = t.alt_color.map(_hex)
    # Division I: filed under a conference, and with a schedule. ESPN gives a school the conference it is in today, so one that
    # joined Division I later shows up in earlier seasons with a conference and a game or two against Division I teams; it was an
    # opponent from another division then. The count is of scheduled games, played or not, so it holds on a season's first day.
    # Such schools are listed for one to three games in these files; the fewest for a real member is five (Howard in 2020-21,
    # the season cut short by the pandemic).
    listed = pd.concat([_int(s.home_id), _int(s.away_id)]).value_counts()
    t['division'] = np.where((t.conf_id > 0) & (t.team_id.map(listed).fillna(0) >= MIN_GAMES), 'D1', 'other')
    teams = t[t.team_id > 0][TEAM_COLS].sort_values('team_id').reset_index(drop=True)

    confs = conference_names(raw, league, y, refresh, settle)

    ok = set(games[games.completed].game_id)
    tb = pd.read_parquet(fetch(raw, league, 'tbox', y, refresh, settle))
    tov = tb.total_turnovers if 'total_turnovers' in tb.columns else tb.turnovers
    team_box = pd.DataFrame({
        'game_id': _int(tb.game_id), 'team_id': _int(tb.team_id), 'opp_id': _int(tb.opponent_team_id), 'pts': _int(tb.team_score),
        'fgm': _int(tb.field_goals_made), 'fga': _int(tb.field_goals_attempted), 'fg3m': _int(tb.three_point_field_goals_made),
        'fg3a': _int(tb.three_point_field_goals_attempted), 'ftm': _int(tb.free_throws_made), 'fta': _int(tb.free_throws_attempted),
        'oreb': _int(tb.offensive_rebounds), 'dreb': _int(tb.defensive_rebounds), 'tov': _int(tov).where(_int(tov) > 0, _int(tb.turnovers)),
        'ast': _int(tb.assists), 'stl': _int(tb.steals), 'blk': _int(tb.blocks), 'pf': _int(tb.fouls)})[TBOX_COLS]
    team_box = team_box[team_box.game_id.isin(ok)].drop_duplicates(['game_id', 'team_id']).reset_index(drop=True)

    b = pd.read_parquet(fetch(raw, league, 'box', y, refresh, settle))
    b = b[(b.did_not_play.fillna(False) == False) & (pd.to_numeric(b.minutes, errors='coerce').fillna(0) > 0) & b.athlete_id.notna()]
    player_box = pd.DataFrame({
        'game_id': _int(b.game_id), 'team_id': _int(b.team_id), 'athlete_id': _int(b.athlete_id), 'name': _text(b.athlete_display_name),
        'pos': b.athlete_position_abbreviation.fillna('').astype(str), 'jersey': b.athlete_jersey.fillna('').astype(str),
        'starter': b.starter.fillna(False).astype(bool).values, 'min': _int(b.minutes), 'pts': _int(b.points), 'fgm': _int(b.field_goals_made),
        'fga': _int(b.field_goals_attempted), 'fg3m': _int(b.three_point_field_goals_made), 'fg3a': _int(b.three_point_field_goals_attempted),
        'ftm': _int(b.free_throws_made), 'fta': _int(b.free_throws_attempted), 'oreb': _int(b.offensive_rebounds), 'dreb': _int(b.defensive_rebounds),
        'ast': _int(b.assists), 'stl': _int(b.steals), 'blk': _int(b.blocks), 'tov': _int(b.turnovers), 'pf': _int(b.fouls)})[PBOX_COLS]
    player_box = player_box[player_box.game_id.isin(ok)].drop_duplicates(['game_id', 'team_id', 'athlete_id']).reset_index(drop=True)

    if not shots:
        return Season(y, games, teams, confs, team_box, player_box, pd.DataFrame({c: [] for c in SHOT_COLS}))
    # Shots. ESPN's raw location is in feet: x across the court (0 to 50), y from the hoop toward midcourt (the hoop is at y = 0,
    # behind it is negative). A location off the court (ESPN writes -214748340 when it has none) is left out.
    p = pd.read_parquet(fetch(raw, league, 'pbp', y, refresh, settle), columns=['game_id', 'type_text', 'text', 'scoring_play', 'score_value',
                                                                         'coordinate_x_raw', 'coordinate_y_raw', 'team_id', 'athlete_id_1'])
    p = p[p.type_text.isin(SHOT_TYPES) & p.team_id.notna()]
    x = pd.to_numeric(p.coordinate_x_raw, errors='coerce'); yy = pd.to_numeric(p.coordinate_y_raw, errors='coerce') + HOOP
    p = p[x.between(0, 50) & yy.between(0, 94)]
    text = p.text.fillna('').astype(str).str.lower()
    shots = pd.DataFrame({
        'game_id': _int(p.game_id), 'team_id': _int(p.team_id), 'athlete_id': _int(p.athlete_id_1),
        'x': pd.to_numeric(p.coordinate_x_raw).astype(float).values, 'y': (pd.to_numeric(p.coordinate_y_raw) + HOOP).astype(float).values,
        'made': p.scoring_play.fillna(False).astype(bool).values, 'three': (text.str.contains('three point') | (_int(p.score_value) == 3)).values})[SHOT_COLS]
    return Season(y, games, teams, confs, team_box, player_box, shots[shots.game_id.isin(ok)].reset_index(drop=True))
