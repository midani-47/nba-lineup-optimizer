"""Write everything the web app needs into `web/data`."""

from __future__ import annotations

import base64
import json
import re
import unicodedata
from dataclasses import asdict
from datetime import date

import numpy as np
import pandas as pd

from . import minutes as habit
from . import sources
from .config import SEASON, SETTINGS, WEB_DATA
from .model import Data, Ratings, Returns, kept
from .optimize import Plan, Shape, all_fives, build, net_rating, rotation
from .teams import TEAMS
from .validate import unit_keys


def plain(name: str) -> str:
    """Name without accents, punctuation and suffixes, to match two sources."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", re.sub(r"[^a-z ]", "", text.replace("-", " ")))
    return " ".join(text.split())


def injuries(roster: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Latest status of every listed player, matched by team and name."""
    table = sources.read("injuries", SEASON)
    latest = table.as_of_date.max()
    table = table[table.as_of_date == latest]
    team_of = {f"{city} {name}": team for team, _, city, name, *_ in TEAMS}
    team_of["Los Angeles Clippers"] = team_of["LA Clippers"]
    listed = {
        (team_of.get(t), plain(n)): i
        for i, (t, n) in enumerate(zip(table.team_display_name, table.athlete_display_name, strict=True))
    }
    out = []
    for team, name in zip(roster.team_id, roster.player, strict=True):
        i = listed.get((team, plain(name)))
        if i is None:
            out.append(("", "", ""))
            continue
        row = table.iloc[i]
        status = "out" if row.status == "Out" else "doubt"
        part = "" if pd.isna(row.detail_type) else str(row.detail_type)
        back = "" if pd.isna(row.detail_return_date) else str(row.detail_return_date)[:10]
        out.append((status, part, back))
    return pd.DataFrame(out, columns=["status", "part", "back"], index=roster.index), str(latest)


def split_name(full: str, nickname: str) -> tuple[str, str]:
    if isinstance(nickname, str) and full.startswith(nickname + " "):
        return nickname, full[len(nickname) + 1 :]
    first, _, last = full.partition(" ")
    return (first, last) if last else ("", first)


def pack_correlation(cov: np.ndarray) -> tuple[str, np.ndarray]:
    """Correlations as signed bytes (upper triangle, row by row) and the standard deviations."""
    sd = np.sqrt(np.diag(cov))
    corr = cov / np.outer(sd, sd)
    upper = corr[np.triu_indices(len(sd), 1)]
    return base64.b64encode(np.clip(np.round(upper * 127), -127, 127).astype(np.int8).tobytes()).decode(), sd


def season_line(games: pd.DataFrame) -> pd.DataFrame:
    """Per-game averages of the running season."""
    played = games[(games.season == SEASON) & (games.mp > 0)]
    g = played.groupby("person_id")
    total = g[
        ["mp", "start", "pts", "orb", "drb", "ast", "stl", "blk", "tov", "fga", "fta", "fg3m", "fg3a"]
    ].sum()
    count = g.size()
    out = pd.DataFrame({"gp": count, "gs": total.start, "mpg": total.mp / count})
    for name in ("pts", "ast", "stl", "blk", "tov", "fg3m", "fg3a"):
        out[name] = total[name] / count
    out["reb"] = (total.orb + total.drb) / count
    out["ts"] = 100 * total.pts / (2 * (total.fga + 0.44 * total.fta)).replace(0, np.nan)
    return out


