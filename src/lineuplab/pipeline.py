"""From source files to the data of the app: what `update`, `train` and `trials` do."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import effects, export, features, minutes, mix, possessions, report, shots, sources, trials, validate
from .config import FIRST_SEASON, PARAMS, SEASON, SETTINGS, TUNING_SEASONS, WEB_DATA
from .model import Data, Returns, Weights, fit

#: Seasons that can still matter for a rating: the 1500-day window reaches four seasons back.
LIVE_SEASONS = list(range(SEASON - 4, SEASON + 1))
ALL_SEASONS = list(range(FIRST_SEASON, SEASON + 1))


def prepare(seasons: list[int], refresh: bool):
    sources.fetch(seasons, refresh_current=refresh)
    print("Reading possessions ...")
    rows, audits = possessions.load(seasons, SEASON)
    roster = sources.read("roster", SEASON).player_id.to_numpy()
    ids = np.unique(np.concatenate([rows[possessions.OFF + possessions.DEF].to_numpy().ravel(), roster]))
    data = Data(rows, ids)
    games = features.player_games(rows, seasons)
    bios = features.people(ids)
    return data, features.Scout(games, bios, ids), audits


def publish(data: Data, scout: features.Scout, params: dict) -> None:
    """Fit today's ratings and write the app's data."""
    print("Fitting ratings ...")
    weights, returns = Weights.from_dict(params["weights"]), Returns(**params["returns"])
    today = data.rows.date.max() + pd.Timedelta(days=1)
    now = data.season == SEASON
    ratings = fit(data, scout.on(today), weights, today, SETTINGS)
    ratings = ratings.centre(data.attack[now], data.defend[now], data.n[now])
    content = export.league(data, ratings, returns, scout.games, scout.bios, params)
    size = export.write("league.json", content)
    print(f"  web/data/league.json, {size / 1e6:.1f} MB, games through {content['meta']['through']}")
    table = shots.collect(LIVE_SEASONS)
    size = export.write("shots.json", shots.pack(table, content["players"]["id"]))
    print(
        f"  web/data/shots.json, {size / 1e6:.1f} MB, shots equal the box score in "
        f"{shots.agreement(table, scout.games):.2%} of player games"
    )


def update(offline: bool = False) -> None:
    """Fetch the newest games and refresh the ratings with the stored weights."""
    data, scout, _ = prepare(LIVE_SEASONS, not offline)
    publish(data, scout, json.loads(PARAMS.read_text()))


def train(offline: bool = False) -> None:
    """Relearn the weights on all seasons and test the model game block by game block."""
    data, scout, audits = prepare(ALL_SEASONS, not offline)
    print("Walking forward through ten seasons ...")
    walk = validate.walk(data, scout)
    evidence = validate.summarise(walk)
    evidence["audits"] = audits
    evidence["habits"] = minutes.habits(ALL_SEASONS[:-1]) | minutes.breaks(ALL_SEASONS[:-1])
    print("Testing the mix of a five, leads and tired legs ...")
    evidence |= mix.evidence(walk, data, scout) | effects.evidence(walk, data.rows)
    params = {
        "weights": walk.weights.to_dict(), "returns": walk.returns.to_dict(),
        "margin_sd": evidence["win"]["sd"], "habits": evidence["habits"], "fatigue": evidence["fatigue"],
    }  # fmt: skip
    PARAMS.write_text(json.dumps(params, indent=1))
    export.write("evidence.json", evidence)
    export.write("history.json", export.history(walk.history))
    report.write(json.loads((WEB_DATA / "evidence.json").read_text()))  # exactly what the app shows
    data, scout, _ = prepare(LIVE_SEASONS, False)  # exactly as `update` does it
    publish(data, scout, params)


def compare() -> None:
    """Check on the tuning seasons whether other settings would have been better."""
    data, scout, _ = prepare(list(range(FIRST_SEASON, TUNING_SEASONS[-1] + 1)), False)

    def run(settings):
        own = features.Scout(scout.games, scout.bios, scout.ids, settings)
        return validate.walk(data, own, settings, log=lambda *_: None).rows

    print("Walking forward once per trial ...")
    explained = validate.game_score(run(SETTINGS).query("season in @TUNING_SEASONS"), "full")["gain"]
    trials.write(trials.compare(run), explained)
