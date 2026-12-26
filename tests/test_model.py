"""Does the model find the truth when the truth is known, and is it right about its own uncertainty?"""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from conftest import LEAD, SIGMA2, TIMELESS, simulate
from lineuplab.features import NAMES, Known
from lineuplab.model import Block, Data, Returns, add_moments, fit, kept, learn_weights
from lineuplab.possessions import DEF, OFF, group


def gaps(world, rating, rng, count=400):
    """True and estimated difference between random pairs of fives, and the claimed uncertainty."""
    size = world.data.size
    pairs = np.array([rng.choice(size, 10, replace=False) for _ in range(count)])
    lean = np.zeros((count, 2 * size))
    for sign, five in ((1, pairs[:, :5]), (-1, pairs[:, 5:])):
        for shift in (0, size):
            lean[np.arange(count)[:, None], five + shift] = sign
    truth = 100 * np.concatenate([world.offence, world.defence])
    found = np.concatenate([rating.offence, rating.defence])
    return lean @ truth, lean @ found, np.sqrt(np.einsum("ij,jk,ik->i", lean, rating.cov, lean))


@pytest.fixture(scope="module")
def many():
    """Twelve independent leagues, 400 comparisons of two fives in each."""
    out = []
    for seed in range(12):
        world = simulate(100 + seed, games=100)
        rating = fit(world.data, world.known, world.weights, world.end, TIMELESS)
        out.append(gaps(world, rating, np.random.default_rng(seed)))
    return [np.concatenate(part) for part in zip(*out, strict=True)]


def test_a_predicted_point_is_a_real_point(many):
    truth, found, sd = many
    assert np.polyfit(found, truth, 1)[0] == pytest.approx(1, abs=0.06)
    possible = np.sqrt(1 - (sd**2).mean() / truth.var())  # no estimate can do better with so few games
    assert np.corrcoef(truth, found)[0, 1] == pytest.approx(possible, abs=0.04)


def test_ranges_hold_what_they_promise(many):
    truth, found, sd = many
    z = (truth - found) / sd
    assert z.std() == pytest.approx(1, abs=0.08)
    assert (np.abs(z) < 1.2816).mean() == pytest.approx(0.8, abs=0.04)
    assert (np.abs(z) < 1.96).mean() == pytest.approx(0.95, abs=0.025)


def test_the_solution_is_the_textbook_one(world):
    """The fast sparse solution against plain least squares with the prior written as extra rows."""
    data, size, w = world.data, world.data.size, world.weights
    rating = fit(data, world.known, w, world.end, TIMELESS)
    every = np.arange(len(data.n))
    x = np.column_stack([data.design(every).toarray(), np.ones(len(every))])
    pts = data.pts - data.n * (w.home * data.home + w.lead * data.lead)
    root = np.sqrt(data.n)
    pull = np.sqrt(np.repeat([TIMELESS.ridge_offence, TIMELESS.ridge_defence], size))
    a = np.vstack([x * root[:, None], np.column_stack([np.diag(pull), np.zeros(2 * size)])])
    b = np.concatenate([pts / root, pull * w.expectation(world.known)])
    plain = np.linalg.lstsq(a, b, rcond=None)[0]
    np.testing.assert_allclose(100 * plain[:size], rating.offence, atol=1e-5)
    np.testing.assert_allclose(100 * plain[size : 2 * size], rating.defence, atol=1e-5)


def test_later_games_change_nothing(world):
    cut = pd.Timestamp("2026-02-10")
    before = fit(world.data, world.known, world.weights, cut, TIMELESS)
    rows = world.data.rows.copy()
    rows.loc[rows.date >= cut, ["pts", "pts2"]] = 0
    after = fit(Data(rows, world.data.ids), world.known, world.weights, cut, TIMELESS)
    np.testing.assert_array_equal(before.offence, after.offence)
    np.testing.assert_array_equal(before.cov, after.cov)


def test_without_games_the_expectation_stands(world):
    """A player nobody has seen gets the box-score expectation and the full prior spread."""
    data = world.data
    known = Known(None, None, None, np.vstack([world.known.inputs, np.ones(len(NAMES))]), None, None)
    rating = fit(Data(data.rows, np.append(data.ids, 999)), known, world.weights, world.end, TIMELESS)
    assert rating.offence[-1] == pytest.approx(rating.expected_offence[-1])
    size = data.size + 1
    assert rating.cov[size - 1, size - 1] == pytest.approx(1e4 * rating.sigma2 / TIMELESS.ridge_offence)


def test_weights_are_learned_with_honest_errors():
    """Players differ from their expectation for a whole season; the errors must allow for that."""
    z, z_lead = [], []
    for seed in range(12):
        world = simulate(300 + seed, teams=10, games=300)
        data = world.data
        block = Block(2026, 0, data.rows.date.min(), world.end, np.arange(len(data.n)), world.known)
        add_moments(data, block)
        settings = replace(TIMELESS, ridge_weights=1e-3)
        found = learn_weights([block], world.end, np.ones(len(NAMES)), SIGMA2, settings)
        gap = np.concatenate([found.offence - world.weights.offence, found.defence - world.weights.defence])
        se = np.sqrt(np.diag(found.cov))
        z.append(gap / se[:-2])
        z_lead.append((found.lead - LEAD) / se[-1])
    assert np.concatenate(z).std() == pytest.approx(1, abs=0.15)
    assert abs(np.mean(z_lead)) < 1 and np.abs(z_lead).max() < 3.5  # leads that arise from the game itself


