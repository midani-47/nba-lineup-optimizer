"""Walk-forward tests: every prediction uses only what was known before the games it is about.

Each season is cut into three blocks. For every block the model is refitted from scratch on
earlier games, then predicts the block given who was on court.

One trap shapes the design of these tests. A five that starts well is given more minutes, so
any filter such as "fives with at least 100 possessions" quietly selects lucky fives and
makes a sound model look wrong. Here a five is only ever selected by what was known *before*
the games it is judged on, or not selected at all: every possession counts.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.stats import norm

from . import sources
from .config import SETTINGS, TEST_SEASONS, TUNING_SEASONS, Settings
from .features import NAMES, Scout
from .model import Data, Ratings, Returns, Weights, add_moments, calendar, fit, kept, learn_weights, window

FIRST_TEST = 2018  # 2017 is needed to learn the first set of weights
REGULAR = 50  # possessions at each end that make a five "regular", always counted beforehand
SPREAD = 1.42  # variance of the points on one possession

#: Everything compared in the ladder, from naive to final.
LADDER = {
    "home": "Home court only",
    "raw": "Raw plus-minus of the five, averaged",
    "rapm": "Adjusted plus-minus alone",
    "box": "Box-score expectation alone",
    "additive": "Expectation and plus-minus combined",
    "full": "Combined, with the effects of playing together",
}


@dataclass
class Walk:
    rows: pd.DataFrame  # one line per grouped possession, with the prediction of every model
    units: pd.DataFrame  # one line per regular five and block
    history: pd.DataFrame  # every player's ratings at the start of every block
    weights: Weights  # learned from all blocks, for the live model
    returns: Returns
    drift: dict  # do weights learned on early and on late seasons agree?


def unit_keys(fives: np.ndarray, size: int) -> np.ndarray:
    """One integer per five (players are sorted, so the order never matters)."""
    key = np.zeros(len(fives), dtype=np.int64)
    for column in np.sort(fives, axis=1).T:
        key = key * size + column
    return key


def raw_plus_minus(data: Data, cut: pd.Timestamp, settings: Settings) -> np.ndarray:
    """Points scored and allowed with each player on court, relative to average, unadjusted."""
    idx, decay = window(data, cut, settings)
    n, pts = data.n[idx] * decay, data.pts[idx] * decay
    level = pts.sum() / n.sum()
    out = []
    for fives, sign in ((data.attack[idx], 1), (data.defend[idx], -1)):
        seen = np.bincount(fives.ravel(), np.repeat(n, 5), data.size)
        scored = np.bincount(fives.ravel(), np.repeat(pts, 5), data.size)
        out.append(sign * (scored + 300 * level) / (seen + 300) - sign * level)
    return np.concatenate(out) / 5  # the average of the five


def units_of_block(
    data: Data, forecast: pd.DataFrame, r: Ratings, returns: Returns, keys: np.ndarray
) -> pd.DataFrame:
    """Observed and predicted net rating in one block of the fives named in `keys`.

    `score` is the part of both that comes from having been ahead or behind.
    """
    idx = forecast.row.to_numpy()
    n, pts = data.n[idx], data.pts[idx]
    both = np.concatenate([unit_keys(data.attack[idx], data.size), unit_keys(data.defend[idx], data.size)])
    unique, first, inverse = np.unique(both, return_index=True, return_inverse=True)
    on_off, on_def = inverse[: len(idx)], inverse[len(idx) :]
    n_off, n_def = np.bincount(on_off, n, len(unique)), np.bincount(on_def, n, len(unique))
    chosen = np.where(np.isin(unique, keys) & (n_off > 0) & (n_def > 0))[0]
    place = np.full(len(unique), -1)
    place[chosen] = np.arange(len(chosen))

    def average(side, seen):
        use = np.where(place[side] >= 0)[0]
        return sp.csr_matrix(
            (n[use] / seen[side[use]], (place[side[use]], use)), shape=(len(chosen), len(idx))
        )

    offence, defence = average(on_off, n_off), average(on_def, n_def)
    contrast = ((offence - defence) @ data.design(idx)).tocsr()
    fives = np.vstack([data.attack[idx], data.defend[idx]])[first[chosen]]
    teams = np.concatenate([data.rows.off_team.to_numpy()[idx], data.rows.def_team.to_numpy()[idx]])
    rate, full, score = 100 * pts / n, forecast.full.to_numpy(), forecast.score.to_numpy()
    return pd.DataFrame({
        "key": unique[chosen], "team": teams[first[chosen]], "n_off": n_off[chosen], "n_def": n_def[chosen],
        "observed": offence @ rate - defence @ rate,
        "predicted": offence @ full - defence @ full,
        "score": offence @ score - defence @ score,
        "rating": r.net(fives, returns),
        "var_model": np.asarray((contrast @ r.cov * contrast.toarray()).sum(1)).ravel(),
        "var_luck": 1e4 * r.sigma2 * (1 / n_off[chosen] + 1 / n_def[chosen]),
    })  # fmt: skip


def records(data: Data, idx: np.ndarray) -> pd.DataFrame:
    """Raw net rating of every five in these possessions, and its possessions at the scarcer end."""
    sides = []
    for fives in (data.attack[idx], data.defend[idx]):
        t = pd.DataFrame({"n": data.n[idx], "pts": data.pts[idx]})
        sides.append(t.groupby(unit_keys(fives, data.size)).sum())
    both = sides[0].join(sides[1], how="outer", lsuffix="_off", rsuffix="_def").fillna(0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        net = 100 * (both.pts_off / both.n_off - both.pts_def / both.n_def)
    return pd.DataFrame({"least": both[["n_off", "n_def"]].min(axis=1), "net": net})


def together_before(data: Data) -> tuple[np.ndarray, np.ndarray]:
    """Possessions each attacking and defending five had played together before that day."""
    keys = np.concatenate([unit_keys(data.attack, data.size), unit_keys(data.defend, data.size)])
    table = pd.DataFrame({"key": keys, "day": np.tile(data.day, 2), "n": np.tile(data.n, 2)})
    daily = table.groupby(["key", "day"]).n.sum().reset_index().sort_values(["key", "day"])
    daily["before"] = daily.groupby("key").n.cumsum() - daily.n
    before = daily.set_index(["key", "day"]).before
    found = before.reindex(pd.MultiIndex.from_arrays([keys, np.tile(data.day, 2)])).to_numpy()
    return found[: len(data.n)], found[len(data.n) :]


def usual_level(rows: pd.DataFrame, column: str, team: str, games: int = 5) -> np.ndarray:
    """Average rating of the fives a team used in its previous five games of the season."""
    t = pd.DataFrame({
        "team": rows[team], "season": rows.season, "day": rows.day, "game_id": rows.game_id,
        "x": rows.n * rows[column], "n": rows.n,
    })  # fmt: skip
    g = t.groupby(["team", "season", "day", "game_id"])[["x", "n"]].sum().reset_index().sort_values("day")
    past = g.groupby(["team", "season"])[["x", "n"]].rolling(games, min_periods=1, closed="left").sum()
    past = past.reset_index(level=[0, 1], drop=True)
    g["usual"] = past.x / past.n
    return t[["team", "game_id"]].merge(g[["team", "game_id", "usual"]], how="left").usual.to_numpy()


def walk(data: Data, scout: Scout, settings: Settings = SETTINGS, log=print) -> Walk:
    seasons = [int(y) for y in np.unique(data.season)]
    blocks = calendar(data.rows, [y for y in seasons if y >= FIRST_TEST - 1])
    for b in blocks:
        b.known = scout.on(b.start)
        add_moments(data, b)
    opening = next(b for b in blocks if b.season == FIRST_TEST and b.part == 0)
    weight = opening.known.weight
    centre = np.average(opening.known.inputs, axis=0, weights=weight)
    scale = np.sqrt(np.average((opening.known.inputs - centre) ** 2, axis=0, weights=weight)) + 1e-9
    sigma2 = float(data.pts2.sum() / data.n.sum() - (data.pts.sum() / data.n.sum()) ** 2)
    classic = replace(settings, ridge_offence=2000.0, ridge_defence=2000.0)
    rows, units, history = [], [], []

    def returns_so_far() -> Returns:
        return Returns.learn(pd.concat(rows)) if len(rows) >= 3 else Returns()

    for b in blocks:
        if b.season < FIRST_TEST:
            continue
        weights = learn_weights(blocks, b.start, scale, sigma2, settings)
        attack, defend, n = data.attack[b.idx], data.defend[b.idx], data.n[b.idx]
        rating = fit(data, b.known, weights, b.start, settings).centre(attack, defend, n)
        rapm = fit(data, b.known, weights, b.start, classic, covariance=False, expect=False)
        returns = returns_so_far()
        history.append(pd.DataFrame({
            "date": b.start, "id": data.ids, "offence": rating.offence, "defence": rating.defence,
            "seen": b.known.weight,
        }))  # fmt: skip

        x = data.design(b.idx)
        mean = 100 * data.pts[b.idx].sum() / n.sum()
        score = rating.lead * data.lead[b.idx]  # every model gets the same help from the score
        context = rating.home * data.home[b.idx] + score
        offence, defence = rating.offence[attack].sum(1), rating.defence[defend].sum(1)
        usage, top = b.known.usage[attack].sum(1), b.known.usage[attack].max(1)

        def centred(values, n=n, mean=mean):
            return values - np.average(values, weights=n) + mean

        additive = centred(offence - defence + context)
        observed = 100 * data.pts[b.idx] / n
        info = data.rows.iloc[b.idx]
        out = pd.DataFrame({
            "row": b.idx, "season": b.season, "part": b.part,
            "game_id": info.game_id.to_numpy(), "day": data.day[b.idx],
            "off_team": info.off_team.to_numpy(), "def_team": info.def_team.to_numpy(),
            "home_off": info.home_off.to_numpy(), "n": n, "observed": observed,
            "offence": offence, "defence": defence, "usage": usage, "top": top, "level": mean,
            "per_point": rating.lead, "score": centred(score) - mean,
            "home": centred(context),
            "raw": centred(100 * (x @ raw_plus_minus(data, b.start, settings)) + context),
            "rapm": centred(x @ np.concatenate([rapm.offence, rapm.defence]) + context),
            "box": centred(100 * (x @ weights.expectation(b.known)) + context),
            "additive": additive, "full": centred(additive + returns(offence, usage, top)),
            "missed": observed - additive,
        })  # fmt: skip
        rows.append(out)

        # fives that were regulars earlier in the season, and those that become regulars in this block
        so_far = np.where((data.season == b.season) & (data.rows.date.to_numpy() < np.datetime64(b.start)))[0]
        past, now = records(data, so_far), records(data, b.idx)
        keys = np.union1d(past.index[past.least >= REGULAR], now.index[now.least >= REGULAR])
        table = units_of_block(data, out, rating, returns, keys)
        past = past.reindex(table.key)
        units.append(table.assign(
            season=b.season, part=b.part, before=past.least.fillna(0).to_numpy(), record=past.net.to_numpy(),
        ))  # fmt: skip
        s = game_score(out, "full")
        log(
            f"  {b.start:%d/%m/%Y} to {b.end - pd.Timedelta(days=1):%d/%m/%Y}: "
            f"margin correlation {s['corr']:.3f}, "
            f"usage {returns.usage:.2f}, first option {returns.first:.2f}, surplus {returns.surplus:.2f}"
        )

    all_rows = pd.concat(rows, ignore_index=True)
    before = together_before(data)
    all_rows["together_off"], all_rows["together_def"] = (side[all_rows.row] for side in before)
    final = learn_weights(blocks, blocks[-1].end, scale, sigma2, settings)
    tables = (pd.concat(t, ignore_index=True) for t in (units, history))
    middle = seasons[len(seasons) // 2]
    halves = ([b for b in blocks if b.season < middle], [b for b in blocks if b.season >= middle])
    early, late = (learn_weights(half, blocks[-1].end, scale, sigma2, settings) for half in halves)
    return Walk(all_rows, *tables, final, returns_so_far(), {"from": middle, **drift(early, late)})


def drift(a: Weights, b: Weights) -> dict:
    """What changed from one half of the seasons to the other.

    For the box-score weights the difference in units of its own uncertainty, where 1 is pure
    chance; for home court and the melting of leads both values.
    """
    k, cov, out = len(NAMES), a.cov + b.cov, {}
    for side, part in (("offence", slice(0, k)), ("defence", slice(k, 2 * k))):
        gap = getattr(a, side) - getattr(b, side)
        out[side] = float(gap @ np.linalg.solve(cov[part, part], gap) / k)
    return out | {"home": [100 * a.home, 100 * b.home], "lead": [100 * a.lead, 100 * b.lead]}


# ---------------------------------------------------------------------------------- summaries


def games_of(rows: pd.DataFrame, model: str) -> pd.DataFrame:
    """Predicted and actual home margin of every game, given who was on court but not the score."""
    sign = np.where(rows.home_off, 1, -1) * rows.n / 100
    table = pd.DataFrame({
        "game_id": rows.game_id, "season": rows.season, "per_point": rows.per_point, "sides": rows.n / 2,
        "actual": sign * rows.observed, "even": sign * rows.level,
        "better": sign * (rows[model] - rows.score - rows.level),
    })  # fmt: skip
    first, total = {c: (c, "first") for c in ("season", "per_point")}, ("sides", "actual", "even", "better")
    g = table.groupby("game_id").agg(**first, **{c: (c, "sum") for c in total})
    return g[["season", "actual"]].assign(predicted=g.even + kept(g.per_point, g.sides) * g.better)


def game_score(rows: pd.DataFrame, model: str) -> dict:
    g = games_of(rows, model)
    before = (rows.observed - rows.level - rows.score) ** 2  # knowing nothing but season and score
    gain = np.average(before - (rows.observed - rows[model]) ** 2, weights=rows.n) / 10
    return {
        "corr": float(np.corrcoef(g.actual, g.predicted)[0, 1]) if model != "home" else 0.0,
        "rmse": float(np.sqrt(((g.actual - g.predicted) ** 2).mean())),
        "gain": float(gain),  # thousandths of squared points per possession
        "games": int(len(g)),
    }


def ladder(rows: pd.DataFrame) -> list[dict]:
    out = []
    for model, label in LADDER.items():
        entry = {"model": model, "label": label}
        for name, seasons in (("tuning", TUNING_SEASONS), ("test", TEST_SEASONS)):
            entry[name] = game_score(rows[rows.season.isin(seasons)], model)
        out.append(entry)
    return out


def _bins(x: pd.Series, y: pd.Series, n: pd.Series, count: int) -> list[dict]:
    """Average x and y in groups with the same number of possessions."""
    order = np.argsort(x.to_numpy(), kind="stable")
    x, y, n = (v.to_numpy()[order] for v in (x, y, n))
    group = np.minimum((np.cumsum(n) / n.sum() * count).astype(int), count - 1)
    out = []
    for g in range(count):
        k = group == g
        out.append({
            "predicted": float(np.average(x[k], weights=n[k])),
            "observed": float(np.average(y[k], weights=n[k])),
            "se": float(100 * np.sqrt(SPREAD / n[k].sum())), "possessions": int(n[k].sum()),
        })  # fmt: skip
    return out


def slopes(columns: list[pd.Series], y: pd.Series, n: pd.Series, game: pd.Series) -> list[dict]:
    """Weighted regression of outcome on prediction; 1 means the size of the differences is right."""
    x = np.column_stack([np.ones(len(y)), *columns])
    w = n.to_numpy()[:, None]
    inverse = np.linalg.inv((x * w).T @ x)
    b = inverse @ ((x * w).T @ y.to_numpy())
    score = pd.DataFrame(x * w * (y.to_numpy() - x @ b)[:, None]).groupby(game.to_numpy()).sum().to_numpy()
    se = np.sqrt(np.diag(inverse @ (score.T @ score) @ inverse))
    return [{"slope": float(a), "se": float(s)} for a, s in zip(b[1:], se[1:], strict=True)]


def calibration(rows: pd.DataFrame) -> dict:
    """Predicted against actual scoring, over all possessions and inside each team.

    "Inside" compares a five with the level of the fives its own team used in the previous
    five games. This is the comparison a lineup optimiser lives on.
    """
    correction = rows.full - rows.additive
    even = rows.level + rows.score
    r = rows.assign(ahead=rows.full - even, scored=rows.observed - even, total=rows.offence + correction)
    usual_off, usual_def = usual_level(r, "total", "off_team"), usual_level(r, "defence", "def_team")
    r["between"] = usual_off - usual_def
    r["inside"] = (r.total - usual_off) - (r.defence - usual_def)
    r["home_edge"] = r.ahead - (r.total - r.defence)
    known = r[r.between.notna()]
    between, inside = slopes(
        [known.between, known.inside], known.scored - known.home_edge, known.n, known.game_id
    )
    rest = known.scored - known.home_edge - known.between
    return {
        "possessions": int(r.n.sum()),
        "all": slopes([r.ahead], r.scored, r.n, r.game_id)[0],
        "all_bins": _bins(r.ahead, r.scored, r.n, 12),
        "between": between,
        "inside": inside,
        "inside_bins": _bins(
            known.inside, rest - np.average(rest - known.inside, weights=known.n), known.n, 12
        ),
    }


def intervals(units: pd.DataFrame) -> dict:
    """How often the net rating of a regular five fell inside the 50%, 80% and 95% intervals."""
    var = units.var_model + units.var_luck
    z = (units.observed - units.predicted) / np.sqrt(var)
    return {
        "units": int(len(units)),
        "possessions": int((units.n_off + units.n_def).sum()),
        "inside": {str(q): float((np.abs(z) < norm.ppf(0.5 + q / 200)).mean()) for q in (50, 80, 95)},
        "bias": float(np.average(units.observed - units.predicted, weights=1 / var)),
        "bias_se": float(1 / np.sqrt((1 / var).sum())),
    }


def familiarity(rows: pd.DataFrame) -> list[dict]:
    """Net rating above prediction by how long the five had played together before that day."""
    edges = [0, 1, 50, 200, 600, np.inf]
    missed = rows.observed - rows.full
    out = []
    for a, b in zip(edges[:-1], edges[1:], strict=True):
        off = (rows.together_off >= a) & (rows.together_off < b)
        dfn = (rows.together_def >= a) & (rows.together_def < b)
        n_off, n_def = rows.n[off].sum(), rows.n[dfn].sum()
        net = np.average(missed[off], weights=rows.n[off]) - np.average(missed[dfn], weights=rows.n[dfn])
        out.append({
            "from": int(a), "to": None if b == np.inf else int(b), "net": float(net),
            "se": float(100 * np.sqrt(SPREAD / n_off + SPREAD / n_def)), "possessions": int(n_off + n_def),
        })  # fmt: skip
    return out


def chemistry(units: pd.DataFrame, rows: pd.DataFrame) -> dict:
    """Does a regular five that beat its prediction do so again in the next block?

    A five on a lucky run is ahead, and leads melt. So the next stretch and its forecast are
    both taken as at a level score; otherwise luck itself would pull the forecast down.
    """
    u = units.assign(
        surprise=units.observed - units.predicted,
        outcome=units.observed - units.score, forecast=units.predicted - units.score,
    )  # fmt: skip
    past = u[u[["n_off", "n_def"]].min(axis=1) >= REGULAR]  # the next block may be of any length
    both = past.merge(u, on=["key", "season"], suffixes=("_past", "_next"))
    both = both[both.part_next == both.part_past + 1]
    w = (1 / (both.var_luck_past + both.var_luck_next)).to_numpy()

    def corr(x, y, w):
        x, y = x - np.average(x, weights=w), y - np.average(y, weights=w)
        return (w * x * y).sum() / np.sqrt((w * x**2).sum() * (w * y**2).sum())

    past, after = both.surprise_past.to_numpy(), both.surprise_next.to_numpy()
    rng = np.random.default_rng(1)
    draws = [corr(past[k], after[k], w[k]) for k in (rng.integers(0, len(w), len(w)) for _ in range(2000))]
    return {
        "pairs": int(len(both)),
        "raw": float(corr(both.observed_past.to_numpy(), both.outcome_next.to_numpy(), w)),
        "model": float(corr(both.forecast_next.to_numpy(), both.outcome_next.to_numpy(), w)),
        "surprise": float(corr(past, after, w)),
        "surprise_low": float(np.quantile(draws, 0.025)),
        "surprise_high": float(np.quantile(draws, 0.975)),
        "familiarity": familiarity(rows),
    }


def returns_evidence(rows: pd.DataFrame) -> dict:
    """What additive forecasts miss, by total usage, by first option and by total offence.

    The three go together in real fives, so each curve shows what is left after the other two.
    """
    together = Returns.learn(rows)
    parts = together.parts(rows.offence, rows.usage, rows.top)

    def alone(season):
        found = Returns.learn(season).to_dict()
        return {k: found[k] for k in found if k.removesuffix("_se") in parts}

    def curve(part, column, edges):
        left = rows.missed - sum(v for k, v in parts.items() if k != part)
        out = []
        for a, b in zip(edges[:-1], edges[1:], strict=True):
            inside = (rows[column] >= a) & (rows[column] < b)
            n = rows.n[inside]
            if n.sum() >= 2000:
                out.append({
                    "x": float(np.average(rows[column][inside], weights=n)),
                    "missed": float(np.average(left[inside], weights=n)),
                    "se": float(100 * np.sqrt(SPREAD / n.sum())), "possessions": int(n.sum()),
                })  # fmt: skip
        return out

    return {
        "usage": curve("usage", "usage", [0, 80, 85, 90, 95, 100, 105, 110, 115, 120, 125, 300]),
        "first": curve("first", "top", [0, 20, 22, 24, 26, 28, 30, 32, 34, 99]),
        "offence": curve("surplus", "offence", [-99, -10, -7, -4, -2, 0, 2, 4, 6, 8, 11, 99]),
        "all": together.to_dict(),
        "tuning": Returns.learn(rows[rows.season.isin(TUNING_SEASONS)]).to_dict(),
        "test": Returns.learn(rows[rows.season.isin(TEST_SEASONS)]).to_dict(),
        "seasons": [{"season": int(s), **alone(g)} for s, g in rows.groupby("season")],
    }


def rules(units: pd.DataFrame) -> dict:
    """Pick one regular five per team and block by a rule, then see how it did in the next games.

    Outcomes are corrected for opponents and home court, and pooled over possessions.
    """
    where = ["season", "part", "team"]
    u = units[units.before >= REGULAR]
    u = u.assign(outcome=u.rating + u.observed - u.predicted, weight=1 / u.var_luck)
    u = u[u.groupby(where).key.transform("size") >= 2]
    out, picks = {}, {}
    for name, column in (("model", "rating"), ("record", "record"), ("used", "before"), ("all", None)):
        chosen = u.loc[u.groupby(where)[column].idxmax()] if column else u
        picks[name] = chosen.set_index(where).sort_index()
        out[name] = {
            "choices": int(len(chosen)),
            "outcome": float(np.average(chosen.outcome, weights=chosen.weight)),
            "promised": float(np.average(chosen.rating, weights=chosen.weight)),
            "se": float(1 / np.sqrt(chosen.weight.sum())),
        }
    # Two rules often pick the same five, so their difference is judged by redrawing whole choices.
    rng = np.random.default_rng(1)
    draws = rng.integers(0, len(picks["model"]), (4000, len(picks["model"])))
    for name in ("used", "record"):
        mean = []
        for pick in (picks["model"], picks[name]):
            y, w = pick.outcome.to_numpy(), pick.weight.to_numpy()
            mean.append((y * w)[draws].sum(1) / w[draws].sum(1))
        out[name]["behind"] = out["model"]["outcome"] - out[name]["outcome"]
        out[name]["behind_se"] = float((mean[0] - mean[1]).std())
        out[name]["same"] = float((picks["model"].key.to_numpy() == picks[name].key.to_numpy()).mean())
    return out


#: Box-score events as sums of the model's inputs: a made three is an attempt and a make.
EVENTS = {
    "Made three": ("fg3a", "fg3m"), "Missed three": ("fg3a",),
    "Made two": ("fg2a", "fg2m"), "Missed two": ("fg2a",),
    "Made free throw": ("fta", "ftm"), "Missed free throw": ("fta",),
    "Assist": ("ast",), "Turnover": ("tov",),
    "Offensive rebound": ("orb",), "Defensive rebound": ("drb",),
    "Steal": ("stl",), "Block": ("blk",), "Foul": ("pf",),
}  # fmt: skip


def events(weights: Weights) -> list[dict]:
    """How much better a player's expected rating is with one more event per 100 possessions."""
    k, out = len(NAMES), []
    learned = np.concatenate([weights.offence, weights.defence, [weights.home, weights.lead]])
    for name, parts in EVENTS.items():
        entry = {"name": name}
        for side, shift in (("offence", 0), ("defence", k)):
            pick = np.zeros(len(learned))
            for p in parts:
                pick[shift + NAMES.index(p)] = 100 / weights.scale[NAMES.index(p)]
            entry[side] = float(pick @ learned)
            entry[f"{side}_se"] = float(np.sqrt(pick @ weights.cov @ pick))
        out.append(entry)
    return out


