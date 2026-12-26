"""The rating model.

Step 1, additive ratings:

    points on a possession = season average + home edge + effect of the score
                             + the five attackers' offence - the five defenders' defence + luck

Every player has an offence and a defence value. Both start from an expectation based on the
box score, age, height and role, and move away from it as far as the plus-minus evidence
justifies. In statistical terms: Gaussian ridge regression around an informative prior, with
the full posterior covariance kept, because the uncertainty of a lineup depends on it.

The score matters because leads melt: the further a side is ahead, the less it scores and the
more it allows. Good teams lead more often, so without this term their players would look worse
than they are. With it, a rating describes play at a level score, and `kept` says how much of an
advantage is left at the end of a game.

The weights of the box-score expectation are learned only from what happened *afterwards*:
what was known on a date is matched with points scored after that date. Learning them on the
same games would count a player's lucky streak twice, once in the box score and once in the
plus-minus, and make every rating overconfident.

Step 2, playing together: on offence five players are not simply the sum of their parts.
`Returns` holds the three corrections that the additive ratings' own past errors ask for.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import groupby

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.linalg import cho_factor, cho_solve

from .config import SETTINGS, Settings
from .features import NAMES, Known
from .possessions import DEF, OFF

FREE = 1e-6  # numerically zero penalty for the terms that are not shrunk
EPOCH = pd.Timestamp("2015-01-01")


class Data:
    """Grouped possessions with players numbered 0 to P-1."""

    def __init__(self, rows: pd.DataFrame, ids: np.ndarray | None = None):
        self.rows = rows
        self.ids = np.unique(rows[OFF + DEF].to_numpy()) if ids is None else np.asarray(ids)
        self.size = len(self.ids)
        number = pd.Series(np.arange(self.size), index=self.ids)
        self.attack = number[rows[OFF].to_numpy().ravel()].to_numpy().reshape(-1, 5)
        self.defend = number[rows[DEF].to_numpy().ravel()].to_numpy().reshape(-1, 5)
        self.n = rows.n.to_numpy(float)
        self.pts = rows.pts.to_numpy(float)
        self.pts2 = rows.pts2.to_numpy(float)
        self.season = rows.season.to_numpy()
        self.home = np.where(rows.home_off, 0.5, -0.5)
        self.lead = rows.lead.to_numpy(float)  # of the attacking side
        self.lead2, self.lead_pts = rows.lead2.to_numpy(float), rows.lead_pts.to_numpy(float)
        self.day = (rows.date - EPOCH).dt.days.to_numpy()

    def design(self, idx: np.ndarray) -> sp.csr_matrix:
        """+1 for the five attackers, -1 for the five defenders (good defence is positive)."""
        m = len(idx)
        row = np.repeat(np.arange(m), 5)
        shape = (m, self.size)
        attack = sp.csr_matrix((np.ones(5 * m), (row, self.attack[idx].ravel())), shape=shape)
        defend = sp.csr_matrix((-np.ones(5 * m), (row, self.defend[idx].ravel())), shape=shape)
        return sp.hstack([attack, defend]).tocsr()

    def context(self, idx: np.ndarray) -> np.ndarray:
        """Home court and score: known before a possession, but not made by the ten players."""
        return np.column_stack([self.home[idx], self.lead[idx]])


@dataclass
class Weights:
    """The box-score expectation: points per possession for one standard deviation of each input."""

    scale: np.ndarray
    offence: np.ndarray
    defence: np.ndarray
    home: float
    lead: float  # for every point that the attacking side is ahead
    cov: np.ndarray  # of [offence, defence, home, lead]
    through: str = ""  # last day of the games they were learned from

    def expectation(self, known: Known) -> np.ndarray:
        x = known.inputs / self.scale
        return np.concatenate([x @ self.offence, x @ self.defence])

    def to_dict(self) -> dict:
        return {
            "names": NAMES, "scale": self.scale.tolist(), "offence": self.offence.tolist(),
            "defence": self.defence.tolist(), "home": self.home, "lead": self.lead,
            "cov": self.cov.tolist(), "through": self.through,
        }  # fmt: skip

    @classmethod
    def from_dict(cls, d: dict) -> Weights:
        if d["names"] != NAMES:
            raise ValueError("params.json was made for other inputs, run `lineuplab train`")
        arrays = {k: np.asarray(d[k], float) for k in ("scale", "offence", "defence", "cov")}
        return cls(**arrays, home=d["home"], lead=d["lead"], through=d["through"])


def kept(lead: float | np.ndarray, possessions: float | np.ndarray) -> np.ndarray:
    """Share of an advantage that is left in the final margin, because leads melt.

    A side that is m points ahead scores `lead` * m per 100 possessions more than its rating
    says (`lead` is negative), and the other side `lead` * m less. So per possession at each
    end the margin grows by (rating + 2 * lead * m) / 100. This is the solution of that
    equation after `possessions` at each end, divided by the simple sum.
    """
    melt = -2 * np.asarray(lead) * possessions / 100
    with np.errstate(invalid="ignore"):
        return np.where(melt == 0, 1, -np.expm1(-melt) / melt)


@dataclass
class Returns:
    """What the attack of a five gains or loses against the sum of its players, per 100 possessions.

    * Usage. There is one ball. Five players whose usual usage adds up to 100 can all play
      their usual game; the further the total is from 100, the more the five loses.
    * First option. Somebody has to create the shots. A five gains with the usage of its most
      used player, up to the point where that is enough.
    * Surplus. Up to a knee the players' offence simply adds up. Above it, part of every
      further point is lost.

    All terms are shifted so that the average real possession has a correction of zero.
    Outside the usage range seen in real games the first curve continues as a straight line.
    """

    usage: float = 0.0  # points lost per (10 usage points away from 100) squared
    usage_se: float = 0.0
    first: float = 0.0  # points gained per usage point of the first option
    first_se: float = 0.0
    surplus: float = 0.0  # share of the offence above the knee that is lost
    surplus_se: float = 0.0
    mean_square: float = 0.0
    mean_first: float = 0.0
    mean_excess: float = 0.0
    knee: float = 4.0  # this and `enough` were chosen on the tuning seasons
    enough: float = 28.0
    low: float = 75.0  # 99.8% of real possessions lie between low and high
    high: float = 130.0

    def square(self, usage: np.ndarray) -> np.ndarray:
        u = (np.asarray(usage, float) - 100) / 10
        edge = np.clip(u, (self.low - 100) / 10, (self.high - 100) / 10)
        return edge**2 + 2 * edge * (u - edge)

    def option(self, top: np.ndarray) -> np.ndarray:
        return np.minimum(np.asarray(top, float), self.enough)

    def excess(self, offence: np.ndarray) -> np.ndarray:
        return np.maximum(np.asarray(offence, float) - self.knee, 0)

    def parts(self, offence: np.ndarray, usage: np.ndarray, top: np.ndarray) -> dict[str, np.ndarray]:
        """The corrections one by one. `usage` is the total of the five, `top` its highest value."""
        return {
            "usage": -self.usage * (self.square(usage) - self.mean_square),
            "first": self.first * (self.option(top) - self.mean_first),
            "surplus": -self.surplus * (self.excess(offence) - self.mean_excess),
        }

    def __call__(self, offence: np.ndarray, usage: np.ndarray, top: np.ndarray) -> np.ndarray:
        return sum(self.parts(offence, usage, top).values())

    def of(self, offence: np.ndarray, usage: np.ndarray) -> np.ndarray:
        """The correction for fives whose players' usage is given one by one in the last axis."""
        return self(offence, usage.sum(-1), usage.max(-1))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def learn(cls, rows: pd.DataFrame) -> Returns:
        """Fit the corrections to the points per 100 that additive forecasts `missed`."""
        out = cls()
        missed, n, game = (rows[c].to_numpy() for c in ("missed", "n", "game_id"))
        square, option, excess = out.square(rows.usage), out.option(rows.top), out.excess(rows.offence)
        x = np.column_stack([np.ones_like(square), -square, option, -excess])
        inverse = np.linalg.inv((x * n[:, None]).T @ x)
        b = inverse @ ((x * n[:, None]).T @ missed)
        score = pd.DataFrame(x * (n * (missed - x @ b))[:, None]).groupby(game).sum().to_numpy()
        se = np.sqrt(np.diag(inverse @ (score.T @ score) @ inverse))  # games are the independent units
        out.usage, out.first, out.surplus = map(float, b[1:])
        out.usage_se, out.first_se, out.surplus_se = map(float, se[1:])
        out.mean_square, out.mean_first, out.mean_excess = (
            float(np.average(v, weights=n)) for v in (square, option, excess)
        )
        return out


