"""The app explains itself in plain sentences. Each of them has to agree with the numbers.

Numbers inside sentences come from the data. The judgements around them ("mostly luck", "a little
better") do not, so every test names the words and checks what they claim. If a new training run
or a new wording breaks one of these tests, read the sentence again and correct it.
"""

import json
from statistics import median

import numpy as np
import pytest
from scipy.stats import chi2

from lineuplab import shots
from lineuplab.config import WEB

SOURCE = " ".join(f.read_text() for f in (WEB / "js").glob("*.js"))


@pytest.fixture(scope="module")
def e():
    return json.loads((WEB / "data" / "evidence.json").read_text())


@pytest.fixture(scope="module")
def league():
    return json.loads((WEB / "data" / "league.json").read_text())


def said(*words):
    for w in words:
        assert w in SOURCE, f"these words are gone, so this test needs another look: {w}"


# ---------------------------------------------------------------------- how we know it works


def test_a_better_five_on_paper_is_better_on_the_floor(e):
    said("A better five on paper is better on the floor", "for every point promised, about one point was")
    said("For every point that a change of five promised")
    inside = e["calibration"]["inside"]
    assert abs(inside["slope"] - 1) < 0.1 and inside["se"] < 0.05


def test_the_favourite_of_the_model(e):
    said("Its favourite beats the coach\\'s habit and the best record")
    rules = e["rules"]["all"]
    for other in ("used", "record"):
        assert rules[other]["behind"] > 2 * rules[other]["behind_se"]
    said("was no better than any other regular five", "too few games for a verdict")
    assert rules["record"]["outcome"] < rules["all"]["outcome"] + rules["record"]["se"]
    late = e["rules"]["test"]["used"]
    assert abs(late["behind"]) < 2 * late["behind_se"]


def test_every_part_earns_its_place(e):
    said("Every part of the model earns its place", "so no model comes close to 1")
    for seasons in ("test", "tuning"):
        corr = {m["model"]: m[seasons]["corr"] for m in e["ladder"]}
        assert max(corr["raw"], 0) < min(corr["rapm"], corr["box"])
        assert max(corr["rapm"], corr["box"]) < corr["additive"] < corr["full"] < 0.6


def test_win_chances_mean_what_they_say(e):
    said("Win chances mean what they say")
    bins = e["win"]["bins"]
    off = [
        (b["won"] - b["promised"]) / (b["promised"] * (1 - b["promised"]) / b["games"]) ** 0.5 for b in bins
    ]
    assert sum(abs(z) < 2 for z in off) >= 0.7 * len(off) and max(map(abs, off)) < 4
    assert e["win"]["right"] > e["win"]["home"] + 0.05


# ---------------------------------------------------------------------- more than five players


def test_what_players_do_to_each_other(e):
    said("There is only one ball", "Somebody has to be the first option")
    said("Stars add up to a little less than their parts")
    said("five players share one ball", "the strongest attacks add up to less than their parts")
    said("A five without a first option falls short of its ratings")
    for seasons in ("all", "tuning", "test"):
        r = e["returns"][seasons]
        for effect in ("usage", "first", "surplus"):
            assert r[effect] > 2 * r[f"{effect}_se"], (seasons, effect)
        assert r["surplus"] < 1


def test_the_three_effects_hold_from_season_to_season(e):
    said("One season alone is too short for a verdict", "saw nothing of it")
    seasons = e["returns"]["seasons"]
    assert [s["season"] for s in seasons] == list(range(2018, 2018 + len(seasons)))
    for effect in ("usage", "first", "surplus"):
        value, se = (np.array([s[k] for s in seasons]) for k in (effect, f"{effect}_se"))
        spread = (((value - np.average(value, weights=se**-2)) / se) ** 2).sum()
        assert spread < chi2.ppf(0.95, len(value) - 1), effect  # no more than chance explains
        assert (value[0] > 2 * se[0]) == (effect == "surplus")
        if effect == "first":
            assert np.median(se) > e["returns"]["all"][effect] / 2