def win_probability(rows: pd.DataFrame) -> dict:
    """Spread of game margins around the prediction, and whether win chances come true."""
    g = games_of(rows, "full")
    seasons = sorted(g.season.unique())
    score = pd.concat(
        [sources.read("schedule", int(y), ["game_id", "home_pts", "away_pts"]) for y in seasons]
    )
    score = score.drop_duplicates("game_id").set_index("game_id")
    g["won"] = (score.home_pts > score.away_pts).reindex(g.index)
    g["p"] = np.nan
    for y in seasons[1:]:
        past = g[g.season < y]
        g.loc[g.season == y, "p"] = norm.cdf(
            g.predicted[g.season == y] / (past.actual - past.predicted).std()
        )
    test = g[g.season.isin(TEST_SEASONS)]
    edges = [0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.01]
    table = []
    for a, b in zip(edges[:-1], edges[1:], strict=True):
        here = test[(test.p >= a) & (test.p < b)]
        if len(here) >= 20:
            table.append(
                {"promised": float(here.p.mean()), "won": float(here.won.mean()), "games": int(len(here))}
            )
    return {
        "sd": float((test.actual - test.predicted).std()),
        "bins": table,
        "right": float(((test.p > 0.5) == test.won).mean()),
        "home": float(test.won.mean()),
        "brier": float(((test.p - test.won) ** 2).mean()),
        "games": int(len(test)),
    }


def summarise(w: Walk) -> dict:
    test = w.rows[w.rows.season.isin(TEST_SEASONS)]
    tuning = w.rows[w.rows.season.isin(TUNING_SEASONS)]
    regular = w.units[w.units.before >= REGULAR]
    return {
        "test_seasons": list(TEST_SEASONS),
        "tuning_seasons": list(TUNING_SEASONS),
        "ladder": ladder(w.rows),
        "calibration": calibration(test),
        "calibration_tuning": {k: v for k, v in calibration(tuning).items() if not k.endswith("bins")},
        "intervals": intervals(regular[regular.season.isin(TEST_SEASONS)]),
        "chemistry": chemistry(w.units, w.rows),
        "returns": returns_evidence(w.rows),
        "rules": {"all": rules(w.units), "test": rules(w.units[w.units.season.isin(TEST_SEASONS)])},
        "win": win_probability(w.rows),
        "events": events(w.weights),
        "drift": w.drift,
    }
