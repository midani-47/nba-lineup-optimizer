"""Would other settings have been better? Each one is varied by a factor of about two.

Every trial is a complete walk-forward run, and only the tuning seasons are used. The trials are
compared on the same possessions, all with the effect of the score from the run with the settings
in use: its estimate moves with the settings, and the question here is how well players are rated.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import numpy as np
import pandas as pd

from .config import ROOT, SETTINGS, TUNING_SEASONS, Settings
from .report import pm, span, table

TARGET = ROOT / "docs" / "SETTINGS.md"


def _padding(factor: float) -> dict:
    names = ("pad_possessions", "pad_threes", "pad_twos", "pad_free_throws")
    return {name: factor * getattr(SETTINGS, name) for name in names}


TRIALS = {
    "Half-life of 365 days instead of 600": {"half_life_days": 365.0},
    "Half-life of 900 days": {"half_life_days": 900.0},
    "Window of 1,000 days instead of 1,500": {"window_days": 1000},
    "Window of 2,500 days": {"window_days": 2500},
    "Pull on offence 10,000 instead of 20,000": {"ridge_offence": 10000.0},
    "Pull on offence 40,000": {"ridge_offence": 40000.0},
    "Pull on defence 2,500 instead of 5,000": {"ridge_defence": 2500.0},
    "Pull on defence 10,000": {"ridge_defence": 10000.0},
    "Shrinkage of the box-score weights 100 instead of 1,000": {"ridge_weights": 100.0},
    "Shrinkage of the box-score weights 10,000": {"ridge_weights": 10000.0},
    "Half of the padding in all rates": _padding(0.5),
    "Twice the padding": _padding(2),
    "New players adjusted for half as long": {"new_player_possessions": 1500.0},
    "New players adjusted for twice as long": {"new_player_possessions": 6000.0},
}


def compare(run: Callable[[Settings], pd.DataFrame], log=print) -> list[dict]:
    """Gain of every trial over the settings in use. `run` gives the rows of a walk."""

    def rows(changes: dict) -> pd.DataFrame:
        r = run(replace(SETTINGS, **changes))
        return r[r.season.isin(TUNING_SEASONS)].set_index("row")

    base = rows({})
    usual, out = (base.observed - base.full) ** 2, []
    for name, changes in TRIALS.items():
        trial = rows(changes).reindex(base.index)
        miss = (base.observed - (trial.full - trial.score + base.score)) ** 2
        by_game = (base.n * (usual - miss)).groupby(base.game_id).sum() / 10  # as in `game_score`
        gain = float(by_game.sum() / base.n.sum())
        se = float(np.sqrt(((by_game - by_game.mean()) ** 2).sum()) / base.n.sum())
        out.append({"name": name, "gain": gain, "se": se})
        log(f"  {name}: {pm(gain, se, 3)}")
    return out


def write(trials: list[dict], explained: float) -> None:
    text = "\n\n".join([
        "# Settings",
        "Written by `lineuplab trials`. Each setting of the model is changed by a factor of about two and "
        f"the walk-forward test is run again on the tuning seasons, {span(TUNING_SEASONS)}. "
        "[METHOD.md](METHOD.md) explains the settings.",
        "The number is the gain over the settings in use, in thousandths of squared points per possession. "
        f"For comparison: the whole model gains {explained:.2f} over a forecast that knows only season "
        "level and score. Negative means that the settings in use are better.",
        table(["Trial", "Gain"], [[t["name"], pm(t["gain"], t["se"], 3)] for t in trials]),
    ])  # fmt: skip
    TARGET.parent.mkdir(exist_ok=True)
    TARGET.write_text(text + "\n", encoding="utf-8")
    print(f"  {TARGET.relative_to(ROOT)}")
