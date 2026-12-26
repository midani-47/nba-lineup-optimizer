import numpy as np
import pandas as pd
import pytest

from lineuplab.minutes import limits, spells
from lineuplab.possessions import DEF, OFF

HABIT = {
    "usual": [5, 11, 17, 23, 29, 35],
    "low": [0, 0.4, 1, 8, 22, 32],
    "high": [3, 10, 19, 30, 37, 40.5],
    "most": 40.9,
}


def test_limits_contain_the_usual_minutes_of_regular_players():
    usual = np.arange(16, 38, 0.5)
    low, high = limits(HABIT, usual)
    assert (low <= usual).all() and (high >= usual).all()
    assert (np.diff(low) >= 0).all() and (np.diff(high) >= 0).all()


def test_limits_are_whole_minutes_and_nobody_has_to_play_a_moment():
    low, high = limits(HABIT, np.linspace(0, 42, 85))
    assert (low == np.round(low)).all() and (high == np.round(high)).all()
    assert not ((low > 0) & (low < 3)).any()
    assert high.max() <= 41 and high.min() >= 3


def test_spells_end_with_a_substitution_and_at_half_time():
    starters, bench = [1, 2, 3, 4, 5], [1, 2, 3, 4, 6]
    turns = [  # period, seconds left at the start of a possession, home five
        (1, 720, starters), (1, 300, bench), (2, 720, bench), (2, 360, starters), (3, 720, starters),
        (4, 720, bench), (4, 120, starters), (5, 300, starters),
    ]  # fmt: skip
    rows = pd.DataFrame([{"game_id": "a", "period": p, "left": left} for p, left, _ in turns])
    away = [11, 12, 13, 14, 15]
    home = rows.index % 2 == 0  # who attacks must not matter
    fives = np.array([five for *_, five in turns])
    rows[OFF] = np.where(home[:, None], fives, away)
    rows[DEF] = np.where(home[:, None], away, fives)
    found = spells(rows.sample(frac=1, random_state=1))
    played = {p: g.played.round(6).tolist() for p, g in found.groupby("person_id")}
    assert played[1] == played[11] == [24, 29]  # two halves, the second with overtime
    assert played[5] == [7, 6, 12, 7]
    assert played[6] == [11, 10]
    assert found.groupby("person_id").total.first()[5] == pytest.approx(32)
