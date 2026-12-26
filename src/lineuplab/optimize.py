"""Exact optimisers: best five of a team, best five of the league, best 48 minutes.

Nothing here is a heuristic. A team has a few thousand possible fives, so they are all
rated. The league has hundreds of billions, so a bound proves which of them can be skipped.
The rotation is a linear programme over all fives.

The web app carries the same three algorithms in JavaScript; the tests check that both
versions agree.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from .model import Returns

GAME = 48.0
GUARDS, BIGS = ("G", "G-F", "F-G"), ("C", "C-F", "F-C")


@dataclass(frozen=True)
class Shape:
    """The range of line-ups in which the model has been tested.

    It has learned from real fives only. Five centres would get a rating too, but nothing in
    the data supports it, so searches stay inside this range by default. Real fives shorter
    than the lower limit did worse than predicted. Fives without a guard, with three pure
    centres, with four bigs or taller than the upper limit hardly exist. `mix.shapes`
    measures all of this, and the export how much of the running season lies inside.
    """

    guards: int = 1  # at least
    bigs: int = 3  # at most; a big plays centre, at least at times
    centres: int = 2  # at most; players who are listed as nothing else
    inches: tuple[int, int] = (382, 410)  # total height of the five

    def allows(self, players: pd.DataFrame, fives: np.ndarray) -> np.ndarray:
        """`players` is what `build` returns; `fives` holds row numbers of it."""
        g, b, c, h = (players[k].to_numpy(float)[fives].sum(-1) for k in ("guard", "big", "centre", "inches"))
        return (
            (g >= self.guards) & (b <= self.bigs) & (c <= self.centres)
            & (h >= self.inches[0]) & (h <= self.inches[1])
        )  # fmt: skip


def build(position: pd.Series, inches: pd.Series) -> pd.DataFrame:
    """What `Shape` needs to know about every player. The odd gap in the rosters is filled."""
    guess = np.select([inches < 78, inches >= 82], ["G", "C"], "F")  # nothing known: a forward
    position = position.fillna(pd.Series(guess, index=position.index))
    usual = inches.groupby(position).transform("median")
    return pd.DataFrame({
        "position": position, "guard": position.isin(GUARDS), "big": position.isin(BIGS),
        "centre": position == "C", "inches": inches.fillna(usual),
    })  # fmt: skip


def all_fives(players: list[int] | np.ndarray) -> np.ndarray:
    return np.array(list(combinations(players, 5)), dtype=int).reshape(-1, 5)


def net_rating(
    o: np.ndarray, d: np.ndarray, usage: np.ndarray, returns: Returns, fives: np.ndarray
) -> np.ndarray:
    offence = o[fives].sum(-1)
    return offence + d[fives].sum(-1) + returns.of(offence, usage[fives])


def best_of_league(
    o: np.ndarray, d: np.ndarray, usage: np.ndarray, returns: Returns, top: int = 5, allowed=None,
    pool: list[int] | None = None, locked: tuple[int, ...] = (),
) -> tuple[list[tuple[float, tuple[int, ...]]], int]:  # fmt: skip
    """The `top` best fives out of any number of players, with proof of optimality.

    The net rating is linear except for three corrections. Two are concave, and a concave curve
    lies below each of its tangents; the third is at most what the most used player of the pool
    can give. With tangents and that maximum in their place every player has a fixed score whose
    sum can never be below the true rating of a five. Searching players in order of that score,
    a whole branch can be dropped as soon as its best possible sum falls short of the fives
    already found.

    Returns the fives and the number of fives that had to be rated.
    """
    pool = [int(i) for i in (range(len(o)) if pool is None else pool) if i not in locked]
    need = 5 - len(locked)

    def rate(five):
        five = np.array(five)
        if allowed is not None and not allowed(five[None])[0]:
            return -np.inf
        return float(net_rating(o, d, usage, returns, five[None])[0])

    # any tangent gives a valid bound; one taken near the solution gives a tight one
    guess = sorted(pool, key=lambda i: -(o[i] + d[i]))[:need]
    at = float(usage[[*locked, *guess]].sum())
    u0 = (at - 100) / 10
    slope = 2 * np.clip(u0, (returns.low - 100) / 10, (returns.high - 100) / 10)
    score = (1 - returns.surplus) * o + d - returns.usage * slope * usage / 10
    peak = float(returns.option(usage[[*locked, *pool]].max()))
    constant = (
        -returns.usage * (float(returns.square(at)) - slope * u0 - 10 * slope - returns.mean_square)
        + max(returns.first * peak, 0) - returns.first * returns.mean_first
        + returns.surplus * (returns.knee + returns.mean_excess)
    )  # fmt: skip

    order = sorted(pool, key=lambda i: -score[i])
    s = score[order]
    found: list[tuple[float, tuple[int, ...]]] = []
    rated = 0

    def search(start: int, chosen: list[int], total: float) -> None:
        nonlocal rated
        left = need - len(chosen)
        if left == 0:
            rated += 1
            value = rate([*locked, *chosen])
            if value > -np.inf and (len(found) < top or value > found[-1][0]):
                found.append((value, tuple(sorted([*locked, *chosen]))))
                found.sort(key=lambda t: -t[0])
                del found[top:]
            return
        for i in range(start, len(order) - left + 1):
            bound = total + s[i : i + left].sum() + constant
            if len(found) == top and bound <= found[-1][0]:
                return  # players are sorted, so every later branch is worse still
            search(i + 1, [*chosen, order[i]], total + s[i])

    search(0, [], float(score[list(locked)].sum()))
    return found, rated


@dataclass
class Plan:
    fives: np.ndarray
    minutes: np.ndarray
    net: float  # average net rating over the 48 minutes
    worth: np.ndarray  # points gained by one more allowed minute of each player
    cost: np.ndarray  # points lost through the last minute each player has to get


def rotation(net: np.ndarray, fives: np.ndarray, low: np.ndarray, high: np.ndarray, points: float) -> Plan:
    """Minutes for every five that maximise the expected margin, within each player's limits.

    `points` is what one point of net rating adds to the final margin of a game.
    """
    players = len(high)
    member = np.zeros((players, len(fives)))
    member[fives.T, np.arange(len(fives))] = 1
    gain = net * points / GAME  # per minute
    answer = linprog(
        -gain, A_ub=np.vstack([member, -member]), b_ub=np.concatenate([high, -np.asarray(low, float)]),
        A_eq=np.ones((1, len(fives))), b_eq=[GAME], bounds=(0, None), method="highs",
    )  # fmt: skip
    if not answer.success:
        raise ValueError("no rotation fits these minute limits")
    used = np.where(answer.x > 1e-6)[0]
    order = used[np.argsort(-answer.x[used])]
    worth, cost = np.split(-answer.ineqlin.marginals, 2)
    return Plan(fives[order], answer.x[order], float(net @ answer.x / GAME), worth, cost)
