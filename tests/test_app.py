"""The exported data, the engine in the browser, the single file and the page itself."""

import base64
import json
import re
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pandas as pd
import pytest
from scipy.stats import norm

from lineuplab import bundle, minutes, shots
from lineuplab.cli import Server
from lineuplab.config import WEB
from lineuplab.export import plan_minutes
from lineuplab.model import Returns
from lineuplab.optimize import Shape, all_fives, best_of_league, net_rating

HERE = Path(__file__).parent
PARTS = re.findall(r"^parts\.(\w+) =", (HERE / "browser_check.mjs").read_text(), re.M)
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is not installed")


def has_chrome() -> bool:
    return NODE is not None and subprocess.run([NODE, HERE / "browser_check.mjs", "--find"]).returncode == 0


@pytest.fixture(scope="module")
def data() -> dict:
    return json.loads((WEB / "data" / "league.json").read_text())


@pytest.fixture(scope="module")
def python(data) -> dict:
    """The exported numbers as arrays, the way the browser sees them."""
    p, model = data["players"], data["model"]
    shape = {k: v for k, v in model["shape"].items() if k != "share"}
    body = pd.DataFrame({k: p[k] for k in ("guard", "big", "centre", "inches")})
    return {
        "o": np.array(p["o"]), "d": np.array(p["d"]), "usage": np.array(p["usage"]),
        "returns": Returns(**model["returns"]),
        "allowed": lambda fives: Shape(**shape).allows(body, fives),
        "out": np.array(p["status"]) == "out", "team": np.array(p["team"]),
    }  # fmt: skip


# ------------------------------------------------------------------------------ exported data


def test_every_team_and_player_is_complete(data):
    players, teams = data["players"], data["teams"]
    size = len(players["id"])
    assert len(teams) == 30 and sorted(t["conference"] for t in teams) == ["East"] * 15 + ["West"] * 15
    assert all(len(column) == size for column in players.values())
    assert len(set(players["id"])) == size
    assert sum(t["won"] for t in teams) == sum(t["lost"] for t in teams)
    for index, team in enumerate(teams):
        assert players["team"].count(index) >= 12
        for five in (team["recent"]["most_used"], team["best"]["five"]):
            assert len(set(five)) == 5 and all(players["team"][i] == index for i in five)


def test_an_average_team_is_average(data):
    assert abs(np.mean([t["net"] for t in data["teams"]])) < 0.5
    assert abs(np.mean([t["recent"]["net"] for t in data["teams"]])) < 2


def test_records_of_fives_are_possible(data):
    size = len(data["players"]["id"])
    for five, rest in ((row[:5], row[5:]) for row in data["fives"]):
        assert five == sorted(set(five)) and 0 <= five[0] and five[-1] < size
        assert min(rest[:4]) >= 0


def test_history_points_at_real_days(data):
    past = json.loads((WEB / "data" / "history.json").read_text())
    assert past["dates"] == sorted(past["dates"])
    ids = {str(i) for i in data["players"]["id"]}
    for player, track in past["players"].items():
        assert player in ids
        assert [t[0] for t in track] == sorted({t[0] for t in track}) and track[-1][0] < len(past["dates"])


# ------------------------------------------------------------------- the engine in the browser


@pytest.fixture(scope="module")
def browser() -> dict:
    run = subprocess.run([NODE, HERE / "engine_check.mjs"], capture_output=True, text=True, check=True)
    return json.loads(run.stdout)