def lean(r: Ratings, returns: Returns, fives: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """How much the average net rating of these fives moves with each player's two ratings."""
    share = weight / weight.sum()
    kept = 1 - returns.surplus * (r.offence[fives].sum(1) > returns.knee)
    size = len(r.ids)
    offence = np.bincount(fives.ravel(), np.repeat(share * kept, 5), size)
    return np.concatenate([offence, np.bincount(fives.ravel(), np.repeat(share, 5), size)])


def plan_minutes(
    nets: np.ndarray, fives: np.ndarray, low: np.ndarray, high: np.ndarray, points: float
) -> tuple[Plan, int]:
    """Best rotation within the usual playoff range; if injuries make that impossible, a wider one."""
    for extra in range(0, 25, 2):
        try:
            return rotation(
                nets, fives, np.maximum(low - extra, 0), np.minimum(high + extra, 48), points
            ), extra
        except ValueError:
            continue
    raise ValueError("this roster cannot fill a game")


def league(
    data: Data, r: Ratings, returns: Returns, games: pd.DataFrame, bios: pd.DataFrame, params: dict, log=print
) -> dict:
    margin_sd, habits = params["margin_sd"], params["habits"]
    roster = sources.read("roster", SEASON).drop_duplicates("player_id").reset_index(drop=True)
    number = pd.Series(np.arange(data.size), index=data.ids)
    who = number[roster.player_id.to_numpy()].to_numpy()  # position in the ratings
    place = np.full(data.size, -1)
    place[who] = np.arange(len(who))  # position in the export
    status, injuries_of = injuries(roster)
    line = season_line(games).reindex(roster.player_id)

    rows = data.rows
    now = np.where(data.season == SEASON)[0]
    schedule = sources.read("schedule", SEASON).drop_duplicates("game_id")
    played = schedule[schedule.game_id.isin(rows.game_id.iloc[now])]
    minutes = games[games.season == SEASON].groupby("game_id").mp.sum().sum() / 10
    pace = 48 * data.n[now].sum() / 2 / minutes
    left = float(kept(r.lead, pace))  # what remains of an advantage after 48 minutes

    o, d, usage = r.offence, r.defence, r.known.usage
    inches = bios.inches.reindex(roster.player_id).set_axis(roster.index)
    body, shape = build(roster.position, inches), Shape()
    played_now = place[data.attack[now]]
    known = (played_now >= 0).all(axis=1)  # players who left the league are in no roster
    share = np.average(shape.allows(body, played_now[known]), weights=data.n[now][known])

    teams, recent, usual = [], np.zeros(len(roster)), np.zeros(len(roster))
    for team, code, city, name, conference, main, second in TEAMS:
        ours = np.where(roster.team_id == team)[0]
        g = played[(played.home_team_id == team) | (played.away_team_id == team)].sort_values("game_date")
        won = np.where(g.home_team_id == team, g.home_wl, g.away_wl) == "W"
        last = g.game_id.to_numpy()[-habit.RECENT_GAMES :]

        mine = games[games.game_id.isin(last) & (games.team_id == team)].groupby("person_id").mp
        ids = roster.player_id.iloc[ours]
        recent[ours] = (mine.sum() / len(last)).reindex(ids).fillna(0)
        typical = mine.mean().reindex(ids).fillna(line.mpg.reindex(ids)).fillna(0)
        usual[ours] = typical.round(1)  # as the app sees it

        in_recent = np.isin(rows.game_id.to_numpy()[now], last) & ~rows.decided.to_numpy()[now]
        attack = now[in_recent & (rows.off_team.to_numpy()[now] == team)]
        net_used = r.net(data.attack[attack], returns)
        by_five = pd.DataFrame(
            {"key": unit_keys(data.attack[attack], data.size), "n": data.n[attack], "row": attack}
        )
        by_five = by_five[np.isin(data.attack[attack], who[ours]).all(axis=1)]  # still together
        most = by_five.groupby("key").agg(n=("n", "sum"), row=("row", "first")).sort_values("n").iloc[-1]

        def plan(players):
            fives = all_fives(players)
            fives = fives[shape.allows(body, fives)]
            nets = net_rating(o[who], d[who], usage[who], returns, fives)
            fewest, most = habit.limits(habits, usual[players])
            hurt = (status.status.iloc[players] == "out").to_numpy()
            fewest[hurt] = 0  # nobody has to play straight after an injury
            found, extra = plan_minutes(
                nets, np.searchsorted(players, fives), fewest, most, left * pace / 100
            )
            return fives[np.argmax(nets)], float(nets.max()), players[found.fives], found, extra

        five, five_net, used, best, extra = plan(ours[(status.status.iloc[ours] != "out").to_numpy()])
        healthy = plan(ours)[3]
        # uncertainty of the gain: how the difference depends on every single rating
        now_lean = lean(r, returns, data.attack[attack], data.n[attack])
        shift = lean(r, returns, who[used], best.minutes) - now_lean
        gain_sd = float(np.sqrt(shift @ r.cov @ shift))
        # the app needs the same for any other rotation; players who left the league are a small rest
        ends_of = now_lean.reshape(2, -1)
        seen_now = np.where((np.abs(ends_of).max(axis=0) > 1e-6) & (place >= 0))[0]
        gone = now_lean * np.tile(place < 0, 2)
        rest = float(gone @ r.cov @ gone)

        ends = [now[rows[side].to_numpy()[now] == team] for side in ("off_team", "def_team")]
        real = [100 * data.pts[e].sum() / data.n[e].sum() for e in ends]
        teams.append({
            "id": team, "code": code, "city": city, "name": name, "conference": conference,
            "colors": [main, second],
            "won": int(won.sum()), "lost": int((~won).sum()), "net": round(real[0] - real[1], 2),
            "recent": {
                "games": int(len(last)), "net": round(float(np.average(net_used, weights=data.n[attack])), 3),
                "most_used": [int(place[p]) for p in data.attack[int(most.row)]],
                "lean": [[int(place[p]), *(round(float(e), 5) for e in ends_of[:, p])] for p in seen_now],
                "rest": round(rest, 5),
            },
            "best": {
                "five": [int(p) for p in five], "net": round(five_net, 3), "rotation": round(best.net, 3),
                "gain_sd": round(gain_sd, 3), "healthy": round(healthy.net, 3), "extra": extra,
            },
        })  # fmt: skip

    names = [split_name(a, b) for a, b in zip(roster.player, roster.nickname, strict=True)]
    team_index = {t[0]: i for i, t in enumerate(TEAMS)}
    both = np.concatenate([who, who + data.size])
    packed, sd = pack_correlation(r.cov[np.ix_(both, both)])
    window = games[games.date > rows.date.max() - pd.Timedelta(days=SETTINGS.window_days)]
    seen = window.groupby("person_id")[["off", "def"]].sum().sum(axis=1).reindex(roster.player_id).fillna(0)
    born = bios.born.reindex(roster.player_id)

    def rounded(values, digits):
        return [None if pd.isna(v) else round(float(v), digits) for v in values]

    players = {
        "id": roster.player_id.astype(int).tolist(),
        "first": [n[0] for n in names], "last": [n[1] for n in names],
        "team": [team_index[t] for t in roster.team_id],
        "num": roster.num.fillna("").astype(str).tolist(), "position": body.position.tolist(),
        "age": rounded((pd.Timestamp(date.today()) - born).dt.days / 365.25, 1),
        "inches": rounded(body.inches, 0),
        **{k: body[k].astype(int).tolist() for k in ("guard", "big", "centre")},
        "o": rounded(o[who], 3), "d": rounded(d[who], 3),
        "eo": rounded(r.expected_offence[who], 3), "ed": rounded(r.expected_defence[who], 3),
        "sdo": rounded(sd[: len(who)], 3), "sdd": rounded(sd[len(who) :], 3),
        "usage": rounded(usage[who], 2), "seen": seen.astype(int).tolist(),
        "recent": rounded(recent, 1), "usual": rounded(usual, 1),
        "status": status.status.tolist(), "injury": status.part.tolist(), "back": status.back.tolist(),
        **{c: rounded(line[c], 1) for c in line.columns},
    }  # fmt: skip
    matched = int((status.status != "").sum())
    log(f"  {len(roster)} players, {matched} on the injury list, pace {pace:.1f}")
    return {
        "meta": {
            "season": f"{SEASON - 1}-{SEASON % 100:02d}", "through": str(rows.date.max().date()),
            "built": str(date.today()), "injuries": injuries_of, "games": int(len(played)),
        },
        "model": {
            "home": round(r.home, 4), "pace": round(float(pace), 3), "margin_sd": round(margin_sd, 3),
            "lead": round(r.lead, 5), "kept": round(left, 5),
            "sigma2": round(r.sigma2, 4), "habits": habits, "fatigue": params["fatigue"],
            "shape": {**asdict(shape), "share": round(float(share), 4)},
            "returns": returns.to_dict(),
        },
        "teams": teams, "players": players, "correlation": packed,
        "fives": observed_fives(data, r, returns, now, place),
    }  # fmt: skip


def observed_fives(
    data: Data, r: Ratings, returns: Returns, now: np.ndarray, place: np.ndarray, least: int = 6
) -> list[list]:
    """Every five of this season that could still play together, with its record.

    Each entry: five players, possessions and points at both ends, and the net rating the
    model expected against the opponents that were really faced, home court and score included.
    """
    offence = r.offence[data.attack[now]].sum(1)
    offence = offence + returns.of(offence, r.known.usage[data.attack[now]])
    defence = r.defence[data.defend[now]].sum(1)
    expected = (offence - defence + data.context(now) @ [r.home, r.lead]) * data.n[now]
    sides = []
    for fives, name in ((data.attack[now], "off"), (data.defend[now], "def")):
        t = pd.DataFrame(np.sort(place[fives], axis=1), columns=list("abcde"))
        t["n"], t["pts"], t["exp"] = data.n[now], data.pts[now], expected
        t = t[t.a >= 0]  # everybody is still in the league
        sides.append(t.groupby(list("abcde")).sum().add_suffix("_" + name))
    both = sides[0].join(sides[1], how="inner").reset_index()
    both = both[both.n_off + both.n_def >= least]
    exp = both.exp_off / both.n_off - both.exp_def / both.n_def
    counts = both[[*"abcde", "n_off", "n_def", "pts_off", "pts_def"]].astype(int).to_numpy().tolist()
    return [[*row, round(float(e), 1)] for row, e in zip(counts, exp, strict=True)]


def history(table: pd.DataFrame) -> dict:
    """Net rating of today's players at the start of every block since 2017."""
    ids = sources.read("roster", SEASON).player_id.unique()
    table = table[table.id.isin(ids) & (table.seen > 200)]
    dates = sorted(table.date.unique())
    spot = {d: i for i, d in enumerate(dates)}
    out = {}
    for player, g in table.groupby("id"):
        out[int(player)] = [
            [spot[d], round(float(o), 1), round(float(f), 1)]
            for d, o, f in zip(g.date, g.offence, g.defence, strict=True)
        ]
    return {"dates": [str(pd.Timestamp(d).date()) for d in dates], "players": out}


def write(name: str, content: dict) -> int:
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    text = json.dumps(content, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    (WEB_DATA / name).write_text(text, encoding="utf-8")
    return len(text)
