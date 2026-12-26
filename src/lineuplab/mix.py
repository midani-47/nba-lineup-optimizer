"""Does the mix of a five matter beyond its players?

Basketball wisdom says that a five needs shooting, a playmaker, size and somebody who protects
the rim. All of that is in the ratings already, through the players who bring it. The question
here is whether the mix adds something on top: do the misses of the walk-forward forecasts
depend on a trait of the whole five?

* `traits` tests a list of such traits, separately in the tuning and in the test seasons. The
  usage of the first option stood out in the tuning seasons, held in the test seasons and is
  part of the model since; see `model.Returns`.
* `shapes` tests line-ups of an unusual build. It is the reason for the limits in
  `optimize.Shape`.
"""

from __future__ import annotations

import numpy as np

from .config import TEST_SEASONS, TUNING_SEASONS
from .features import Known, Scout
from .model import Data, Returns, calendar
from .optimize import Shape, build
from .validate import SPREAD, Walk, slopes

HARDLY = 3.0  # threes tried per 100 possessions; below this nobody has to be guarded out there


def _table(known: Known, inches: np.ndarray, offence: np.ndarray, defence: np.ndarray) -> dict:
    """Name of a trait, the end of the court where it should help, and its value for given fives."""
    r = {c: known.rates[c].to_numpy() for c in ("fg3a", "ast", "orb", "blk", "stl")}
    return {
        "Usage of the first option": ("off", lambda five: Returns().option(known.usage[five].max(1))),
        "Threes taken": ("off", lambda five: r["fg3a"][five].sum(1)),
        "Players who hardly shoot threes": ("off", lambda five: (r["fg3a"][five] < HARDLY).sum(1)),
        "Assists": ("off", lambda five: r["ast"][five].sum(1)),
        "Best passer": ("off", lambda five: r["ast"][five].max(1)),
        "Offensive rebounds": ("off", lambda five: r["orb"][five].sum(1)),
        "Height in attack": ("off", lambda five: inches[five].sum(1)),
        "Weakest attacker": ("off", lambda five: offence[five].min(1)),
        "Height in defence": ("def", lambda five: inches[five].sum(1)),
        "Best shot blocker": ("def", lambda five: r["blk"][five].max(1)),
        "Steals": ("def", lambda five: r["stl"][five].sum(1)),
        "Weakest defender": ("def", lambda five: defence[five].min(1)),
    }


def traits(walk: Walk, data: Data, scout: Scout) -> list[dict]:
    """Points per 100 that a five gains for one standard deviation more of a trait.

    Every trait is tested next to the corrections that the model makes anyway, so an effect here
    is something that players and corrections together do not explain.
    """
    rows = walk.rows.reset_index(drop=True)
    inches = scout.bios.inches.fillna(scout.bios.inches.median()).to_numpy()
    values: dict[str, np.ndarray] = {}
    ends: dict[str, str] = {}
    starts = {(b.season, b.part): b.start for b in calendar(data.rows, sorted(rows.season.unique()))}
    for key, g in rows.groupby(["season", "part"]):
        then = walk.history[walk.history.date == starts[key]].set_index("id").reindex(data.ids)
        table = _table(scout.on(starts[key]), inches, then.offence.to_numpy(), then.defence.to_numpy())
        for name, (end, of) in table.items():
            five = (data.attack if end == "off" else data.defend)[g.row]
            values.setdefault(name, np.zeros(len(rows)))[g.index] = of(five)
            ends[name] = end

    r = Returns()
    terms = [-r.square(rows.usage), r.option(rows.top), -r.excess(rows.offence)]

    def effect(name: str, use: np.ndarray) -> dict:
        v, n = values[name][use].astype(float), rows.n[use]
        spread = np.sqrt(np.average((v - np.average(v, weights=n)) ** 2, weights=n))
        first = name == next(iter(values))  # the one trait that is a term itself
        beside = [t[use] for k, t in enumerate(terms) if not (first and k == 1)]
        found = slopes([v / spread, *beside], rows.missed[use], n, rows.game_id[use])[0]
        sign = 1 if ends[name] == "off" else -1  # fewer points allowed are good
        return {"value": sign * found["slope"], "se": found["se"]}

    sets = {"tuning": TUNING_SEASONS, "test": TEST_SEASONS}
    use = {k: rows.season.isin(s).to_numpy() for k, s in sets.items()}
    return [
        {"name": name, "end": ends[name], **{k: effect(name, m) for k, m in use.items()}} for name in values
    ]


def shapes(walk: Walk, data: Data, scout: Scout, shape: Shape | None = None) -> list[dict]:
    """How real fives of an unusual build did against their prediction, both ends together."""
    rows, shape = walk.rows, shape or Shape()
    who = build(scout.bios.position, scout.bios.inches)
    count = {
        end: {c: who[c].to_numpy(float)[side[rows.row]].sum(1) for c in ("guard", "big", "centre", "inches")}
        for end, side in (("off", data.attack), ("def", data.defend))
    }
    low, high = shape.inches
    kinds = {
        "short": lambda c: c["inches"] < low,
        "centres": lambda c: c["centre"] > shape.centres,
        "no_guard": lambda c: c["guard"] < shape.guards,
        "bigs": lambda c: c["big"] > shape.bigs,
        "tall": lambda c: c["inches"] > high,
        "tall_inside": lambda c: (c["inches"] > high - 6) & (c["inches"] <= high),  # tall, but allowed
        "three_bigs": lambda c: (c["big"] == shape.bigs) & (c["centre"] <= shape.centres),  # the same
    }
    miss, n = (rows.observed - rows.full).to_numpy(), rows.n.to_numpy()
    out = []
    for name, of in kinds.items():
        off, dfn = of(count["off"]), of(count["def"])
        entry = {"name": name, "share": float(n[off].sum() / n.sum()), "possessions": int(n[off].sum())}
        if off.any() and dfn.any():
            entry["net"] = float(
                np.average(miss[off], weights=n[off]) - np.average(miss[dfn], weights=n[dfn])
            )
            entry["se"] = float(100 * np.sqrt(SPREAD / n[off].sum() + SPREAD / n[dfn].sum()))
        out.append(entry)
    return out


def evidence(walk: Walk, data: Data, scout: Scout) -> dict:
    return {"traits": traits(walk, data, scout), "shapes": shapes(walk, data, scout)}
