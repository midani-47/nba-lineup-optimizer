"""What else moves the score: leads and tired legs.

Both change from one possession to the next, so they are measured on single possessions and
not on the grouped table that the ratings are fitted on. The question is always the same:
do the misses of the walk-forward forecasts depend on it?

* Leads melt. The side in front does worse than its rating says, the more so the further it
  is ahead. The model corrects for this.
* Tired legs. The ratings know nothing about fatigue, and a suggested rotation gives good
  players more minutes than they are used to. The effect is small and uncertain, so it is
  shown but not subtracted.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import sources
from .config import MAX_LEAD, TEST_SEASONS, TUNING_SEASONS
from .possessions import AWAY, DEF, EVENT_COLUMNS, HOME, OFF, attribute, final_games, prepare_events
from .validate import Walk

KEYS = ["game_id", "home_off", "decided", *OFF, *DEF]
REST = 0.75  # minutes away from the court that end a stretch; half-time always does


def single_possessions(season: int) -> pd.DataFrame:
    """One line per possession: the ten players, the score and how much both fives had played."""
    e, ten = prepare_events(
        sources.read("events", season, EVENT_COLUMNS),
        sources.read("on_court", season, ["game_id", "order_index", *HOME, *AWAY]),
        final_games(sources.read("schedule", season)),
    )
    p = attribute(e, ten, sources.read("possessions", season))
    before = np.where(p.period <= 4, (p.period - 1) * 12, 48 + (p.period - 5) * 5)
    length = np.where(p.period <= 4, 12, 5)
    p["at"] = before + length - p.left / 60
    p = p.sort_values(["game_id", "at"], kind="stable").reset_index(drop=True)
    until = p.groupby(["game_id", "period"])["at"].shift(-1).fillna(pd.Series(before + length, index=p.index))
    spent = (until - p["at"]).clip(0, 2.5)

    size = len(p)
    long = pd.DataFrame({
        "pos": np.repeat(np.arange(size), 10), "game": np.repeat(p.game_id.to_numpy(), 10),
        "player": p[OFF + DEF].to_numpy().ravel(), "at": np.repeat(p["at"].to_numpy(), 10),
        "spent": np.repeat(spent.to_numpy(), 10),
        "half": np.repeat(np.maximum(p.period.to_numpy() - 1, 0) // 2, 10),
    })  # fmt: skip
    long = long.sort_values(["game", "player", "pos"], kind="stable")
    one = long.groupby(["game", "player"], sort=False)
    long["played"] = one.spent.cumsum() - long.spent
    away = long["at"] - (one["at"].shift() + one.spent.shift())
    long["stretch_no"] = (away.isna() | (away > REST) | (one.half.shift() != long.half)).cumsum()
    long["stretch"] = long.groupby("stretch_no").spent.cumsum() - long.spent

    # usual minutes: the player's last ten games before this one
    total = one.spent.sum().rename("total").reset_index().sort_values(["player", "game"])
    total["usual"] = total.groupby("player").total.transform(
        lambda t: t.shift().rolling(10, min_periods=3).mean()
    )
    long = long.merge(total[["game", "player", "usual"]], on=["game", "player"], how="left")
    long["extra"] = long.played - long.usual * np.minimum(long["at"], 48) / 48

    side = p[OFF].to_numpy()[long.pos.to_numpy()]
    attacks = (side == long.player.to_numpy()[:, None]).any(axis=1)
    for name in ("extra", "stretch", "usual"):
        value = long[name].to_numpy()
        for end, own in (("off", attacks), ("def", ~attacks)):
            p[f"{name}_{end}"] = np.bincount(long.pos.to_numpy()[own], value[own], size) / 5
    return p.drop(columns=["left"]).assign(season=season)


def regress(x: np.ndarray, miss: np.ndarray, game: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Least squares with standard errors that treat games, not possessions, as independent."""
    inverse = np.linalg.pinv(x.T @ x)
    b = inverse @ (x.T @ miss)
    rest = miss - x @ b
    number = pd.factorize(game)[0]
    score = np.column_stack([np.bincount(number, x[:, j] * rest) for j in range(x.shape[1])])
    return b, inverse @ (score.T @ score) @ inverse


