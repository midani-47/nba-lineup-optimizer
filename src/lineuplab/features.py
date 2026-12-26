"""What was known about every player on a given date, and nothing that came later.

Counting stats are turned into rates per 100 possessions on court, recent games count more
than old ones, and thin samples are pulled to the league average. The result is one row of
numbers per player: the raw material for the expectation the plus-minus model starts from.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import sources
from .config import FIRST_SEASON, SEASON, SETTINGS, Settings
from .possessions import DEF, OFF

COUNTS = {
    "field_goals_made": "fgm", "field_goals_attempted": "fga",
    "three_pointers_made": "fg3m", "three_pointers_attempted": "fg3a",
    "free_throws_made": "ftm", "free_throws_attempted": "fta",
    "rebounds_offensive": "orb", "rebounds_defensive": "drb",
    "assists": "ast", "steals": "stl", "blocks": "blk", "turnovers": "tov", "fouls_personal": "pf",
}  # fmt: skip

#: The inputs of the box-score expectation, in the order of the weight vectors.
NAMES = [
    "fg3a", "fg3m", "fg2a", "fg2m", "fta", "ftm", "ast", "tov", "orb",  # per 100 offensive possessions
    "drb", "stl", "blk", "pf",  # per 100 defensive possessions
    "mpg", "gs",  # minutes per game, share of games started
    "age", "age2", "height", "draft", "new",
]  # fmt: skip
UNDRAFTED = 61


def player_games(rows: pd.DataFrame, seasons: list[int]) -> pd.DataFrame:
    """One row per player and game: possessions on court at both ends, and the box score."""
    sides = []
    for columns, name in ((OFF, "off"), (DEF, "def")):
        long = pd.DataFrame(
            {
                "game_id": np.repeat(rows.game_id.to_numpy(), 5),
                "person_id": rows[columns].to_numpy().ravel(),
                name: np.repeat(rows.n.to_numpy(), 5),
            }
        )
        sides.append(long.groupby(["game_id", "person_id"])[name].sum())
    games = pd.concat(sides, axis=1).fillna(0).reset_index()
    games = games.merge(rows.drop_duplicates("game_id")[["game_id", "date", "season"]], on="game_id")

    boxes = []
    for season in seasons:
        columns = ["game_id", "person_id", "team_id", "minutes", "position", "points", *COUNTS]
        box = sources.read("box", season, columns).drop_duplicates(["game_id", "person_id"])
        clock = box.minutes.astype(str).str.extract(r"^(\d+):(\d+)").astype(float)
        box["mp"] = clock[0] + clock[1] / 60
        box["start"] = (box.position.fillna("").str.strip() != "").astype(float)
        boxes.append(box.drop(columns=["minutes", "position"]))
    box = pd.concat(boxes, ignore_index=True).rename(columns=COUNTS | {"points": "pts"})
    games = games.merge(box, on=["game_id", "person_id"], how="left")
    return games.fillna({c: 0 for c in ["mp", "start", "pts", *COUNTS.values()]}).sort_values(
        "date", kind="stable"
    )


def people(ids: np.ndarray) -> pd.DataFrame:
    """Name, height, birth date and draft position: facts that do not change over a career."""
    seasons = range(FIRST_SEASON, SEASON + 1)
    rosters = pd.concat([sources.read("roster", y).assign(season=y) for y in seasons], ignore_index=True)
    last = (
        rosters.sort_values("season", kind="stable")
        .drop_duplicates("player_id", keep="last")
        .set_index("player_id")
    )
    feet = last.height.astype(str).str.extract(r"(\d+)-(\d+)").astype(float)
    out = pd.DataFrame(
        {
            "name": last.player,
            "position": last.position,
            "inches": feet[0] * 12 + feet[1],
            "born": pd.to_datetime(last.birth_date, format="mixed", errors="coerce"),
        }
    ).reindex(ids)
    draft = pd.concat([sources.read("draft", y) for y in range(1997, SEASON + 1)])
    pick = draft.drop_duplicates("person_id").set_index("person_id").overall_pick.astype(float).reindex(ids)
    out["pick"] = pick.replace(0, UNDRAFTED).fillna(UNDRAFTED).clip(1, UNDRAFTED)
    return out


@dataclass
class Known:
    """The state of knowledge on one date, one row per player."""

    cut: pd.Timestamp
    sums: pd.DataFrame  # time-weighted totals
    rates: pd.DataFrame  # padded rates per 100 possessions
    inputs: np.ndarray  # the columns of NAMES, relative to the league average
    weight: np.ndarray  # time-weighted possessions seen, both ends
    usage: np.ndarray  # share of the team's possessions the player uses when on court, average 20


class Scout:
    """Answers "what did we know about each player on this date?"."""

    def __init__(
        self, games: pd.DataFrame, bios: pd.DataFrame, ids: np.ndarray, settings: Settings = SETTINGS
    ):
        self.games, self.bios, self.ids, self.settings = games, bios, ids, settings
        self.index = pd.Series(np.arange(len(ids)), index=ids).reindex(games.person_id).to_numpy()
        self.columns = ["off", "def", "mp", "start", *COUNTS.values()]
        self.counts = games[self.columns].to_numpy(float)
        self.dates = games.date.to_numpy()

    def on(self, cut: pd.Timestamp) -> Known:
        s = self.settings
        age_days = (np.datetime64(cut) - self.dates) / np.timedelta64(1, "D")
        use = (age_days > 0) & (age_days <= s.window_days)
        decay = 0.5 ** (age_days[use] / s.half_life_days)
        sums = np.zeros((len(self.ids), len(self.columns)))
        np.add.at(sums, self.index[use], self.counts[use] * decay[:, None])
        sums = pd.DataFrame(sums, columns=self.columns)
        sums["games"] = np.bincount(self.index[use], decay, len(self.ids))
        weight = (sums["off"] + sums["def"]).to_numpy() + 1e-9
        rates = padded_rates(sums, s)
        inputs = rates[NAMES[:15]].to_numpy()
        inputs = inputs - np.average(inputs, axis=0, weights=weight)

        age = ((cut - self.bios.born).dt.days / 365.25).fillna(26).to_numpy()
        inches = self.bios.inches.fillna(self.bios.inches.median()).to_numpy()
        new = np.exp(-weight / s.new_player_possessions)
        body = [
            (age - 27) / 5,
            ((age - 27) / 5) ** 2,
            (inches - 79) / 3.5,
            (np.log(UNDRAFTED) - np.log(self.bios.pick.to_numpy())) * new,
            new,
        ]
        used = (rates.fg3a + rates.fg2a + 0.44 * rates.fta + rates.tov).to_numpy()
        usage = 20 * used / np.average(used, weights=weight)
        return Known(cut, sums, rates, np.column_stack([inputs, *body]), weight, usage)


def padded_rates(sums: pd.DataFrame, s: Settings) -> pd.DataFrame:
    """Rates per 100 possessions after mixing in some league-average possessions."""
    total = sums.sum()
    fg2a, fg2m = sums.fga - sums.fg3a, sums.fgm - sums.fg3m

    def per100(count, base):
        league = count.sum() / total[base]
        return 100 * (count + s.pad_possessions * league) / (sums[base] + s.pad_possessions)

    def accuracy(made, tried, pad):
        return (made + pad * made.sum() / tried.sum()) / (tried + pad)

    out = pd.DataFrame(index=sums.index)
    for name, tried in (("fg3a", sums.fg3a), ("fg2a", fg2a), ("fta", sums.fta)):
        out[name] = per100(tried, "off")
    out["fg3m"] = out.fg3a * accuracy(sums.fg3m, sums.fg3a, s.pad_threes)
    out["fg2m"] = out.fg2a * accuracy(fg2m, fg2a, s.pad_twos)
    out["ftm"] = out.fta * accuracy(sums.ftm, sums.fta, s.pad_free_throws)
    for name in ("ast", "tov", "orb"):
        out[name] = per100(sums[name], "off")
    for name in ("drb", "stl", "blk", "pf"):
        out[name] = per100(sums[name], "def")
    out["mpg"] = (sums.mp + 5 * 12) / (sums.games + 5)  # five extra games in a bench role
    out["gs"] = (sums.start + 5 * 0.1) / (sums.games + 5)
    return out