@dataclass
class Block:
    """A stretch of games, what was known the day before it began, and its cross-products."""

    season: int
    part: int
    start: pd.Timestamp
    end: pd.Timestamp
    idx: np.ndarray
    known: Known | None = None
    xx: np.ndarray | None = None
    xy: np.ndarray | None = None


def calendar(rows: pd.DataFrame, seasons: list[int]) -> list[Block]:
    """Three blocks per season: opening to 15 December, to 15 February, to the end."""
    special = {2020: ("2019-12-15", "2020-02-10"), 2021: ("2021-02-15", "2021-04-10")}
    blocks = []
    for y in seasons:
        dates = rows.date[rows.season == y]
        if dates.empty:
            continue
        first, stop = dates.min(), dates.max() + pd.Timedelta(days=1)
        inner = [pd.Timestamp(c) for c in special.get(y, (f"{y - 1}-12-15", f"{y}-02-15"))]
        cuts = [first, *[c for c in inner if c < stop], stop]
        for part, (a, b) in enumerate(zip(cuts[:-1], cuts[1:], strict=True)):
            blocks.append(Block(y, part, a, b, np.where((rows.date >= a) & (rows.date < b))[0]))
    return blocks


def add_moments(data: Data, block: Block) -> None:
    """Centred cross-products of one block for [offence, defence, home, lead]."""
    idx, n, pts = block.idx, data.n[block.idx], data.pts[block.idx]
    x = sp.hstack([data.design(idx), sp.csr_matrix(data.context(idx))]).tocsr()
    xx, xy = np.asarray((x.T @ x.multiply(n[:, None]).tocsr()).todense()), x.T @ pts
    # the lead alone changes inside a group of possessions; see `possessions.group`
    xx[-1, -1], xy[-1] = data.lead2[idx].sum(), data.lead_pts[idx].sum()
    mean = x.T @ n / n.sum()
    block.xx, block.xy = xx - n.sum() * np.outer(mean, mean), xy - mean * pts.sum()


