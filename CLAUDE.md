# College basketball dashboard: notes for Claude Code

A single-page dashboard for NCAA Division I men's basketball, built from ESPN play-by-play, box scores and schedules (via the
sportsdataverse mirror) and published to GitHub Pages from `docs/` once Pages is switched on. It is a sibling of the NBA dashboard
(`Brandon831/nbaviz`) and keeps its conventions. Read `README.md` first for the full picture; this file is the short operating manual.

## What produces what
- `source_espn.py` is the only module that knows ESPN's file names and column names. `load_season` returns one season as plain
  tables (`Season`: games, teams, confs, team_box, player_box, shots; the column lists at the top of the file are the contract).
  A second source, for a division ESPN does not cover, is a second module with the same function.
- `ratings.py` fits the schedule-adjusted ratings (`fit`) and predicts a game (`predict`). Its constants are set by hand from
  what `rating_test.py` prints.
- `ncaa_build.py` writes `docs/index.html` (the page, with the league table of the season in progress inside it) and, for every
  season shown, `docs/data/<year>/league.json` and one `docs/data/<year>/team-<id>.json` per Division I team (schedule, players,
  shots for and against), which the page fetches when asked.
- `template.html` is the page: HTML, CSS and two inline scripts. The build fills the data marker. The first script, between the
  `MODEL-START` and `MODEL-END` marks, is the arithmetic the page does on the build's numbers (`MODEL.predict`, `MODEL.zone`).
- `static/ratingtest.json` is the last result of `rating_test.py --write`; the About tab quotes it.
- `.github/workflows/update.yml` builds four times a day and on every push to `main`, runs the four checks and publishes only if
  all pass. Its first job asks whether GitHub Pages is switched on and skips everything if it is not. `check.yml` runs the same
  build and checks on every pull request and publishes nothing; keep the two in step.
- `raw/`, `docs/`, `node_modules/` and `__pycache__/` are build output and are listed in `.gitignore`.

## The commands
    pip install -r requirements.txt            # pandas, numpy, pyarrow at exact versions
    npm ci                                     # once: jsdom and @napi-rs/canvas, at the versions in package-lock.json
    python ncaa_build.py --raw raw --out docs/index.html
    python check_build.py docs/index.html       # data integrity, leftover marker, JS syntax, every team file, records, shots
    python check_ratings.py docs/index.html     # the page's MODEL block vs ratings.py on 60 matchups a season (needs node)
    node smoke_test.js docs/index.html          # drives every tab in jsdom; fails on an error or a link whose id is empty
    node render_test.js docs/index.html         # draws the shot chart on a real canvas; fails on NaN in a drawing command