def fatigue(table: pd.DataFrame) -> dict:
    """Points per 100 possessions that a five loses with every extra minute already played."""
    slot = np.minimum(table["at"] // 2, 24).astype(int)
    named = ["extra_off", "extra_def", "stretch_off", "stretch_def", "usual_off", "usual_def", "lead"]
    x = np.column_stack([
        table[named].to_numpy(float), pd.get_dummies(slot).to_numpy(float),
        pd.get_dummies(table.kind, drop_first=True).to_numpy(float),
    ])  # fmt: skip
    b, cov = regress(x, table.miss.to_numpy(), table.game_id)
    # own attack minus what the opponents score against tired defenders
    return {
        "per_minute": float(b[0] - b[1]), "se": float(np.sqrt(cov[0, 0] + cov[1, 1] - 2 * cov[0, 1])),
        "possessions": int(len(table)),
    }  # fmt: skip


def melting(table: pd.DataFrame) -> list[dict]:
    """How the side in front does against its rating, by the size of its lead: attack minus defence."""
    size, out = table.lead.abs(), []
    steps = [*range(0, MAX_LEAD - 3, 3), MAX_LEAD - 1, MAX_LEAD]  # the last group: every lead from 25 on
    for low, high in zip(steps[:-1], steps[1:], strict=True):
        here = table[(size > low) & (size <= high)]
        ahead, behind = here.miss[here.lead > 0], here.miss[here.lead < 0]
        out.append({
            "from": low + 1, "to": high if high < MAX_LEAD else None, "lead": float(here.lead.abs().mean()),
            "net": float(ahead.mean() - behind.mean()),
            "se": float(np.sqrt(ahead.var() / len(ahead) + behind.var() / len(behind))),
            "possessions": int(len(here)),
        })  # fmt: skip
    return out


def per_point(table: pd.DataFrame) -> dict:
    """The same as one slope: points per 100 for every point that the attacking side is ahead."""
    x = np.column_stack([np.ones(len(table)), table.lead.to_numpy()])
    b, cov = regress(x, table.miss.to_numpy(), table.game_id)
    return {"slope": float(b[1]), "se": float(np.sqrt(cov[1, 1]))}


def evidence(walk: Walk, possessions: pd.DataFrame) -> dict:
    """Measure both effects on every possession that the walk-forward test has predicted."""
    forecast = possessions.iloc[walk.rows.row.to_numpy()][KEYS].reset_index(drop=True)
    forecast["even"] = (walk.rows.full - walk.rows.score).to_numpy()  # what it would be at a level score
    parts = []
    for season in sorted(walk.rows.season.unique()):
        p = single_possessions(int(season)).merge(forecast, on=KEYS, how="inner")
        parts.append(p.assign(miss=100 * p.pts - p.even).drop(columns=[*OFF, *DEF]))
    table = pd.concat(parts, ignore_index=True)
    fresh = table[~table.decided].dropna(subset=["extra_off", "extra_def"])
    weights = walk.weights

    def of(t, seasons):
        return t[t.season.isin(seasons)]

    return {
        "leads": {
            "per_point": 100 * weights.lead, "se": 100 * float(np.sqrt(weights.cov[-1, -1])),
            "most": MAX_LEAD,
            "curve": melting(table), "all": per_point(table),
            "tuning": per_point(of(table, TUNING_SEASONS)), "test": per_point(of(table, TEST_SEASONS)),
        },
        "fatigue": {
            "all": fatigue(fresh), "late": fatigue(fresh[fresh.period == 4]),
            "tuning": fatigue(of(fresh, TUNING_SEASONS)), "test": fatigue(of(fresh, TEST_SEASONS)),
        },
    }  # fmt: skip
