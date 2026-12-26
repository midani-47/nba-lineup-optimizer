"""Turn play-by-play into "who was on court, for how many possessions, with how many points".

Two details decide whether plus-minus data is right or subtly wrong:

* Free throws belong to the ten players on court when the foul was called, not to whoever
  has been substituted in before the shots. With that rule the rebuilt plus-minus equals the
  league's official figure in about 99% of player-games (see `audit_plus_minus`).
* A possession belongs to the ten players of its decisive event: the last shot, turnover or
  shooting foul. Using the players at the start of the possession is wrong in about one
  possession out of twelve, because teams substitute at dead balls.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import sources
from .config import CACHE, GAME_TYPES, MAX_LEAD

HOME = [f"home_player_{i}" for i in range(1, 6)]
AWAY = [f"away_player_{i}" for i in range(1, 6)]
OFF = [f"o{i}" for i in range(5)]
DEF = [f"d{i}" for i in range(5)]

EVENT_COLUMNS = [
    "game_id", "order_index", "team_id", "is_made_shot", "is_missed_shot", "is_free_throw", "is_foul",
    "is_turnover", "shot_value", "description", "ft_trip_kind",
]  # fmt: skip

#: A game is dropped when more points than this cannot be placed on a possession ...
MAX_LOST_POINTS = 6
#: ... or when more than this share of its players miss their official plus-minus by over 2.
MAX_BAD_PLAYERS = 0.25


def final_games(schedule: pd.DataFrame) -> pd.DataFrame:
    """Finished games that count, one row each."""
    played = schedule.season_type.isin(GAME_TYPES) & schedule.home_pts.notna() & schedule.away_pts.notna()
    games = schedule.loc[played].drop_duplicates("game_id")
    games = games[
        ["game_id", "season_type", "game_date", "home_team_id", "away_team_id", "home_pts", "away_pts"]
    ]
    return games.assign(date=pd.to_datetime(games.game_date.astype(str).str[:10])).drop(columns="game_date")


def prepare_events(
    events: pd.DataFrame, on_court: pd.DataFrame, games: pd.DataFrame
) -> tuple[pd.DataFrame, np.ndarray]:
    """Order the events, score them, and attach the ten players who earned each one."""
    e = events[events.game_id.isin(games.game_id)].sort_values(["game_id", "order_index"])
    e = e.merge(
        on_court.drop_duplicates(["game_id", "order_index"]), on=["game_id", "order_index"], how="left"
    )
    e = e.merge(games, on="game_id", how="left").reset_index(drop=True)

    made_free_throw = e.is_free_throw & ~e.description.fillna("").str.contains("MISS")
    e["pts"] = np.where(e.is_made_shot, e.shot_value.fillna(0), np.where(made_free_throw, 1.0, 0.0)).astype(
        float
    )
    e["technical"] = e.is_free_throw & e.ft_trip_kind.fillna("").str.contains("tech")
    e["by_home"] = e.team_id == e.home_team_id

    row = np.arange(len(e))
    last_foul = pd.Series(np.where(e.is_foul, row, np.nan)).groupby(e.game_id).ffill()
    source = np.where(e.is_free_throw & last_foul.notna(), last_foul, row).astype(int)
    ten = e[HOME + AWAY].to_numpy(dtype=float)[source]
    e["known"] = ~np.isnan(ten).any(axis=1)
    return e.drop(columns=HOME + AWAY), np.nan_to_num(ten).astype("int64")


def audit_plus_minus(e: pd.DataFrame, ten: np.ndarray, box: pd.DataFrame) -> pd.DataFrame:
    """Rebuilt minus official plus-minus for every player-game."""
    use = ((e.pts > 0) & e.known).to_numpy()
    swing = np.where(e.by_home, e.pts, -e.pts)[use]
    long = pd.DataFrame(
        {
            "game_id": np.repeat(e.game_id.to_numpy()[use], 10),
            "person_id": ten[use].ravel(),
            "rebuilt": np.repeat(swing, 10) * np.tile([1] * 5 + [-1] * 5, use.sum()),
        }
    )
    rebuilt = long.groupby(["game_id", "person_id"]).rebuilt.sum().reset_index()
    both = box[["game_id", "person_id", "plus_minus_points"]].merge(rebuilt, on=["game_id", "person_id"])
    return both.assign(error=both.rebuilt - both.plus_minus_points)


def attribute(e: pd.DataFrame, ten: np.ndarray, segments: pd.DataFrame) -> pd.DataFrame:
    """One row per possession: offence, defence and points, credited at the decisive event.

    `lead` is how far the attacking side is ahead when the possession begins.
    """
    p = segments[segments.game_id.isin(e.game_id.unique())]
    p = p.sort_values(["game_id", "start_order_index"]).reset_index(drop=True)
    p["pid"] = np.arange(len(p))

    left = e[["game_id", "order_index"]].assign(row=e.index).sort_values("order_index")
    right = p[["game_id", "start_order_index", "end_order_index", "pid"]].sort_values("start_order_index")
    hit = pd.merge_asof(
        left, right, left_on="order_index", right_on="start_order_index", by="game_id"
    ).sort_values("row")
    pid = hit.pid.fillna(-1).to_numpy().astype(int)
    inside = (hit.order_index <= hit.end_order_index).to_numpy() & (pid >= 0)

    counted = inside & ~e.technical.to_numpy()
    points = np.bincount(pid[counted], e.pts.to_numpy()[counted], len(p))

    ends = e.is_made_shot | e.is_missed_shot | e.is_turnover | e.is_free_throw
    decisive = np.where(ends.to_numpy() & counted & e.known.to_numpy())[0]
    last = pd.Series(decisive, index=pid[decisive]).groupby(level=0).last()
    players = np.zeros((len(p), 10), dtype="int64")
    players[last.index] = ten[last.to_numpy()]

    home_id = p.game_id.map(e.drop_duplicates("game_id").set_index("game_id").home_team_id).to_numpy()
    home_off = (p.offense_team_id == home_id).to_numpy()
    offence = np.sort(np.where(home_off[:, None], players[:, :5], players[:, 5:]), axis=1)
    defence = np.sort(np.where(home_off[:, None], players[:, 5:], players[:, :5]), axis=1)
    out = pd.DataFrame({
        "game_id": p.game_id, "home_off": home_off,
        "off_team": p.offense_team_id, "def_team": p.defense_team_id,
        "decided": p.is_garbage_time.to_numpy(), "pts": points,
        "period": p.period, "left": p.start_seconds_remaining,
        "kind": p.possession_start_type.fillna("unknown"),
        "lead": p.margin_at_change.fillna(0).clip(-MAX_LEAD, MAX_LEAD).astype(float),
    })  # fmt: skip
    out[OFF], out[DEF] = offence, defence
    all_ten = np.sort(players, axis=1)
    valid = (
        (all_ten[:, 0] > 0) & (np.diff(all_ten, axis=1) > 0).all(axis=1) & p.count_as_possession.to_numpy()
    )
    return out[valid]


def group(rows: pd.DataFrame) -> pd.DataFrame:
    """One row for all possessions that the same ten players had at the same end of a game.

    The average lead of a group contains the points scored in its first possessions. A fit on
    averages would mistake that for an effect of the lead, so `lead2` and `lead_pts` keep the
    exact sums over single possessions.
    """
    r = rows.assign(pts2=rows.pts**2, lead2=rows.lead**2, lead_pts=rows.lead * rows.pts)
    keys = [
        c for c in ("game_id", "date", "season_type", "home_off", "off_team", "def_team", "decided") if c in r
    ]
    sums = {c: (c, "sum") for c in ("pts", "pts2", "lead2", "lead_pts")}
    grouped = r.groupby([*keys, *OFF, *DEF], sort=False).agg(n=("pts", "size"), lead=("lead", "mean"), **sums)
    return grouped.reset_index()


def build_season(season: int) -> tuple[pd.DataFrame, dict]:
    """Grouped possessions of one season plus its audit figures."""
    games = final_games(sources.read("schedule", season))
    box = sources.read("box", season, ["game_id", "person_id", "plus_minus_points", "minutes"])
    e, ten = prepare_events(
        sources.read("events", season, EVENT_COLUMNS),
        sources.read("on_court", season, ["game_id", "order_index", *HOME, *AWAY]),
        games,
    )
    check = audit_plus_minus(e, ten, box)
    rows = attribute(e, ten, sources.read("possessions", season))

    technical = e[e.technical].groupby("game_id").pts.sum()
    g = games.set_index("game_id")
    lost = g.home_pts + g.away_pts - rows.groupby("game_id").pts.sum() - technical.reindex(g.index).fillna(0)
    bad = check.assign(bad=check.error.abs() > 2).groupby("game_id").bad.mean().reindex(g.index)
    keep = g.index[(lost.abs() <= MAX_LOST_POINTS) & (bad.fillna(1) <= MAX_BAD_PLAYERS)]

    rows = rows[rows.game_id.isin(keep)].merge(games[["game_id", "date", "season_type"]], on="game_id")
    grouped = group(rows).assign(season=season)

    audit = {
        "season": season,
        "games": int(len(games)),
        "games_used": int(len(keep)),
        "events": int(len(e)),
        "possessions": int(len(rows)),
        "player_games": int(len(check)),
        "plus_minus_exact": float((check.error == 0).mean()),
        "plus_minus_within_2": float((check.error.abs() <= 2).mean()),
        "last_game": str(games.date.max().date()),
    }
    return grouped, audit


def load(seasons: list[int], current: int, log=print) -> tuple[pd.DataFrame, list[dict]]:
    """Grouped possessions of several seasons; finished seasons are parsed once and cached."""
    folder = CACHE / "possessions"
    folder.mkdir(parents=True, exist_ok=True)
    code = Path(__file__).stat().st_mtime  # tables made by an older version of this file are remade
    tables, audits = [], []
    for y in seasons:
        table, note = folder / f"{y}.parquet", folder / f"{y}.audit.parquet"
        newest = max(code, sources.path("events", y).stat().st_mtime)
        fresh = table.exists() and table.stat().st_mtime > newest
        if fresh and y != current:
            tables.append(pd.read_parquet(table))
            audits.append(pd.read_parquet(note).iloc[0].to_dict())
            continue
        grouped, audit = build_season(y)
        grouped.to_parquet(table)
        pd.DataFrame([audit]).to_parquet(note)
        log(
            f"  {y - 1}-{y % 100:02d}: {audit['possessions']:,} possessions, "
            f"{audit['games_used']}/{audit['games']} games, "
            f"plus-minus exact in {audit['plus_minus_exact']:.1%} of player-games"
        )
        tables.append(grouped)
        audits.append(audit)
    rows = pd.concat(tables, ignore_index=True).sort_values("date", kind="stable")
    return rows.reset_index(drop=True), audits
