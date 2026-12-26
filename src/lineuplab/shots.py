"""Where today's players shoot from: the dots in the app.

The source gives every shot in tenths of a foot from the centre of the basket: x to the right of
somebody who faces it, y away from the baseline. The app draws the last shots of each player as they
were, without smoothing.
"""

from __future__ import annotations

import base64

import numpy as np
import pandas as pd

from . import sources
from .config import SEASON
from .possessions import final_games

LAST = 400  # shots shown per player: about half a season for a regular
WIDTH, BEHIND = 250, 52  # tenths of a foot from the basket to the sideline and to the baseline
HALF_COURT = 417
STEP = 2  # the file keeps fifths of a foot, so every number fits into one byte
RIM = 40  # "at the rim" means inside the restricted area, 4 feet around the basket

#: The four kinds of shots, in the order in which the file keeps them.
KINDS = ("made two", "made three", "missed two", "missed three")


def collect(seasons: list[int]) -> pd.DataFrame:
    """Every shot in games that count, oldest first."""
    columns = ["game_id", "order_index", "person_id", "x_legacy", "y_legacy", "shot_value"]
    parts = []
    for season in seasons:
        games = final_games(sources.read("schedule", season))
        e = sources.read("events", season, [*columns, "is_made_shot", "is_missed_shot"])
        e = e[(e.is_made_shot | e.is_missed_shot) & e.game_id.isin(games.game_id)]
        parts.append(e.merge(games[["game_id", "date"]], on="game_id").assign(season=season))
    table = pd.concat(parts, ignore_index=True).drop_duplicates(["game_id", "order_index"])
    table = table.rename(columns={"x_legacy": "x", "y_legacy": "y", "is_made_shot": "made"})
    table["three"] = table.shot_value == 3
    table = table.sort_values(["date", "game_id", "order_index"], ignore_index=True)
    return table[["game_id", "person_id", "season", "x", "y", "three", "made"]]


def agreement(table: pd.DataFrame, games: pd.DataFrame) -> float:
    """Share of player games whose attempts, makes and threes equal the official box score."""
    counted = table.groupby(["game_id", "person_id"]).agg(
        fga=("made", "size"), fgm=("made", "sum"), fg3a=("three", "sum")
    )
    box = games[games.game_id.isin(table.game_id)].set_index(["game_id", "person_id"])[["fga", "fgm", "fg3a"]]
    return float((counted.reindex(box.index).fillna(0) == box).all(axis=1).mean())


def pack(table: pd.DataFrame, ids: list[int]) -> dict:
    """The last shots of every player, sorted by kind, two bytes each. Heaves from afar do not count."""
    table = table[table.y <= HALF_COURT]
    recent = table[table.person_id.isin(ids)].groupby("person_id").tail(LAST)
    place = pd.Series(np.arange(len(ids)), index=ids)
    recent = recent.assign(player=place[recent.person_id].to_numpy(), kind=2 * ~recent.made + recent.three)
    recent = recent.sort_values(["player", "kind"], kind="stable")
    counts = np.bincount(4 * recent.player + recent.kind, minlength=4 * len(ids))
    x = np.clip(np.round((recent.x + WIDTH) / STEP), 0, 255)
    y = np.clip(np.round((recent.y + BEHIND) / STEP), 0, 255)
    dots = np.stack([x, y], axis=1).astype(np.uint8)
    now = table[table.season == SEASON]
    return {
        "last": LAST, "counts": counts.tolist(), "dots": base64.b64encode(dots.tobytes()).decode(),
        "league": {
            "shots": len(now), "three": round(float(now.three.mean()), 4),
            "rim": round(float((np.hypot(now.x, now.y) <= RIM).mean()), 4),
        },
    }  # fmt: skip


def unpack(file: dict) -> tuple[np.ndarray, np.ndarray]:
    """The places of all shots in the file, in tenths of a foot from the basket. The app does the same."""
    dots = np.frombuffer(base64.b64decode(file["dots"]), np.uint8).reshape(-1, 2).astype(int)
    return dots[:, 0] * STEP - WIDTH, dots[:, 1] * STEP - BEHIND
