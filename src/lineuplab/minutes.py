"""What coaches really do with minutes: the yardstick for a suggested rotation.

The model has only been tested on line-ups that coaches chose. A plan that benches a
30-minute player for good would be far outside that experience, so by default every player
stays within the range of changes that coaches make when it matters most, in the playoffs.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import possessions, sources

RECENT_GAMES = 10
BANDS = [0, 8, 14, 20, 26, 32, 48]  # usual minutes
LEAST_GAMES = 4
SHORT = 3  # a lower limit under three minutes means that the player may sit out
REGULAR = 32  # minutes in a game from which on breaks have to be planned


def box_minutes(seasons: list[int]) -> pd.DataFrame:
    """Minutes of every player in every game; `unused` marks healthy players left out by the coach."""
    columns = ["season", "team_id", "person_id", "game_id", "minutes", "comment"]
    box = pd.concat([sources.read("box", s, columns) for s in seasons], ignore_index=True)
    clock = box.minutes.fillna("").astype(str).str.extract(r"^(\d+):(\d+)").astype(float)
    box["mp"] = (clock[0] + clock[1] / 60).fillna(0)
    box["unused"] = (box.mp == 0) & box.comment.fillna("").str.startswith("DNP - Coach")
    box["kind"] = box.game_id.astype(str).str.zfill(10).str[:3]
    return box


def habits(seasons: list[int]) -> dict:
    """Range of average playoff minutes, given the usual minutes of a player.

    Usual minutes are the average of the last ten regular-season games with playing time.
    Low and high are the 10th and 90th percentile over all playoff runs of a player.
    """
    box = box_minutes(seasons)
    regular = box[(box.kind == "002") & (box.mp > 0)].sort_values("game_id")
    usual = regular.groupby(["season", "person_id"]).mp.apply(lambda m: m.tail(RECENT_GAMES).mean())
    playoffs = box[(box.kind == "004") & ((box.mp > 0) | box.unused)]
    runs = (
        playoffs.groupby(["season", "person_id"])
        .mp.agg(["mean", "size"])
        .join(usual.rename("usual"))
        .dropna()
    )
    runs = runs[runs["size"] >= LEAST_GAMES]
    band = runs.groupby(pd.cut(runs.usual, BANDS), observed=True)

    moved = []
    for (season, team), g in playoffs.groupby(["season", "team_id"]):
        before = regular[(regular.season == season) & (regular.team_id == team)]
        before = before[before.game_id.isin(before.game_id.drop_duplicates().tail(RECENT_GAMES))]
        now, then = (t.groupby("person_id").mp.sum() / t.game_id.nunique() for t in (g, before))
        moved.append(now.subtract(then, fill_value=0).clip(lower=0).sum())
    return {
        "usual": band.usual.mean().round(2).tolist(),
        "low": band["mean"].quantile(0.1).round(2).tolist(),
        "high": band["mean"].quantile(0.9).round(2).tolist(),
        "most": round(float(runs["mean"].quantile(0.99)), 2), "short": SHORT,
        "runs": len(runs), "teams": len(moved), "moved": round(float(np.mean(moved)), 1),
        "moved_low": round(float(np.quantile(moved, 0.1)), 1),
        "moved_high": round(float(np.quantile(moved, 0.9)), 1),
    }  # fmt: skip


def spells(rows: pd.DataFrame) -> pd.DataFrame:
    """Every time a player stays on court without a break, in minutes. Half-time is a break.

    `rows` holds single possessions, as `possessions.attribute` returns them.
    """
    extra = rows.period - 4
    begin = np.where(extra > 0, 48 + 5 * (extra - 1), 12 * (rows.period - 1))
    r = rows.assign(at=begin + np.where(extra > 0, 5, 12) - rows.left / 60)
    r = r.sort_values(["game_id", "at"], kind="stable")
    game = r.groupby("game_id")
    over = 48 + 5 * (game.period.transform("max") - 4).clip(lower=0)
    r["played"] = game["at"].shift(-1).fillna(over) - r["at"]
    r["turn"] = game.cumcount()
    players = r[possessions.OFF + possessions.DEF].to_numpy()
    long = pd.DataFrame({c: np.repeat(r[c].to_numpy(), 10) for c in ("game_id", "turn", "at", "played")})
    long["person_id"], long["half"] = players.ravel(), (long["at"] >= 24).astype(int)
    who = ["game_id", "person_id"]
    long = long.sort_values([*who, "turn"])
    step = long.groupby(who)[["turn", "half"]].diff()
    long["spell"] = ((step.turn != 1) | (step.half != 0)).cumsum()
    out = long.groupby([*who, "spell"], as_index=False).played.sum()
    return out.assign(total=out.groupby(who).played.transform("sum"))


def breaks(seasons: list[int]) -> dict:
    """How long regulars stay on court at a time in the playoffs: median and 90th percentile."""
    found, ten_players = [], [*possessions.HOME, *possessions.AWAY]
    for season in seasons:
        games = possessions.final_games(sources.read("schedule", season))
        games = games[games.season_type == "playoffs"]
        events = sources.read("events", season, possessions.EVENT_COLUMNS)
        on_court = sources.read("on_court", season, ["game_id", "order_index", *ten_players])
        e, ten = possessions.prepare_events(events, on_court, games)
        found.append(spells(possessions.attribute(e, ten, sources.read("possessions", season))))
    regular = pd.concat(found).query("total >= @REGULAR").played
    return {
        "spell": round(float(regular.median()), 1), "spell_high": round(float(regular.quantile(0.9)), 1),
        "spells": len(regular),
    }  # fmt: skip


def limits(habit: dict, usual: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Fewest and most minutes for players with these usual minutes, in whole minutes."""
    x = np.array(habit["usual"])
    usual = np.asarray(usual, float)
    low = usual + np.interp(usual, x, np.array(habit["low"]) - x)
    high = usual + np.interp(usual, x, np.array(habit["high"]) - x)
    high = np.minimum(np.maximum(high, habit["high"][0]), habit["most"])
    low = np.floor(np.clip(low, 0, high))
    return np.where(low < SHORT, 0, low), np.ceil(high)