def learn_weights(
    blocks: list[Block], before: pd.Timestamp, scale: np.ndarray, sigma2: float, settings: Settings = SETTINGS
) -> Weights:
    """Regress what happened in each finished block on what was known when it began.

    A player who is better than the box score says is so on every possession of the season.
    Counting those possessions as independent would make the weights look far more certain than
    they are. So every player gets a deviation per season, as large as the penalties of `fit`
    expect it to be, and the deviations are integrated out.

    All seasons teach the box-score weights equally. Home court and the melting of leads have
    become weaker over the years, so for these two recent seasons count more, as in `fit`.
    """
    k = len(NAMES)
    every = 2 * k + 2  # home and lead come last
    m, v = np.zeros((every, every)), np.zeros(every)
    recent_m, recent_v = np.zeros((2, every)), np.zeros(2)
    last = pd.Timestamp.min
    for _, season in groupby((b for b in blocks if b.end <= before), key=lambda b: b.season):
        whole, right = np.zeros((every, every)), np.zeros(every)
        # cross-products of the deviations: with themselves, with the weights, with the points
        own, shared, seen = 0.0, 0.0, 0.0
        for b in season:
            size = len(b.known.weight)
            h = np.zeros((2 * size + 2, every))
            h[:size, :k] = h[size : 2 * size, k : 2 * k] = b.known.inputs / scale
            h[-2, -2] = h[-1, -1] = 1
            xh = b.xx @ h
            whole, right = whole + h.T @ xh, right + h.T @ b.xy
            own, shared, seen = own + b.xx[:-2, :-2], shared + xh[:-2], seen + b.xy[:-2]
            last = b.end - pd.Timedelta(days=1)
        played = np.diag(own) > 0
        pull = np.repeat([settings.ridge_offence, settings.ridge_defence], size)[played]
        solved = cho_solve(cho_factor(own[np.ix_(played, played)] + np.diag(pull)), shared[played])
        whole, right = whole - shared[played].T @ solved, right - solved.T @ seen[played]
        m, v = m + whole, v + right
        fade = 0.5 ** ((before - last).days / settings.half_life_days)
        recent_m, recent_v = recent_m + fade * whole[-2:], recent_v + fade * right[-2:]
    penalty = np.full(every, settings.ridge_weights)
    penalty[-2:] = FREE
    factor = cho_factor(m + np.diag(penalty))
    w, cov = cho_solve(factor, v), sigma2 * cho_solve(factor, np.eye(every))
    w[-2:] = np.linalg.solve(recent_m[:, -2:], recent_v - recent_m[:, :-2] @ w[:-2])
    cov[-2:], cov[:, -2:] = 0, 0
    cov[-2:, -2:] = sigma2 * np.linalg.inv(recent_m[:, -2:])
    return Weights(scale, w[:k], w[k : 2 * k], float(w[-2]), float(w[-1]), cov, str(last.date()))