@needs_node
def test_both_engines_agree_on_every_team(data, python, browser):
    p = python
    for index, (team, js) in enumerate(zip(data["teams"], browser["teams"], strict=True)):
        free = np.where((p["team"] == index) & ~p["out"])[0]
        fives = all_fives(free)
        fives = fives[p["allowed"](fives)]
        net = net_rating(p["o"], p["d"], p["usage"], p["returns"], fives)
        assert js["count"] == len(fives)
        assert js["net"] == pytest.approx(net.max(), abs=1e-9)
        assert js["best"] == sorted(fives[net.argmax()].tolist())

        low, high = minutes.limits(data["model"]["habits"], np.array(data["players"]["usual"])[free])
        points = data["model"]["pace"] / 100 * data["model"]["kept"]
        plan, extra = plan_minutes(net, np.searchsorted(free, fives), low, high, points)
        assert js["extra"] == extra == team["best"]["extra"]
        assert js["rotation"] == pytest.approx(plan.net, abs=1e-3)
        assert js["rotation"] == pytest.approx(team["best"]["rotation"], abs=0.02)
        assert js["total"] == pytest.approx(48, abs=1e-3) and js["over"] < 1e-3
        assert js["gain"]["sd"] == pytest.approx(team["best"]["gain_sd"], abs=0.03)


@needs_node
def test_tidy_rotations_stay_close_to_the_optimum(browser):
    for js in browser["teams"]:
        tidy = js["tidy"]
        assert tidy["exact"] == pytest.approx(js["rotation"], abs=1e-9)
        assert tidy["total"] == pytest.approx(48, abs=1e-3)
        assert 0 <= tidy["stretch"] <= 0.5 and tidy["over"] < tidy["stretch"] + 1e-3
        assert abs(tidy["net"] - tidy["exact"]) < 0.5
        if tidy["stretch"] == 0:
            assert tidy["net"] < tidy["exact"] + 1e-4
        if tidy["fives"][0] == tidy["fives"][1]:
            assert tidy["net"] == tidy["exact"]


@needs_node
def test_the_order_of_play_gives_breaks_like_real_coaches(data, browser):
    orders = [js["order"] for js in browser["teams"]]
    for o in orders:
        assert o["starts"] and o["ends"] and o["wrong"] < 1e-6
        assert o["longest"] <= 24  # half-time is a break
    longest, unordered = (np.array([o[k] for o in orders]) for k in ("longest", "unordered"))
    assert np.median(longest) < data["model"]["habits"]["spell_high"] + 3
    assert np.median(longest) < np.median(unordered) - 3


@needs_node
def test_both_engines_agree_on_the_whole_league(python, browser):
    p = python
    for key, allowed in (("dream", p["allowed"]), ("free", None)):
        found, _ = best_of_league(p["o"], p["d"], p["usage"], p["returns"], top=10, allowed=allowed)
        assert [f["net"] for f in browser[key]["found"]] == pytest.approx([v for v, _ in found], abs=1e-9)


@needs_node
def test_both_engines_agree_on_the_uncertainty(data, python, browser):
    players, size = data["players"], len(data["players"]["id"])
    sd = np.array(players["sdo"] + players["sdd"])
    corr = np.eye(2 * size)
    packed = np.frombuffer(base64.b64decode(data["correlation"]), np.int8) / 127
    corr[np.triu_indices(2 * size, 1)] = packed
    corr = np.maximum(corr, corr.T) + np.minimum(corr, corr.T) * (1 - np.eye(2 * size))
    r = python["returns"]
    for js in browser["rate"]:
        five = np.array(js["five"])
        offence = python["o"][five].sum()
        lean = np.zeros(2 * size)
        lean[five], lean[five + size] = 1 - r.surplus * (offence > r.knee), 1
        usage = python["usage"][five]
        extra = (r.usage_se * (r.square(usage.sum()) - r.mean_square)) ** 2
        extra += (r.first_se * (r.option(usage.max()) - r.mean_first)) ** 2
        extra += (r.surplus_se * (r.excess(offence) - r.mean_excess)) ** 2
        assert js["sd"] == pytest.approx(np.sqrt((lean * sd) @ corr @ (lean * sd) + extra), rel=1e-9)
    assert browser["phi"] == pytest.approx(norm.cdf([-3, -1, 0, 0.5, 2]), abs=1e-6)


