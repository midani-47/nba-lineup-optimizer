"""One invented game with everything that makes plus-minus tricky."""

import numpy as np
import pandas as pd
import pytest

from lineuplab.possessions import (
    AWAY,
    DEF,
    HOME,
    OFF,
    attribute,
    audit_plus_minus,
    final_games,
    prepare_events,
)

STARTERS, CLOSERS, VISITORS = [11, 12, 13, 14, 15], [11, 12, 13, 14, 16], [21, 22, 23, 24, 25]

#: order, team, what happened, points, home five on court
EVENTS = [
    (1, 1, "made", 3, STARTERS),
    (2, 2, "missed", 0, STARTERS),
    (3, 2, "rebound", 0, STARTERS),
    (4, 2, "made", 2, STARTERS),
    (5, 2, "foul", 0, STARTERS),  # a shooting foul against the starters ...
    (6, 1, "substitution", 0, CLOSERS),
    (7, 1, "free throw", 1, CLOSERS),  # ... who therefore earn the shots taken after the substitution
    (8, 1, "free throw missed", 0, CLOSERS),
    (9, 2, "foul", 0, CLOSERS),
    (10, 1, "technical", 1, CLOSERS),  # counts for the score, but belongs to no possession
    (11, 2, "turnover", 0, CLOSERS),
    (12, 1, "missed", 0, CLOSERS),  # a heave at the buzzer that the source does not count
]


@pytest.fixture
def game():
    e = pd.DataFrame(EVENTS, columns=["order_index", "team_id", "what", "points", "home"]).assign(
        game_id="0022600001"
    )
    events = pd.DataFrame({
        "game_id": e.game_id, "order_index": e.order_index, "team_id": e.team_id,
        "is_made_shot": e.what == "made", "is_missed_shot": e.what == "missed",
        "is_free_throw": e.what.isin(["free throw", "free throw missed", "technical"]),
        "is_foul": e.what == "foul", "is_turnover": e.what == "turnover",
        "shot_value": e.points.where(e.what == "made"),
        "description": np.where(e.what == "free throw missed", "MISS Free Throw 2 of 2", "text"),
        "ft_trip_kind": np.where(e.what == "technical", "technical", "2 shots"),
    })  # fmt: skip
    on_court = e[["game_id", "order_index"]].copy()
    on_court[HOME] = e.home.tolist()
    on_court[AWAY] = [VISITORS] * len(e)
    games = pd.DataFrame({"game_id": ["0022600001"], "home_team_id": [1], "away_team_id": [2]})
    segments = pd.DataFrame(
        [
            (1, 1, 1, 2, True),
            (2, 4, 2, 1, True),
            (5, 8, 1, 2, True),
            (9, 11, 2, 1, True),
            (12, 12, 1, 2, False),
        ],
        columns=[
            "start_order_index",
            "end_order_index",
            "offense_team_id",
            "defense_team_id",
            "count_as_possession",
        ],
    ).assign(
        game_id="0022600001",
        is_garbage_time=False,
        period=1,
        start_seconds_remaining=600.0,
        possession_start_type=None,
        margin_at_change=[0, -3, 1, -31, np.nan],
    )
    return *prepare_events(events, on_court, games), segments


def test_points_go_to_the_possession_and_the_players_who_earned_them(game):
    rows = attribute(*game)
    assert rows.pts.tolist() == [3, 2, 1, 0]
    assert rows.home_off.tolist() == [True, False, True, False]
    assert rows[OFF].to_numpy().tolist() == [STARTERS, VISITORS, STARTERS, VISITORS]
    assert rows[DEF].to_numpy().tolist() == [VISITORS, STARTERS, VISITORS, CLOSERS]
    assert rows.lead.tolist() == [0, -3, 1, -25]  # a lead of 31 does no more than one of 25


def test_rebuilt_plus_minus_equals_the_official_one(game):
    e, ten, _ = game
    official = {**{p: 3 for p in STARTERS[:4]}, 15: 2, 16: 1, **{p: -3 for p in VISITORS}}
    box = pd.DataFrame(
        {"game_id": "0022600001", "person_id": list(official), "plus_minus_points": list(official.values())}
    )
    check = audit_plus_minus(e, ten, box)
    assert len(check) == 11
    assert (check.error == 0).all()


def test_only_finished_games_that_count_are_used():
    schedule = pd.DataFrame({
        "game_id": ["a", "a", "b", "c"],
        "season_type": ["regular-season", "regular-season", "all-star", "playoffs"],
        "game_date": ["2026-01-01"] * 4, "home_team_id": 1, "away_team_id": 2,
        "home_pts": [100, 100, 150, np.nan], "away_pts": [90, 90, 160, np.nan],
    })  # fmt: skip
    assert final_games(schedule).game_id.tolist() == ["a"]
