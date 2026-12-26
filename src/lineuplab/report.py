"""Write docs/RESULTS.md and the table in the README, so that quoted numbers can never go stale."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from .config import ROOT

TARGET = ROOT / "docs" / "RESULTS.md"
README = ROOT / "README.md"
MARKS = ("<!-- results -->", "<!-- /results -->")  # the README keeps its table between these
HALVES = ("tuning", "test")

SHAPES = {
    "short": "Shorter than the lower limit",
    "no_guard": "No guard",
    "centres": "Three or more pure centres",
    "bigs": "Four or more bigs",
    "tall": "Taller than the upper limit",
    "tall_inside": "Tall, but still allowed (the last 6 inches)",
    "three_bigs": "Three bigs, still allowed",
}


def season(year: int) -> str:
    return f"{year - 1}-{year % 100:02d}"


def span(years: Sequence[int]) -> str:
    return f"{season(years[0])} to {season(years[-1])}"


def pm(value: float, se: float, digits: int = 2) -> str:
    return f"{round(value, digits) + 0.0:+.{digits}f} ± {se:.{digits}f}"  # + 0.0 turns -0.0 into 0.0


def percent(share: float, digits: int = 1) -> str:
    return f"{100 * share:.{digits}f}%"


def reach(low: int, high: int | None) -> str:
    return f"{low} or more" if high is None else f"{low} to {high}" if high > low else f"{low}"


def table(head: list[str], rows: list[list]) -> str:
    """Markdown table; the first column is text, the others are numbers."""
    lines = [head, ["---", *["---:"] * (len(head) - 1)], *rows]
    return "\n".join("| " + " | ".join(str(c) for c in line) + " |" for line in lines)


def _games(e: dict) -> list[str]:
    win, slopes = e["win"], (e["calibration_tuning"], e["calibration"])
    ladder = [
        [m["label"], *(f"{m[h]['corr']:.3f}" for h in HALVES), *(f"{m[h]['rmse']:.2f}" for h in HALVES)]
        + [f"{m['test']['gain']:.2f}"]
        for m in e["ladder"]
    ]
    delivered = [
        [name, *(f"{s[key]['slope']:.3f} ± {s[key]['se']:.3f}" for s in slopes)]
        for name, key in (("All differences", "all"), ("Between", "between"), ("Inside", "inside"))
    ]
    return [
        "## Forecasting games",
        "Margin of a game, knowing who was on court but not the score. The typical miss is the root mean "
        "squared error in points. The gain is what a model explains on single possessions beyond season "
        "level and score, in thousandths of squared points.",
        table(
            ["Model", "Correlation, tuning", "test", "Typical miss, tuning", "test", "Gain, test"],
            ladder,
        ),
        f"The side with the better chance won {percent(win['right'])} of {win['games']:,} test games, the "
        f"home team {percent(win['home'])}. Brier score of the win chances: {win['brier']:.4f}.",
        table(
            ["Promised to the home team", "Won", "Games"],
            [[percent(b["promised"], 0), percent(b["won"], 0), b["games"]] for b in win["bins"]],
        ),
        "## Points delivered for every point promised",
        "Slope of the outcome on the forecast; 1 is ideal. *Between* compares games and teams. *Inside* "
        "asks what happens when a team changes its five against its own usual level.",
        table(["", "Tuning", "Test"], delivered),
    ]


def _fives(e: dict) -> list[str]:
    ranges, rules = e["intervals"], (e["rules"]["all"], e["rules"]["test"])
    picks = [
        [name, *(pm(r[key]["outcome"], r[key]["se"]) for r in rules)]
        for name, key in (
            ("Favourite of the model", "model"),
            ("Most used five", "used"),
            ("Any regular five", "all"),
            ("Best record so far", "record"),
        )
    ]
    leads = [
        [f"Lead of the model over the {name}", *(pm(r[key]["behind"], r[key]["behind_se"]) for r in rules)]
        for name, key in (("most used five", "used"), ("best record", "record"))
    ]
    return [
        "## Are the ranges honest?",
        f"Share of {ranges['units']:,} cases that ended inside the range stated beforehand. A case is a "
        "regular five in one third of a season.",
        table(["Range", "Ended inside"], [[f"{k}%", percent(v)] for k, v in ranges["inside"].items()]),
        f"On average these fives did {pm(ranges['bias'], ranges['bias_se'])} against their forecast.",
        "## Choosing a five",
        "At the start of every period each rule picks one of the regular fives of every team. Shown is the "
        "net rating of its pick in the games that followed.",
        table(["Rule", f"Since {season(2018)}", "Test seasons only"], picks + leads),
        f"Number of choices: {rules[0]['model']['choices']} in all seasons, "
        f"{rules[1]['model']['choices']} in the test seasons.",
    ]


def _mix(e: dict) -> list[str]:
    fitted, chem = [e["returns"][k] for k in ("tuning", "test", "all")], e["chemistry"]
    used = fitted[-1]
    effects = [
        [name, *(pm(f[key], f[f"{key}_se"], 3) for f in fitted)]
        for name, key in (
            ("Points lost per squared 10 usage points away from 100", "usage"),
            (f"Points gained per usage point of the first option, up to {used['enough']:.0f}", "first"),
            (f"Share of the offence above {used['knee']:+.0f} that is lost", "surplus"),
        )
    ]
    alone = [
        [season(f["season"]), *(pm(f[key], f[f"{key}_se"]) for key in ("usage", "first", "surplus"))]
        for f in e["returns"]["seasons"]
    ]
    traits = [[t["name"], *(pm(t[h]["value"], t[h]["se"]) for h in HALVES)] for t in e["traits"]]
    builds = [
        [SHAPES[s["name"]], percent(s["share"], 2), f"{s['possessions']:,}"]
        + [pm(s["net"], s["se"], 1) if "net" in s else ""]
        for s in e["shapes"]
    ]
    together = [
        ["never" if b["from"] == 0 else reach(b["from"], b["to"] and b["to"] - 1)]
        + [pm(b["net"], b["se"]), f"{b['possessions']:,}"]
        for b in chem["familiarity"]
    ]
    return [
        "## What players do to each other",
        table(["Effect on the offence of a five", "Tuning", "Test", "In use"], effects),
        f"The values in use come from all seasons, including {alone[0][0]}, which is in neither set. "
        "Season by season:",
        table(["Season", "One ball", "First option", "Surplus"], alone),
        "Traits of a five, tested next to these three effects: points per 100 for one standard deviation "
        "more. Positive is good for the five that has the trait.",
        table(["Trait", "Tuning", "Test"], traits),
        "Fives of an unusual build against their forecast, both ends together.",
        table(["Build", "Share of play", "Possessions", "Net against the forecast"], builds),
        "Fives by the number of possessions they had played together before.",
        table(["Together before", "Net against the forecast", "Possessions"], together),
        f"{chem['pairs']:,} times a regular five played on in the next period. Correlation with its next "
        f"net rating: forecast of the model {chem['model']:.3f}, its record {chem['raw']:.3f}. Correlation "
        f"of its surprise with its next surprise: {chem['surprise']:.3f}, 95% range "
        f"{chem['surprise_low']:.3f} to {chem['surprise_high']:.3f}.",
    ]


def _moments(e: dict) -> list[str]:
    leads, tired, drift = e["leads"], e["fatigue"], e["drift"]
    every = (*HALVES, "all")
    curve = [
        [reach(b["from"], b["to"]), pm(b["net"], b["se"], 1), f"{b['possessions']:,}"] for b in leads["curve"]
    ]
    per = [
        ["Attack, for every point ahead", *(pm(leads[k]["slope"], leads[k]["se"], 3) for k in every)],
        ["Five, for every minute beyond its usual load"]
        + [pm(tired[k]["per_minute"], tired[k]["se"]) for k in every],
    ]
    events = [
        [v["name"], *(pm(v[side], v[f"{side}_se"]) for side in ("offence", "defence"))] for v in e["events"]
    ]
    return [
        "## Leads and tired legs",
        table(["Lead in points", "Side in front against its rating", "Possessions"], curve),
        table(["Points per 100 possessions", "Tuning", "Test", "All"], per),
        f"The ratings use {pm(leads['per_point'], leads['se'], 3)} per point of lead. In fourth quarters an "
        f"extra minute goes with {pm(tired['late']['per_minute'], tired['late']['se'])}.",
        "## What one more event per 100 possessions is worth",
        "Points per 100 in the expectation for a player, before any plus-minus evidence.",
        table(["Event", "Offence", "Defence"], events),
        f"Weights learned before and since {season(drift['from'])} differ by {drift['offence']:.2f} "
        f"(offence) and {drift['defence']:.2f} (defence) in units where 1 is pure chance. Home court went "
        f"from {drift['home'][0]:.2f} to {drift['home'][1]:.2f} points per 100, the effect of one point of "
        f"lead from {drift['lead'][0]:.3f} to {drift['lead'][1]:.3f}.",
    ]


def _data(e: dict) -> list[str]:
    seasons = [
        [season(a["season"]), *(f"{a[k]:,}" for k in ("games", "games_used", "possessions"))]
        + [percent(a["plus_minus_exact"]), percent(a["plus_minus_within_2"])]
        for a in e["audits"]
    ]
    return [
        "## Check of the data",
        "Plus-minus of every player in every game, rebuilt from the possessions and compared with the "
        "official figure.",
        table(["Season", "Games", "Used", "Possessions", "Exactly equal", "Within 2 points"], seasons),
    ]


def text(e: dict) -> str:
    """The whole report as Markdown."""
    through = date.fromisoformat(e["audits"][-1]["last_game"])
    head = [
        "# Results",
        "Written by `lineuplab train`; the next training run replaces this file. What the words mean and "
        "how the tests work is explained in [METHOD.md](METHOD.md).",
        f"* Tuning seasons: {span(e['tuning_seasons'])}. The settings of the model were chosen on these.\n"
        f"* Test seasons: {span(e['test_seasons'])}, through {through:%d/%m/%Y}.\n"
        "* Every forecast uses only games that were over before its period began.\n"
        "* ± is one standard error. Net ratings are points per 100 possessions.",
    ]
    return "\n\n".join([*head, *_games(e), *_fives(e), *_mix(e), *_moments(e), *_data(e)]) + "\n"


def summary(e: dict) -> str:
    """The most important results, for the README."""
    full, inside, rules = e["ladder"][-1]["test"], e["calibration"]["inside"], e["rules"]["all"]
    rows = [
        [f"Correlation between forecast and real margin of a game, {full['games']:,} test games"]
        + [f"{full['corr']:.2f}"],
        ["Points delivered for every point promised when a team changes its five"]
        + [f"{inside['slope']:.2f} ± {inside['se']:.2f}"],
        ["Regular fives that ended inside their 80% range", percent(e["intervals"]["inside"]["80"], 0)],
        ["Games won by the side with the better chance", percent(e["win"]["right"], 0)],
        ["Lead of the model's favourite five over the one the coach uses most, points per 100"]
        + [pm(rules["used"]["behind"], rules["used"]["behind_se"], 1)],
        ["Lead over the five with the best record so far"]
        + [pm(rules["record"]["behind"], rules["record"]["behind_se"], 1)],
    ]
    seasons = (
        f"Test seasons are {span(e['test_seasons'])}, the two comparisons at the end use "
        f"{rules['model']['choices']} choices since {season(2018)}. ± is one standard error."
    )
    return "\n\n".join([table(["Forecasts from earlier games only", ""], rows), seasons])


def filled(readme: str, e: dict) -> str:
    """The README with a fresh table between its marks."""
    before, rest = readme.split(MARKS[0])
    after = rest.split(MARKS[1])[1]
    return f"{before}{MARKS[0]}\n{summary(e)}\n{MARKS[1]}{after}"


def write(e: dict) -> None:
    TARGET.parent.mkdir(exist_ok=True)
    TARGET.write_text(text(e), encoding="utf-8")
    README.write_text(filled(README.read_text(encoding="utf-8"), e), encoding="utf-8")
    print(f"  {TARGET.relative_to(ROOT)} and the table in {README.name}")
