# College basketball dashboard

A single-page dashboard for NCAA Division I men's basketball: every team rated with its schedule allowed for, a page for each team,
and shot charts for every team and player. It is built from ESPN's play-by-play, box scores and schedules, as the
[sportsdataverse](https://github.com/sportsdataverse/sportsdataverse-data) project republishes them every day, and it is a sibling of
the NBA dashboard (`Brandon831/nbaviz`): the same look, the same way of building, the same kind of checks.

**Status: a first version.** Three views and an About tab, every season from 2013-14, men only. The repository is private and
nothing is published yet; "Publishing" below says what it takes. "What is not here yet" lists what the NBA dashboard has and this
does not.

## What the page shows

- **Ratings.** All of Division I (365 teams in 2025-26) in one sortable table: record, conference record, and each team's net,
  offense and defense rating in points per 100 possessions, its pace and the strength of its schedule so far. A second set of
  columns has the four factors, for and against. A menu narrows the table to one conference, a box filters by name. The number at
  the left is always the team's place by net rating in all of Division I. A cell is red on the better side of the Division I
  average and blue on the worse, deepest for the column's best and worst; pace and schedule, which have no better end, carry a
  bar that is longer the higher the figure instead. The headings stay at the top of the window while the page scrolls, on a
  phone too. "Chart" draws the same teams as a picture, offense across and defense up, with lines of equal net rating: the 25
  best are picked out (10 on a phone), or the teams the conference menu and the name box leave, each with its logo where there
  is room and as a dark dot where there is not, and the reader's team is ringed in gold. Pointing at a team reads it and a click
  opens it; on a touch screen the first tap reads and the second opens.
- **Team.** One team in one season: a band in its colors with its next game and the chance to win it, its ratings with its place
  in each and the same figures a season earlier, the four factors with a bar from the middle team of Division I to this team's
  place, where its shots come from and how opponents shoot against it, its players per game, and its schedule: results, and for
  games still to come the chance to win and the margin the ratings expect, which add up to a projected record. Each game has a
  bar for its margin, a win to the right and a loss to the left, outlined for a game still to come. The next game is the first
  one without a result from today on, so a game whose result has not arrived yet is not announced as still to come.
- **Shot Charts.** A team's shots, its opponents' shots, or one player's, on a half court drawn as it is marked. By zone: ten zones
  that follow the court's own lines (the rim, the paint, mid-range and above the break each in three parts, the two corners), each
  with its percentage and its share of the shots, colored against the Division I percentage from the same zone. Or as a shot map:
  one player's shots one by one, made and missed, or a whole team's as how many came from each square foot, the dot growing with
  the count up to the team's busiest square foot. A zone's share is left off the chart where it would not fit its zone (a phone's
  corners, mostly); the table beside it always has it. Red is always the
  better side for the team on show, so on a defense it marks where opponents shoot below the average.
- **About.** Where the data comes from, how the ratings work, and how well they predicted games they had not seen.

The reader can mark one team as theirs (the star on the Team tab). It is kept in the browser, its row is gold on Ratings, and the
Team and Shot Charts tabs open on it. Every view has an address (`#team?t=130&s=2026`), and moving to another tab, team or player
adds a step to the browser's history, so Back works. A season that does not have the team or player asked for shows another, says
so, and brings the one asked for back when the season changes to one that has it.

## Running it

    pip install -r requirements.txt
    npm ci
    python ncaa_build.py --raw raw --out docs/index.html
    python check_build.py docs/index.html
    python check_ratings.py docs/index.html
    node smoke_test.js docs/index.html
    node render_test.js docs/index.html
    cd docs && python -m http.server        # then open http://localhost:8000

The first build downloads about 200 MB into `raw/` (3 to 6 MB for each season, and up to 90 MB more for each season with shot
locations) and takes a few minutes. Later builds take about a minute plus a fresh download of the season in progress; `--no-refresh` uses the
copy already in `raw/`. For work on the page, `--seasons 2` builds the two newest seasons in ten seconds, and every check runs on
that; its ratings differ a little from the full build's, because each season starts from the one before and the chain is shorter. The page has to be opened from a web address, not from the file: it fetches each team's file when asked.

| Option | What it does |
|---|---|
| `--raw DIR` | where the source files are kept between runs |
| `--out FILE` | the page; the data files go in `data/` beside it |
| `--since YEAR` | the first season to show, as the year it ends (default 2014, and no earlier: see "How far back it goes") |
| `--seasons N` | or: how many seasons to show, ending with the one in progress |
| `--current YEAR` | the season in progress, as the year it ends, if the build should not find it itself |
| `--no-refresh` | do not download the season in progress again |
| `--league mbb` | which competition; `mbb` is the only one built so far |

## How it is put together

| File | What it is |
|---|---|
| `source_espn.py` | The only module that knows ESPN's file and column names. `load_season` returns one season as six plain tables. |
| `ratings.py` | The schedule-adjusted ratings: `fit` and `predict`, and the constants they use. |
| `ncaa_build.py` | Reads the seasons, fits the ratings, writes the page and the data files. |
| `template.html` | The page: HTML, CSS and two inline scripts. |
| `check_build.py`, `check_ratings.py`, `smoke_test.js`, `render_test.js` | The four checks. |
| `rating_test.py` | Tests the ratings on games they have not seen. Run by hand. |
| `static/ratingtest.json` | The last result of that test, which the About tab quotes. |
| `page_shots.js` | Screenshots of the built page, for a person or the verifier agent. |
| `.github/workflows/` | `check.yml` (every pull request) and `update.yml` (the scheduled build and publish). |
| `CLAUDE.md`, `.claude/` | The operating manual for Claude Code, the session-start hook and the `verifier` agent. |

### Why the page is in pieces

The NBA dashboard is one file with 30 teams in it. Division I has 365 teams, about 6,300 games and 740,000 shots a season, so the
page carries only the league table of the season in progress (about 240 KB with the page itself) and everything else is fetched
when asked for:

    docs/index.html                     the page, with the league table of the season in progress
    docs/data/<year>/league.json        a season's league table: the model, the conferences, every team's ratings and four factors,
                                        and Division I's shots on a one-foot grid
    docs/data/<year>/team-<id>.json     one team: its games, its players' totals, its shots and its opponents' shots (about 35 KB
                                        for a full season)

The 14 seasons from 2013-14 are 4,999 files and 41 MB: a season with shots is about 14 MB, one without about 2. A team is its ESPN
id, a number.

### The tables every source returns

`source_espn.py` turns ESPN's files into six tables, and the rest of the build reads only those. The column lists at the top of the
file are the contract.

| Table | One row per | Notes |
|---|---|---|
| `games` | game | date, site, whether it counts in the conference standings, whether it is postseason, the score, overtimes, poll ranks |
| `teams` | team seen that season | names, colors, conference, and `division`: `D1` or `other` |
| `confs` | conference | its name and short name |
| `team_box` | team per finished game | the box score totals the ratings and four factors use |
| `player_box` | player who played, per game | the usual box score line |
| `shots` | field-goal attempt with a location | shooter, location in feet, made or missed, two or three |

**Division II and the rest.** ESPN covers every game that involves a Division I team and nothing else: a school from another
division appears only as an opponent, a few times a season (363 such schools in 2025-26, all but eight of them in fewer than five
games). So there
is no Division II here, and adding it means a second source. The seam for it is this module: a second file with the same
`load_season` that returns the same six tables, with `division` set to what it covers, and the build does not need to know which
source filled them. The women's game is a smaller step: ESPN publishes it in the same layout, and `LEAGUES['wbb']` in
`source_espn.py` names its files, but it has not been built or tested.

## How far back it goes

Measured in December 2026 by running the build's own reader over every file the source has:

| Seasons | Box scores | Conferences | Neutral floors | Shot locations |
|---|---|---|---|---|
| 2002-03, 2003-04 | none | | | none |
| 2004-05 | 86% of games | not the season's own | not recorded | none |
| 2005-06, 2006-07 | 95 to 96% | not the season's own | not recorded | none |
| 2007-08 to 2012-13 | 99 to 100% | not the season's own | recorded | none |
| 2013-14 to 2023-24 | 99 to 100% | the season's own | recorded | 6 to 14% of shots |
| 2024-25 | 100% | the season's own | recorded | 27% of shots |
| 2025-26 on | 100% | the season's own | recorded | 100% |

**The page starts at 2013-14** (`first` in `source_espn.py`), the first season in which ESPN's files give each team the conference
it was in that season. Before that ESPN has no group for five conferences (Big South, Ohio Valley, Southland, Summit, Great West)
and files 15 to 41 of their teams a season under a conference they joined years later: Murray State is in the Missouri Valley in
2005-06, sixteen years early. Conference tables and conference records would be wrong for those teams, so those seasons are left
out, and `check_build.py` fails on a season in which teams play their conference games against teams of other conferences.
The first draft of this work started at 2005-06, where the box scores begin, and an independent review caught it.

**The ratings are fitted from 2008-09 and tested from 2009-10** (`rated_from`): a rating needs box scores and to know where a game
was played, not what conference a team is in, so `rating_test.py` uses the seasons before 2013-14 as well. It stops at 2008-09
because neutral floors are not recorded before 2007-08, and in 2007-08 every game with an event name is marked neutral, about 190
of them in the home side's own building.

**Shot charts start at 2025-26** (`shots_since`), the first season in which every shot is located. Before that ESPN located a small
sample of shots, which would mislead more than it showed: a season has shot charts or it has none. The build does not read the
play-by-play of the earlier seasons at all, which is why they cost 3 to 6 MB each to download and not 100. Substitutions also begin
in 2024-25 (a quarter of games), so on/off and lineup figures could never go further back than that.

Three more things about older seasons:

- **Division I is read from the data**: a team ESPN files under a conference, with at least four games on its schedule that
  season. ESPN gives every school the conference it is in today, so a school that joined Division I later turns up in earlier
  seasons with a conference and one to three games; it was an opponent from another division then. The fewest for a real member
  is five (Howard in 2020-21, the season cut short by the pandemic).
- **A conference game is one that counts in the standings**, which leaves out the conference tournament and early-season events
  in which two members of a conference happen to meet. From 2023-24 ESPN types every such game as a tournament game, and that is
  trusted. Before that they are told only by carrying their event's name, and a name alone is not enough, because ESPN also puts
  venues and television titles there (Clemson's 2015-16 home games are all named "AT GREENVILLE SC"). So in those seasons a named
  game that ESPN flags as a conference game is left out in two cases (`_conf_tournament` in `source_espn.py`):
  - it is played from February 25 on, and its event has at least three such games or is called a playoff, tournament or
    championship;
  - it is played before February 25 on a neutral floor, and is before January 1 or in an event with at least three such games.

  Thirty-three conference records checked against the seasons themselves all come out right, and every conference's wins equal
  its losses in every season. Three things remain:
  - one game of December 2021 between two conference members on a neutral floor is left out and counted;
  - a forfeit is not a result here (ESPN records it as 2-0), so where a conference counted forfeits a record is short: 17 games,
    most of them in 2021-22 and 2022-23;
  - a meeting of two conference members that was scheduled as a non-conference game is counted, because ESPN flags any game
    between two members. It is rare: four teams are a game over their conference's schedule in 2022-23.
- **A few games are missing from the source altogether.** Two of the nineteen champions from 2006 to 2025 are a game short of
  their real record (Kansas in 2007-08, Villanova in 2015-16). Nothing here can recover them.

Conferences are named as ESPN names them today; where it leaves one unnamed in a season, the name comes from the nearest season
that has it. Its group for teams in no conference is "Independents".

## The ratings

With 365 teams and schedules that barely overlap, points scored and allowed say as much about who a team played as about the team.
So each team gets an offense and a defense rating, in points per 100 possessions against an average Division I team on a neutral
floor, fitted to every game between two Division I teams at once:

    points per 100 possessions by A against B  =  average + offense(A) - defense(B) + home edge

and a pace rating the same way. The net rating is offense plus defense.

- A possession is counted from the box score: field-goal attempts, less offensive rebounds, plus turnovers, plus 0.475 of
  free-throw attempts; a game uses the average of the two teams' counts.
- Every offense and defense rating is pulled toward a starting point with the weight of 300 possessions (about four games), so a
  team that has played three games is not rated on three games alone.
- The starting point is 80% of the team's rating the season before. That is why the build reads one season more than it shows.
  A team that has not played yet is rated at its starting point; a team with no season before starts at average.
- The home edge is pulled toward last season's. In November the good teams are at home to the weak ones, and a home edge fitted
  freely takes the credit: in the first week of 2026-27 it came out at 6.1 points per 100 possessions each way, against 2.2 for the
  whole of the season before. With the pull it is 2.5.
- Pace is pulled toward the average pace with the weight of three games and carries nothing over.
- A new season starts from last season's league average and pace as well, with next to no weight: it matters only before the
  season's first games.
- A game against a team from another division counts in the record and nowhere in the ratings.
- An upcoming game's margin is the difference in net ratings at the two teams' pace, plus the home edge; the chance to win treats
  final margins as spread about that by 11.4 points.

### How well they predict

`rating_test.py` fits the ratings on the games before each of six dates in a season and asks for the margin of every game from
that date to the next: November 1, when nothing has been played and the starting point is all there is, then November 15,
December 1, January 1, February 1 and March 1. Each season starts from the one before, as the build chains them. Over the seventeen
seasons from 2009-10 to 2025-26 that is 92,284 games, none asked about twice (run on December 10, 2026; it takes about three
minutes):

| Method | Average miss, points | Winner picked |
|---|---|---|
| These ratings | 8.95 | 72.5% |
| Points per 100 possessions, schedule ignored | 11.95 | 68.4% |
| No rating: the home team by the usual edge | 11.60 | 61.7% |

The miss is 10.35 points on November 1, 9.59 in the second half of November, 9.09 in December and 8.55 by March.

The settings were chosen from that test, and it counts seasons, not only an average: a difference that shows in every season and
is large enough to see is worth acting on.

- **The first version's settings** (a pull of 150 possessions, half carried over) were chosen on three seasons. On seventeen they
  are worse in all seventeen, by 0.17 points on average. Hence the change.
- **Nothing carried over**, with the same pull, is worse in all seventeen, by 0.62.
- **The neighbours are level.** A pull of 450 is better in 8 seasons of 17, by nothing on average; carrying everything over is
  better in 5. The pull and the carry-over sit on a flat top.
- **The pull on the home edge** is worth 0.03 points and is better in 16 seasons of 17. It is there for the first week, when a
  freely fitted home edge is two to three times too large. A pull four times as heavy is better in 14 seasons of 17, by 0.001
  points: consistent, and far too small to act on.

Rerun the test before changing a constant (`--seasons 2025 2026` for a quick look), with `--write` so that the About tab quotes
the new result.

## The checks

The scheduled build publishes only if all four pass, and `check.yml` runs the same four on every pull request.

| Check | What it fails on |
|---|---|
| `check_build.py` | The data marker left in the page; a script that does not parse; a team with no file; a record that its games do not add up to; a result one team has and its opponent does not; a shot off the court; ratings that are not centered; shot lists and box scores more than 3% apart; players' points and final scores apart; a season whose teams play their conference games against teams of other conferences. |
| `check_ratings.py` | The page's arithmetic (`MODEL.predict`) and `ratings.py` disagreeing on any of 60 matchups a season; settings in the files that are not the ones `ratings.py` has now; a square of the shot grid that falls in no zone; schedule strength that cannot be worked out again from the team files. |
| `smoke_test.js` | A script error, a rejected promise, text that reads NaN or undefined, or a link with an empty id, anywhere in a walk through every tab, every season, sort and menu, team pages in each season (with and without shot charts), players' charts, the search box, the keyboard, Back and the address bar. |
| `render_test.js` | A drawing command with NaN or Infinity in it (a browser skips those in silence), a chart with nothing drawn, or a blank picture, in eight states of the shot chart drawn on a real canvas. |

## Publishing

Nothing is published yet. `update.yml` is in place and runs four times a day, but its first job asks GitHub whether Pages is
switched on, and until it is, the build is skipped: no failed runs, and almost no Actions minutes used.

To publish:

1. Make the repository public (Settings > General > Danger Zone > Change visibility). GitHub Pages on a free plan is only offered
   for a public repository; on a paid plan the repository can stay private.
2. Switch Pages on: Settings > Pages > Source: **GitHub Actions**.
3. Run the workflow once by hand (Actions > "Update the college basketball dashboard" > Run workflow), or wait for the next
   scheduled run. The page appears at `https://<owner>.github.io/ncaaviz/`.

Nothing in the repository has to change. A public repository also gets unlimited Actions minutes, where a private one on a free
plan has a monthly allowance that the pull-request checks draw on.

### What the scheduled build keeps between runs

`raw/` is cached, so only the season in progress is downloaded each time. Two details keep that from going stale. The month is in
the cache's key, because a cache is written once and never again under the same key. And the build downloads a finished season once
more if its copy dates from before July of the year the season ended (`source_espn.fetch`), so the season that has just ended is
not left as it stood on the day its copy was made.

## What is not here yet

Compared with the NBA dashboard:

- **Today**: last night's results and tonight's games. With 60 games on a busy night it needs a way to choose (ranked teams, one
  conference, the reader's team).
- **League leaders and a players table** across all of Division I (about 5,000 players a season, so it needs its own files).
- **On/off and lineup figures.** The play-by-play has substitutions in every game from 2025-26, so they can be rebuilt from
  there; it has not been tried.
- **Projections**: the conference races and the tournament field. The ratings already give a projected record on each team's page.
- **Awards.** The NBA ladders are fitted to NBA voting and do not carry over.
- **The page's colors following the reader's team**, and a masthead picture.
- **Seasons before 2013-14.** The box scores go back to 2005-06 and the ratings can be fitted from 2007-08, but ESPN's conferences
  for those seasons are not the seasons' own (above). They could be shown with the affected teams' conferences marked as not
  recorded.
- **A copy of the source files** in a release of this repository, as the NBA dashboard keeps, in case the source withdraws them.
- **An injury report.** ESPN publishes none for college teams.

## Rolling over to a new season

Nothing to do. `CURRENT` in `ncaa_build.py` is the earliest the season in progress can be; from mid-October the build asks the
source whether the next season has games, and moves on when it does. A new season's ratings start from the one before. At most once
a season, by hand: `python rating_test.py --write`.