@needs_node
def test_the_browser_puts_every_shot_in_its_place(browser):
    file = json.loads((WEB / "data" / "shots.json").read_text())
    counts = np.array(file["counts"]).reshape(-1, 4)
    first = np.append(0, counts.sum(axis=1).cumsum())
    x, y = shots.unpack(file)
    assert [js["i"] for js in browser["shots"]] == list(range(len(counts)))
    for js, kinds, start, end in zip(browser["shots"], counts, first[:-1], first[1:], strict=True):
        own_x, own_y = x[start:end], y[start:end]
        assert (js["n"], js["made"]) == (end - start, kinds[:2].sum())
        assert js["x"] == pytest.approx(own_x.sum() / 10, abs=1e-3)
        assert js["y"] == pytest.approx(own_y.sum() / 10, abs=1e-3)
        if js["n"]:
            assert js["three"] == pytest.approx(kinds[[1, 3]].sum() / js["n"])
            assert js["rim"] == pytest.approx((np.hypot(own_x, own_y) <= shots.RIM).mean(), abs=1e-9)


# --------------------------------------------------------------------------- single file, page


def test_the_single_file_needs_nothing_but_portraits(data):
    page = bundle.page()
    addresses = set(re.findall(r"https?://[\w./-]+", page))
    name = "http://www.w3.org/2000/svg"  # nobody opens this one
    credit = "https://github.com/sportsdataverse/sportsdataverse-data/releases"
    portraits = "https://cdn.nba.com/headshots/nba/latest"
    assert addresses == {name, credit, portraits}
    assert not re.search(r'(?:src|href)="(?!#|data:)', page)
    assert "url('../" not in page and page.count("data:font/woff2") == len(bundle.FONTS)
    for name in (f.stem for f in (WEB / "data").glob("*.json")):
        inside = re.search(rf'id="data-{name}">(.*?)</script>', page, re.S).group(1)
        assert json.loads(inside) == json.loads((WEB / "data" / f"{name}.json").read_text())


def test_the_app_starts_without_loading_pandas():
    code = "import sys, lineuplab.cli, lineuplab.bundle; print({'pandas', 'scipy'} & set(sys.modules))"
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert run.stdout.strip() == "set()"


def test_the_server_answers_a_browser_that_asks_for_everything_at_once():
    server = Server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    files = [
        f.relative_to(WEB).as_posix()
        for f in WEB.rglob("*")
        if f.suffix in {".html", ".js", ".css", ".woff2"}
    ]

    def size(name: str) -> int:
        with urlopen(f"http://127.0.0.1:{server.server_port}/{name}", timeout=20) as answer:
            return len(answer.read())

    try:
        with ThreadPoolExecutor(24) as pool:
            for _ in range(40):
                assert list(pool.map(size, files)) == [(WEB / f).stat().st_size for f in files]
    finally:
        server.shutdown()
        server.server_close()


def test_the_bundler_refuses_what_it_does_not_know(tmp_path):
    (tmp_path / "a.js").write_text("export default 1;\n")
    with pytest.raises(ValueError, match="form"):
        bundle.javascript("a", tmp_path)
    (tmp_path / "b.js").write_text("import { c } from './c.js';\nexport const b = 1;\n")
    (tmp_path / "c.js").write_text("import { b } from './b.js';\nexport const c = 1;\n")
    with pytest.raises(ValueError, match="circular"):
        bundle.javascript("b", tmp_path)


@pytest.fixture(scope="module")
def single_file(tmp_path_factory) -> str:
    return bundle.build(tmp_path_factory.mktemp("dist") / "app.html").as_uri()


@pytest.mark.skipif(not has_chrome(), reason="Node or Chrome is not installed")
@pytest.mark.parametrize("part", PARTS)
def test_the_app_works_in_a_browser(single_file, part):
    command = [NODE, HERE / "browser_check.mjs", single_file, part]
    run = subprocess.run(command, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stdout + run.stderr