def test_the_rest_of_the_mix(e):
    said("The rest of the mix is already in the ratings", "The first option stands out in both")
    first, *others = e["traits"]
    assert first["name"] == "Usage of the first option"
    assert all(first[k]["value"] > 3 * first[k]["se"] for k in ("tuning", "test"))
    both = [min(abs(t[k]["value"]) for k in ("tuning", "test")) for t in others]
    assert max(both) < 0.6 * min(first[k]["value"] for k in ("tuning", "test"))


def test_a_hot_start_is_mostly_luck(e):
    said("A hot start of a five is mostly luck", "says almost nothing about the second")
    said("A hot start is mostly luck", "says almost nothing about the next")
    c = e["chemistry"]
    assert abs(c["surprise"]) < 0.05 and c["surprise_high"] < 0.1
    said("The model says far more about the next stretch than the five\\'s own record")
    assert c["model"] > 2 * c["raw"]


def test_familiar_fives(e):
    said("Familiar fives are a little better", "It is small and uncertain, so it is not in the ratings")
    bands = e["chemistry"]["familiarity"]
    assert all(0 < b["net"] < 2 and b["net"] < 4 * b["se"] for b in bands[-2:])
    said("fives that had never met before stayed within half a point per 100 of their prediction on average")
    assert bands[0]["from"] == 0 and abs(bands[0]["net"]) < 0.5


# ----------------------------------------------------------------------- what else moves the score


def test_leads_melt(e):
    said("Leads melt", "A side in front plays below its rating, and more so the further it is ahead")
    said("The further ahead, the more it loses")
    net = [b["net"] for b in e["leads"]["curve"]]
    third = len(net) // 3
    assert 0.5 > max(net[:third]) and median(net[:third]) > median(net[third:-third]) > median(net[-third:])
    assert all(e["leads"][k]["slope"] < -5 * e["leads"][k]["se"] for k in ("tuning", "test"))


def test_tired_legs(e, league):
    said(
        "Tired legs cost something, but not much", "Five extra minutes for the best players cost a few tenths"
    )
    whole, late = e["fatigue"]["all"], e["fatigue"]["late"]
    assert late["per_minute"] < whole["per_minute"] < 0
    assert -1 < 5 * whole["per_minute"] < -0.2
    said("much less than most suggested rotations gain")
    gains = [t["best"]["rotation"] - t["recent"]["net"] for t in league["teams"]]
    assert median(gains) > 3 * -5 * whole["per_minute"]


# ------------------------------------------------------------------------------------- the rest


def test_every_dot_is_a_shot():
    said(f"Every dot is one of the last {shots.LAST} shots")
    assert json.loads((WEB / "data" / "shots.json").read_text())["last"] == shots.LAST


def test_what_the_box_score_is_worth(e):
    said("A steal is worth as much")
    total = {v["name"]: v["offence"] + v["defence"] for v in e["events"]}
    assert abs(total["Steal"] - total["Made three"]) < 0.5
    said("not 3, because the possession would have brought a point anyway")
    assert 1.5 < total["Made three"] < 2.5


def test_the_line_up_rule_has_its_reasons(e, league):
    said("of the other kinds there are too few to learn from")
    shapes = {s["name"]: s for s in e["shapes"]}
    assert shapes["short"]["net"] < -2 * shapes["short"]["se"]
    assert all(shapes[k]["share"] < 0.003 for k in ("centres", "no_guard", "bigs", "tall"))
    assert all(shapes[k]["net"] > -2 * shapes[k]["se"] for k in ("tall_inside", "three_bigs"))
    said("at most three bigs, at most two pure centres")
    shape = league["model"]["shape"]
    assert (shape["guards"], shape["bigs"], shape["centres"]) == (1, 3, 2)


def test_where_to_be_careful(e):
    said("The ranges are slightly too narrow")
    inside = e["intervals"]["inside"]
    assert 0.44 < inside["50"] < 0.5 and 0.72 < inside["80"] < 0.8 and 0.91 < inside["95"] < 0.95
    said("differ somewhat more than chance explains, above all in defence")
    assert 1.1 < e["drift"]["offence"] < e["drift"]["defence"] < 3
    said("Home court and the melting of leads have become weaker")
    for before, after in (e["drift"]["home"], e["drift"]["lead"]):
        assert abs(after) < abs(before)