The build shows every season from 2013-14. The first one in a fresh checkout downloads about 200 MB (a few minutes); after that
it takes about a minute plus the download of the season in progress, which `--no-refresh` skips. For work on the page, add
`--seasons 2`: the two newest seasons in ten seconds, and all four checks run on that (its ratings differ a little from the full
build's: each season starts from the one before, and the chain is shorter). Use the full build when `source_espn.py`,
`ratings.py` or `ncaa_build.py` changes.
`node page_shots.js docs/index.html --views team,"#shots?t=130&p=opp"` saves screenshots and prints the errors the page threw; its
options (phone width, dark mode, the reader's team, ESPN refused, a close-up) are at the top of the file. It needs Playwright,
which a cloud session has. `python rating_test.py` tests the ratings on games they have not seen, over every finished season from 2009-10 (a few minutes),
and prints a table and, for each alternative setting, the number of seasons in which it did better.

## Rules
1. `ncaa_build.py`, `template.html` and `check_build.py` change together. A template newer than the build leaves the data marker
   behind and the page is blank; `check_build.py` catches it, but do not commit one without the others.
2. One implementation of each figure. The page works out everything it shows from the files (ranks, per-game numbers, percentages,
   zone totals, the Division I averages, a coming game's margin and chance). Python mirrors only `MODEL.predict`
   (`ratings.predict`), and `check_ratings.py` compares the two. Do not compute a displayed figure in the build as well.
3. The rating constants (`LAMBDA`, `LAMBDA_HOME`, `LAMBDA_PACE`, `CARRY`, `SIGMA` in `ratings.py`) change only on evidence from
   `rating_test.py`, at most once a season, and with `--write` so that the About tab quotes the new result. The evidence is a
   count of seasons and a size, not an average alone: the settings in use were better than the first version's in 17 seasons of
   17 by 0.17 points, and their neighbours are better in about half, which is the sign that there is nothing left to gain.
4. The first weeks of a season are where the ratings break: few games, and the good teams at home to the weak ones. Every Division I
   team is rated from the first day (one that has not played yet at its starting point), and the home edge is pulled toward last
   season's; fitted freely it comes out near 6 where 2.2 is right. `check_build.py` fails on a home edge outside 0 to 6. If that
   trips, the pull is gone; do not widen the range.
5. Nothing about the league is typed in. A team's division is read from the data (a team ESPN files under a conference, with at
   least four games on its schedule that season, is Division I), and so are the conferences, their names and their members,
   season by season. Do not add a list of teams.
6. The source's labels are not always the season's own, and nothing but a count shows it. Before 2013-14 ESPN files many teams
   under a conference they joined later; it types conference-tournament games as tournament games only from 2023-24, and its
   event names also hold venues and television titles; it records no neutral floors before 2007-08 and unsound ones that season;
   a few games are missing altogether. `first` and `rated_from` in `source_espn.py` are set
   by what was measured, and `check_build.py` fails on a season whose teams play their conference games against teams of other
   conferences. Before showing an older season or a new competition, measure these first; a build that passes says only that the
   files agree with each other, not that they agree with what happened.
7. A team is its ESPN id, a number. Names and abbreviations change and are not unique once other divisions are in. An id of zero or
   below is ESPN's for a side of a bracket not yet decided: the build names it "To be decided" and it is never a link.
8. A game against a team from another division counts in the record and nowhere in the ratings, the four factors or the schedule
   strength.
9. In a postseason game ESPN's "rank" is the tournament seed, not the poll rank. The build keeps the two apart (`k` and `sd` in a
   team file's games).
10. A shot's location is the scorer's, in whole feet: `x` across the court (0 to 50), `y` from the hoop toward midcourt (negative
   behind it; add 5.25 for feet from the baseline). Whether it is a three is the scorer's call, never worked out from the location.
11. The page stays small. `index.html` holds the league table of the season in progress and nothing per team or per player; those
   go in the team files. With 365 teams, anything embedded per team is multiplied by 365.
12. `data-team` and `data-pid` make an element a link: page-wide click and key handlers act on them (`data-pid` also needs
    `data-of`, the player's team). Do not put either on a container or a picture; a logo carries `data-tm` for its own bookkeeping.
13. The shot coverage is a tripwire: `check_build.py` fails if the makes in the shot lists and in the box scores differ by more
    than 3% over a season. If it trips, the play-by-play and the box scores have come apart; do not loosen the check.
14. A season has shot charts or it has none (`shots` in its `league.json`, `has` in the page's data). The build reads the
    play-by-play only from `shots_since` on, and a season whose shots are not nearly all located gets no shots at all in its files.
    A view that needs shots has to say why it is empty in a season without them; `smoke_test.js` opens such seasons.
15. A game with no box score (`x` in a team file's games) counts in the record and is in no rating, factor or player figure. Older
    seasons have them; `check_ratings.py` reproduces the schedule strength exactly only because they are marked.
16. The address is the state. A change of tab, team or player sets `S.step` so that the address gets a new step in the browser's
    history (Back returns there); a sort, a filter or a season rewrites the step in place. A new control has to choose one.
17. A place is shared by teams level on the figure (1, 2, 2, 4), everywhere a place is printed. `indexLeague` and `colRank` both do
    it; do not number rows by their position in a sorted list.
18. `raw/` outlives a run (the workflow caches it). A finished season's file is downloaded once more if its copy dates from before
    July of the year the season ended (`source_espn.fetch`, `settle`); keep that when changing how files are fetched.

## Style
- Typographic apostrophes and quotes in text the reader sees. `template.html` is UTF-8 and holds the characters themselves.
- Big Shoulders Display for headlines and large numbers, Source Sans 3 for text; flat panels, 4 px radius, no gradients or shadows;
  gold (`--gold`) only for the active tab, the reader's team and first place. Red is better than average and blue worse,
  everywhere: on a defense's shot chart red is where opponents shoot below the Division I percentage (`zoneTint`'s `flip`).
- Every number shown should be reproducible from the data files; when a figure is quoted in prose, keep the prose dynamic.
- Logos and player photos are ESPN's, fetched by the reader's browser and not stored in the repository. The helpers are in
  `template.html`: `UI.logo(team, px)`, `UI.photo(pid)`, `UI.band(el, pid, team)` for a band in a team's colors, `UI.watermark(team)`
  for the pale logo behind one. Each falls back when ESPN does not answer (a bar in the team's color, no photo), so a new placement
  has to leave the page whole without its picture.
- A band's colors come from `UI.tones`, which makes sure white text reads on it (4.5 to 1). There are 365 pairs of team colors,
  some of them both pale; do not judge a band by one team.
- The shot chart is a half court as it is marked (`drawChart`): the zones are tinted under the court's lines and follow them (the
  lane is the paint zone, the three-point line bounds mid-range), so it reads as a court first. `MODEL.zone` and the shapes
  `drawChart` fills are two statements of the same zones: change them together. Zone labels sit at fixed spots inside their
  zones, and a share line is measured against the room at its spot and left out if it would cross the zone's edge; a new label
  needs its `room`. Check them at 390 px and 320 px after any change to the court. The key under the chart is written by
  `drawChart` from the marks it drew, so the two cannot disagree.
- The canvas reads its colors with `cssVar(name, fallback)`; give every new color a fallback, because the tests have no stylesheet.
- A table cell is shaded by `heat`: in proportion to the distance from the Division I average, full strength only at the column's
  best and worst. Shading by capped standard deviations made the top of the table one flat block; do not go back to it. A column
  with no better end (`d: 0` in `COLS`: pace, schedule) is never red or blue; it gets `dataBar`.
- The Ratings chart (`renderScatter`) is an SVG with the logos laid over it, placed in percentages so it keeps its shape at any
  width. A logo that does not come turns into a dot with the team's name (CSS on `.sc-pt`), in whichever of the team's colors
  shows on the card (`showsOn`). Every click in the chart, on a logo too, goes through the nearest team (`scatNear`) and stops
  there: a logo can cover another team's dot, and what opens has to be the team the note just named. A finger reads on the first
  tap and opens on the second. Only the keyboard uses a logo as a link.
- The Ratings table's headings stay at the top of the window by a copy (`#rt-stick`, `syncHead`), not by `position: sticky` on
  the table: nothing sticks to the window from inside a box that scrolls sideways, which the table's is on a phone. Do not make
  that box scroll up and down as well to get around it; it was tried, and a finger dragged on the table then moved the box and
  not the page. The copy takes its column widths from the table, so anything that changes them has to end in `syncHead`
  (a ResizeObserver on the table does it where the browser has one).
- jsdom has no layout: the smoke test cannot see a width, a scroll position or where a pointer is. Anything that depends on them
  (the headings that stay, the chart's pointer, a table running over its card) has to be driven in a real browser, at 390 px
  with touch as well as at a desk width, before it is called done.
- On a chart, a team color goes on a mark only where it shows (3 to 1 against what is behind it); 365 teams include navy on a
  dark page and white on a light one. Text beside a mark stays in the page's ink.

## Working in a Claude Code cloud session (claude.ai/code)
- `scripts/install_pkgs.sh` runs at session start and installs the Python and Node dependencies; `raw/` starts empty, so the first
  build downloads the source files from the sportsdataverse GitHub releases.
- Serve `docs/` over http (`python -m http.server` inside it, or let `page_shots.js` do it): from `file://` the page cannot fetch
  its team files. A view opens by its address: `#ratings`, `#team`, `#shots`, `#about`, with the state after a question mark
  (`#team?t=130&s=2026`, `#shots?t=130&p=opp&v=shots`, `#ratings?c=7&v=factors`, `#ratings?v=chart`). The reader's team is `localStorage['ncaa-fav']`
  (a team id), read once when the page loads. `window.NCAA_APP` exposes the state and the loaded files.
- Team logos and player photos are fetched by the browser from `a.espncdn.com`. Unless the session's environment allows that host,
  screenshots show color bars and no photos; that is the intended fallback, not a bug.
- Push a branch and open a pull request; `check.yml` tests it, and merging to `main` triggers `update.yml`.

## Once a season
The season in progress is found from the data: `CURRENT` in `ncaa_build.py` is only the earliest it can be, and the build moves on
when the source has games for the next one (`current_season`; `--current` overrides). The ratings of a new season start from the
season before, so nothing has to be reset. By hand, at most once a season: rerun `rating_test.py --write`.

## Before committing
Run the build and all four checks. If a check fails, fix the cause rather than the check. Keep `README.md` current when behavior
changes. For a change to what the page shows, have the `verifier` agent (`.claude/agents/verifier.md`) check it as well: it builds,
runs the checks, looks at screenshots and reports, and changes nothing. Tell it which views the change touches and what to look for.
