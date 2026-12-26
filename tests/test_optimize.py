"""Both optimisers against brute force."""

import numpy as np
import pandas as pd
import pytest

from lineuplab.model import Returns
from lineuplab.optimize import Shape, all_fives, best_of_league, build, net_rating, rotation

RETURNS = Returns(
    usage=0.33, first=0.2, surplus=0.32, mean_square=0.9, mean_first=25.6, mean_excess=0.57
)  # fmt: skip
POINTS = 0.8  # what a point of net rating adds to the final margin


def league(seed, size=22):
    rng = np.random.default_rng(seed)
    return rng.normal(0, 2.5, size), rng.normal(0, 2, size), rng.normal(20, 5, size)


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize(
    "returns",
    [RETURNS, Returns(), Returns(usage=2.0, surplus=0.9), Returns(first=1.5), Returns(first=-0.8, usage=0.3)],
)
def test_league_search_finds_the_same_as_brute_force(seed, returns):
    o, d, usage = league(seed)
    fives = all_fives(np.arange(len(o)))
    every = np.sort(net_rating(o, d, usage, returns, fives))[::-1]
    found, rated = best_of_league(o, d, usage, returns, top=7)
    np.testing.assert_allclose([v for v, _ in found], every[:7])
    assert rated < len(fives)


@pytest.mark.parametrize("seed", range(6))
def test_league_search_respects_locks_and_shape(seed):
    o, d, usage = league(seed)
    rng = np.random.default_rng(seed)
    position = pd.Series(
        rng.choice(["G", "G-F", "F", "F-C", "C-F", "C"], 22, p=[0.3, 0.1, 0.2, 0.1, 0.1, 0.2])
    )
    players = build(position, pd.Series(rng.integers(72, 86, 22)))
    shape = Shape()

    def allowed(fives):
        return shape.allows(players, fives)

    fives = all_fives(np.arange(22))
    inside = allowed(fives)
    assert 0.2 < inside.mean() < 0.95  # the limits must matter here
    fives = fives[inside & (fives == 3).any(1) & (fives == 8).any(1)]
    every = np.sort(net_rating(o, d, usage, RETURNS, fives))[::-1]
    found, _ = best_of_league(o, d, usage, RETURNS, top=3, allowed=allowed, locked=(3, 8))
    np.testing.assert_allclose([v for v, _ in found], every[:3])
    assert all({3, 8} <= set(five) for _, five in found)


def test_the_line_up_rule():
    heights = {"G": 75, "F": 80, "C": 84, "F-C": 82, "C-F": 82}

    def allowed(*positions, taller=0):
        inches = pd.Series([heights[p] + taller for p in positions], dtype=float)
        return Shape().allows(build(pd.Series(positions), inches), np.arange(5)[None])[0]

    assert allowed("G", "G", "F", "F", "C") and allowed("G", "G", "C", "C", "F-C")
    assert not allowed("G", "G", "C", "C", "C")  # three pure centres
    assert not allowed("G", "C", "C", "F-C", "C-F")  # four bigs
    assert not allowed("F", "F", "F", "F", "C")  # no guard
    assert not allowed("G", "G", "G", "G", "G")  # 375 inches
    assert not allowed("G", "F", "F", "C", "C", taller=2)  # 413 inches


def test_gaps_in_the_rosters_are_filled():
    position = pd.Series(["G", None, "F", None, "C"])
    players = build(position, pd.Series([75.0, 84.0, 80.0, np.nan, np.nan]))
    assert players.position.tolist() == ["G", "C", "F", "F", "C"]
    assert players.inches.tolist() == [75, 84, 80, 80, 84]


@pytest.fixture
def team():
    o, d, usage = league(4, 11)
    fives = all_fives(np.arange(11))
    low = np.array([20, 0, 0, 12, 0, 5, 0, 0, 25, 0, 0.0])
    return net_rating(o, d, usage, RETURNS, fives), fives, low, np.full(11, 34.0)


def average(net, fives, plan):
    value = {tuple(five): v for five, v in zip(fives.tolist(), net, strict=True)}
    return sum(value[tuple(five)] * m for five, m in zip(plan.fives.tolist(), plan.minutes, strict=True)) / 48


def test_a_rotation_fills_the_game_within_the_limits(team):
    net, fives, low, high = team
    plan = rotation(net, fives, low, high, POINTS)
    minutes = np.bincount(plan.fives.ravel(), np.repeat(plan.minutes, 5), 11)
    assert plan.minutes.sum() == pytest.approx(48)
    assert (minutes <= high + 1e-6).all() and (minutes >= low - 1e-6).all()
    assert plan.net == pytest.approx(average(net, fives, plan))


def test_no_other_split_is_better(team):
    """Random plans that keep to the same limits never beat the linear programme."""
    net, fives, low, high = team
    best = rotation(net, fives, low, high, POINTS).net
    rng = np.random.default_rng(0)
    for _ in range(40):
        other = rotation(
            rng.normal(size=len(net)), fives, low, high, POINTS
        )  # best for random values: a random corner
        assert average(net, fives, other) <= best + 1e-9


def test_one_more_minute_is_worth_what_the_plan_says(team):
    net, fives, low, high = team
    plan = rotation(net, fives, low, high, POINTS)
    star = int(np.argmax(plan.worth))
    more = high.copy()
    more[star] += 0.01
    gain = (rotation(net, fives, low, more, POINTS).net - plan.net) * POINTS
    assert plan.worth[star] > 0
    assert gain / 0.01 == pytest.approx(plan.worth[star], rel=0.02)


def test_impossible_limits_are_refused(team):
    net, fives, low, high = team
    with pytest.raises(ValueError):
        rotation(net, fives, low, np.full(11, 20.0), POINTS)  # 220 minutes for 240
