# NBA Lineup Optimizer

Put any five NBA players on the court and see how good they are together, who should come in for whom, and how a team should split its 48 minutes.

The ratings come from every possession since 2015, 2.9 million in all, and say how sure they are. The best five is found exactly, not approximately. The model was tested on games it had never seen.

![The home page: the best five of the league today, each with the last 400 shots](docs/home.png)

## What it does

| View | Question it answers |
| --- | --- |
| **Home** | Which five would be the best in the league today, and why are they not simply the five best players? |
| **Lineup** | How good is this five, how sure is that, what does each player add, and which swap would help most? |
| **Rotation** | How should this team split 48 minutes, within the minutes that coaches really use, and what is one more minute of each player worth? |
| **League** | What does every team get out of its players, and what could it get? |
| **Players** | How good is each player at both ends, how sure is that, and how did it change over the years? |
| **Evidence** | How did the model do on games it had never seen, and where should you be careful? |

![Five players on the court with their net rating](docs/lineup.png)

![Who plays when: 48 minutes of the Boston Celtics](docs/rotation.png)

In the app every player also appears with the official portrait, in front of the dots. The portraits belong to the NBA, so they are not part of this repository and not in these pictures. More on that under [credits](#data-and-credits).

## Does it work?

<!-- results -->
| Forecasts from earlier games only |  |
| --- | ---: |
| Correlation between forecast and real margin of a game, 4,410 test games | 0.46 |
| Points delivered for every point promised when a team changes its five | 1.01 ± 0.03 |
| Regular fives that ended inside their 80% range | 76% |
| Games won by the side with the better chance | 67% |
| Lead of the model's favourite five over the one the coach uses most, points per 100 | +1.6 ± 0.7 |
| Lead over the five with the best record so far | +2.7 ± 1.1 |

Test seasons are 2023-24 to 2026-27, the two comparisons at the end use 490 choices since 2017-18. ± is one standard error.
<!-- /results -->

All figures are in [docs/RESULTS.md](docs/RESULTS.md). [docs/METHOD.md](docs/METHOD.md) explains the model, the tests and the limits.

Three things it found on the way:

* **Leads melt.** A side in front plays below its rating, by about 0.4 points per 100 for every point it is ahead. Ignoring this makes the players of good teams look worse than they are.
* **Somebody has to be the first option.** A five without a player who creates the shots falls short of the sum of its players.
* **A hot start of a five is mostly luck.** How far a five has beaten its forecast says almost nothing about its next games.

## Start

You need Python 3.11 or newer.

```bash
git clone https://github.com/midani-47/nba-lineup-optimizer.git
cd nba-lineup-optimizer
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
lineuplab serve
```

The app opens in the browser with the ratings that are part of this repository. To bring them up to date, run `lineuplab update` and reload the page.

| Command | What it does |
| --- | --- |
| `lineuplab serve` | Shows the app at http://127.0.0.1:8630 |
| `lineuplab update` | Fetches the newest games and injuries and refreshes the ratings. The first run downloads about 130 MB |
| `lineuplab train` | Relearns everything from all seasons, repeats every test and writes `docs/RESULTS.md`. About 320 MB of data and a few minutes |
| `lineuplab trials` | Checks whether other model settings would have been better and writes `docs/SETTINGS.md` |
| `lineuplab bundle` | Packs the whole app into `dist/lineup-optimizer.html`, one file that opens with a double click and works offline. Only the portraits need a connection |

Once a new season has started, raise `SEASON` in `src/lineuplab/config.py`, add the season to `TEST_SEASONS`, and run `lineuplab train`.

## How it is built

The model is a Python package with four dependencies (NumPy, pandas, PyArrow, SciPy). It writes four JSON files. The app reads them and does the rest in the browser, in plain JavaScript modules without a framework or a build step. So every five is rated and every rotation is solved on your own computer, while you click. The folder `web` is a static site that any web host can serve.

```
src/lineuplab/
  cli.py           the commands above
  pipeline.py      from source files to the data of the app: update, train, trials
  sources.py       download the source tables, keep checksums
  possessions.py   who was on court for each possession, checked against the official plus-minus
  features.py      what the box score said about each player on a given date
  model.py         the ratings, and what players do to each other
  shots.py         where the players shoot from, for the dots in the app
  optimize.py      best five of a team, best five of the league, best 48 minutes
  minutes.py       how far coaches move minutes in the playoffs
  validate.py      walk-forward tests
  mix.py           does the mix of a five matter beyond its players?
  effects.py       leads and tired legs
  trials.py        would other settings have been better?
  report.py        writes docs/RESULTS.md and the table above
  export.py        writes web/data
web/
  js/engine.js     the model and the optimisers again, for the browser
  js/poster.js     the picture of a player: portrait and shots
  js/*.js          one file per view, plus court, colours, charts and helpers
tests/             both versions of the engine must agree, and the texts of the app must fit the numbers
docs/              method, results, settings
```

## Tests

```bash
pip install -e ".[dev]"
pytest
ruff check .
```

The tests of the browser engine need Node, and some drive the whole app in Chrome. They are skipped where these are missing.

## Data and credits

* Data: SportsDataverse (sportsdataverse.org), CC BY 4.0. [Releases](https://github.com/sportsdataverse/sportsdataverse-data/releases) and [terms of use](https://github.com/sportsdataverse/sportsdataverse-data/blob/main/DATA-USE.md). The terms of the original providers apply to the underlying data.
* Portraits: the official ones of the NBA, to which they belong. The browser of whoever opens the app loads them from nba.com. Without them, for example offline, the shots are drawn on a court instead. `PORTRAITS` in `web/js/poster.js` switches them off for good.
* Typefaces: Noto Serif Display and Archivo, both under the SIL Open Font License, see `web/fonts`.
* This is an independent project. It is not connected to the NBA or its teams.