@dataclass
class Ratings:
    """Posterior of every player's offence and defence, in points per 100 at a level score."""

    ids: np.ndarray
    offence: np.ndarray
    defence: np.ndarray
    expected_offence: np.ndarray  # what the box score alone says
    expected_defence: np.ndarray
    cov: np.ndarray | None  # of [offence, defence], in (points per 100)^2
    home: float
    lead: float  # points per 100 for every point that the attacking side is ahead
    known: Known
    sigma2: float  # variance of the points on one possession

    def centre(self, attack: np.ndarray, defend: np.ndarray, n: np.ndarray) -> Ratings:
        """Move the zero so that the average five on court in these possessions sums to zero."""
        off = np.average(self.offence[attack].sum(1), weights=n) / 5
        dfn = np.average(self.defence[defend].sum(1), weights=n) / 5
        self.offence, self.expected_offence = self.offence - off, self.expected_offence - off
        self.defence, self.expected_defence = self.defence - dfn, self.expected_defence - dfn
        return self

    def net(self, fives: np.ndarray, returns: Returns) -> np.ndarray:
        """Net rating of each five against an average five on a neutral court."""
        off = self.offence[fives].sum(-1)
        return off + self.defence[fives].sum(-1) + returns.of(off, self.known.usage[fives])


def window(data: Data, cut: pd.Timestamp, settings: Settings) -> tuple[np.ndarray, np.ndarray]:
    """Rows before `cut` and how much each still counts."""
    age = (cut - EPOCH).days - data.day
    idx = np.where((age > 0) & (age <= settings.window_days))[0]
    return idx, 0.5 ** (age[idx] / settings.half_life_days)


def fit(
    data: Data, known: Known, weights: Weights, cut: pd.Timestamp, settings: Settings = SETTINGS,
    covariance: bool = True, expect: bool = True,
) -> Ratings:  # fmt: skip
    """Combine the box-score expectation with all plus-minus evidence before `cut`.

    Home court and the effect of the score are known from `weights`. With `expect=False`
    everybody starts at average, which is classical regularised plus-minus.
    """
    p = data.size
    idx, decay = window(data, cut, settings)
    w = data.n[idx] * decay
    seasons = (data.season[idx][:, None] == np.unique(data.season[idx])).astype(float)
    x = sp.hstack([data.design(idx), sp.csr_matrix(seasons)]).tocsr()
    a = np.asarray((x.T @ x.multiply(w[:, None]).tocsr()).todense())
    b = x.T @ (decay * data.pts[idx] - w * (data.context(idx) @ [weights.home, weights.lead]))
    mean = (decay * data.pts[idx]).sum() / w.sum()
    sigma2 = float((decay * data.pts2[idx]).sum() / w.sum() - mean**2)

    prior = np.zeros(a.shape[0])
    if expect:
        prior[: 2 * p] = weights.expectation(known)
    penalty = np.full(a.shape[0], FREE)
    penalty[:p], penalty[p : 2 * p] = settings.ridge_offence, settings.ridge_defence
    factor = cho_factor(a + np.diag(penalty))
    theta = prior + cho_solve(factor, b - a @ prior)

    cov = None
    if covariance:
        inverse = cho_solve(factor, np.eye(a.shape[0]))[: 2 * p, : 2 * p]
        cov = sigma2 * inverse
        if expect:  # the weights of the expectation are estimates too
            k = len(NAMES)
            h = np.zeros((2 * p, 2 * k))
            h[:p, :k] = h[p:, k:] = known.inputs / weights.scale
            pull = inverse @ (penalty[: 2 * p, None] * h)
            cov = cov + pull @ weights.cov[: 2 * k, : 2 * k] @ pull.T
        cov = 1e4 * cov
    return Ratings(
        data.ids, 100 * theta[:p], 100 * theta[p : 2 * p], 100 * prior[:p], 100 * prior[p : 2 * p],
        cov, 100 * weights.home, 100 * weights.lead, known, sigma2,
    )  # fmt: skip