def test_grouped_possessions_are_as_good_as_single_ones(world):
    """Every sum the model needs, from the grouped table and from one row per possession."""
    rng, count = np.random.default_rng(0), 4000
    rows = pd.DataFrame({
        "game_id": rng.integers(0, 40, count), "home_off": rng.random(count) < 0.5,
        "pts": rng.choice([0.0, 2.0, 3.0], count), "lead": rng.integers(-25, 26, count).astype(float),
    })  # fmt: skip
    fives = np.sort(rng.integers(0, 2, (count, 1)) * 5 + np.arange(5), axis=1)
    rows[OFF], rows[DEF] = fives, fives + 10
    alone = group(rows.assign(game_id=np.arange(count)))
    blocks = []
    for table in (group(rows), alone):
        data = Data(table.assign(season=2026, date=pd.Timestamp("2026-01-01")), np.arange(20))
        blocks.append(Block(2026, 0, None, None, np.arange(len(table))))
        add_moments(data, blocks[-1])
    assert len(alone) == count > 10 * len(group(rows))
    np.testing.assert_allclose(blocks[0].xx, blocks[1].xx, atol=1e-6)
    np.testing.assert_allclose(blocks[0].xy, blocks[1].xy, atol=1e-6)


def test_good_teams_are_not_punished_for_leading():
    """The better side is ahead more often and scores less for it. That must not reach the ratings."""
    truth, found = [], {"with": [], "without": []}
    for seed in range(8):
        world = simulate(500 + seed, games=400)
        truth.append((world.offence + world.defence).reshape(6, 9).mean(1))  # average of each team
        known = {"with": world.weights, "without": replace(world.weights, lead=0.0)}
        for name, weights in known.items():
            rating = fit(world.data, world.known, weights, world.end, TIMELESS, expect=False)
            found[name].append((rating.offence + rating.defence).reshape(6, 9).mean(1))
    slope = {k: np.polyfit(np.concatenate(truth), np.concatenate(v), 1)[0] for k, v in found.items()}
    assert slope["without"] < 0.93 * slope["with"]


def test_what_is_left_of_an_advantage():
    rating, lead, possessions = 8.0, -0.2, 97
    margin = 0.0
    for _ in range(100 * possessions):  # hundredths of a possession at each end
        margin += (rating + 2 * lead * margin) / 100 / 100
    assert kept(lead, possessions) * rating * possessions / 100 == pytest.approx(margin, rel=1e-3)
    assert kept(0.0, possessions) == 1


def test_only_finished_blocks_teach_the_weights(world):
    data, cut = world.data, pd.Timestamp("2026-02-20")
    early, late = np.where(data.rows.date < cut)[0], np.where(data.rows.date >= cut)[0]
    first = Block(2026, 0, data.rows.date.min(), cut, early, world.known)
    second = Block(2026, 1, cut, world.end, late, world.known)
    add_moments(data, first)
    add_moments(data, second)
    one, both = (
        learn_weights(b, cut, np.ones(len(NAMES)), 1.36, TIMELESS) for b in ([first], [first, second])
    )
    np.testing.assert_array_equal(one.offence, both.offence)
    assert one.through == both.through == "2026-02-19"


def test_returns_are_recovered():
    """Three effects that hang together: a star brings usage, offence and a first option at once."""
    rng = np.random.default_rng(5)
    true = Returns(usage=0.4, first=0.2, surplus=0.3)
    each = rng.normal(20, 5, (40000, 5))
    offence, n = (each - 20).sum(1) * 0.2 + rng.normal(0, 4, 40000), rng.integers(1, 9, 40000).astype(float)
    missed = true.of(offence, each) + rng.normal(0, 118 / np.sqrt(n)) - 0.7
    rows = pd.DataFrame({
        "missed": missed, "offence": offence, "usage": each.sum(1), "top": each.max(1), "n": n,
        "game_id": np.arange(40000) // 100,
    })  # fmt: skip
    found = Returns.learn(rows)
    for name in ("usage", "first", "surplus"):
        assert abs(getattr(found, name) - getattr(true, name)) < 3 * getattr(found, f"{name}_se")
    assert np.average(found.of(offence, each), weights=n) == pytest.approx(
        0, abs=1e-9
    )  # no change on average


def test_returns_never_reward_a_worse_fit():
    r = Returns(usage=0.3, first=0.2, surplus=0.3)
    usage = np.linspace(40, 160, 241)
    curve = r(np.zeros_like(usage), usage, 25.0)
    assert np.all(np.diff(curve[usage <= 100]) > 0) and np.all(np.diff(curve[usage >= 100]) < 0)
    assert np.all(np.diff(curve, 2) < 1e-9)  # concave, which the league search relies on
