"""An invented little league in which the truth is known, so the model can be checked against it."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import pytest

from lineuplab.config import Settings
from lineuplab.features import NAMES, Known
from lineuplab.model import Data, Weights
from lineuplab.possessions import DEF, OFF, group

HOME, LEAD = 0.02, -0.002  # true effects of home court and of every point of lead, per possession
SIGMA2 = 1.36  # variance of the points on one possession

#: Nothing fades and nothing is too old, so the size of every pull is known exactly.
TIMELESS = Settings(half_life_days=1e9, window_days=10**6)


@dataclass
class World:
    data: Data
    known: Known
    weights: Weights
    offence: np.ndarray  # true values, points per possession
    defence: np.ndarray
    end: pd.Timestamp


def simulate(
    seed: int, teams: int = 6, roster: int = 9, games: int = 200, settings: Settings = TIMELESS
) -> World:
    """Games between teams whose players really follow the model: expectation plus own deviation.

    The games are played possession by possession. So the score comes out of the play, the better
    side is usually ahead, and whoever is ahead scores a little less.
    """
    rng = np.random.default_rng(seed)
    players, k = teams * roster, len(NAMES)
    inputs = rng.normal(size=(players, k))
    w_off, w_def = rng.normal(0, 0.003, (2, k))
    offence = inputs @ w_off + rng.normal(0, np.sqrt(SIGMA2 / settings.ridge_offence), players)
    defence = inputs @ w_def + rng.normal(0, np.sqrt(SIGMA2 / settings.ridge_defence), players)

    pair = np.array([rng.choice(teams, 2, replace=False) for _ in range(games)])  # home and away
    date = pd.Timestamp("2026-01-01") + pd.to_timedelta(np.sort(rng.integers(0, 100, games)), unit="D")
    score, plays = np.zeros(games), []  # the score as seen by the home side
    for turn in range(100):
        if turn % 5 == 0:  # new fives in all games
            five = np.sort(rng.random((games, 2, roster)).argsort(axis=2)[:, :, :5], axis=2)
            five = five + roster * pair[:, :, None]
        for side, sign in ((0, 1), (1, -1)):
            attack, defend, lead = five[:, side], five[:, 1 - side], np.clip(sign * score, -25, 25)
            mean = 1.1 + sign * HOME / 2 + LEAD * lead + offence[attack].sum(1) - defence[defend].sum(1)
            luck, three = rng.random(games), 0.12
            pts = np.select([luck < three, luck < three + (mean - 3 * three) / 2], [3.0, 2.0], 0.0)
            play = pd.DataFrame({
                "game_id": np.arange(games), "date": date, "home_off": side == 0,
                "off_team": pair[:, side], "def_team": pair[:, 1 - side], "pts": pts, "lead": lead,
            })  # fmt: skip
            play[OFF], play[DEF] = attack + 100, defend + 100  # ids are not positions
            plays.append(play)
            score = score + sign * pts
    rows = group(pd.concat(plays, ignore_index=True)).assign(season=2026)
    data = Data(rows, np.arange(players) + 100)
    seen = np.bincount(np.hstack([data.attack, data.defend]).ravel(), np.repeat(data.n, 10), players)
    known = Known(date.min(), None, None, inputs, seen, np.full(players, 20.0))
    exact = Weights(np.ones(k), w_off, w_def, HOME, LEAD, np.zeros((2 * k + 2, 2 * k + 2)))
    return World(data, known, exact, offence, defence, date.max() + pd.Timedelta(days=1))


@pytest.fixture(scope="session")
def world() -> World:
    return simulate(1)
