"""The dots in the app: the last shots of every player, each where it was taken."""

import json

import numpy as np
import pandas as pd
import pytest

from lineuplab import shots
from lineuplab.config import SEASON, WEB

LINE, CORNER = 237.5, 220  # three-point line in tenths of a foot, around the top and in the corners


def table(**columns) -> pd.DataFrame:
    """Shots in the form that `collect` returns, oldest first."""
    size = max(np.size(v) for v in columns.values())
    base = {"game_id": 1, "person_id": 7, "season": SEASON, "x": 0, "y": 0, "three": False, "made": True}
    return pd.DataFrame({k: np.broadcast_to(v, size) for k, v in (base | columns).items()})


def of(file: dict, player: int) -> tuple[np.ndarray, np.ndarray]:
    counts = np.array(file["counts"]).reshape(-1, 4).sum(axis=1)
    start = counts[:player].sum()
    return tuple(v[start : start + counts[player]] for v in shots.unpack(file))


def test_only_the_last_shots_are_shown():
    n = shots.LAST + 60
    file = shots.pack(table(x=np.r_[np.full(60, -200), np.full(n - 60, 100)]), [7])
    x, _ = of(file, 0)
    assert file["last"] == len(x) == shots.LAST and set(x) == {100}


def test_every_shot_goes_to_its_player():
    file = shots.pack(table(person_id=[9, 7, 9, 5, 8], x=[10, 20, 30, 40, 50]), [7, 8, 9, 6])
    assert [sorted(of(file, k)[0]) for k in range(4)] == [[20], [50], [10, 30], []]  # 5 is not in the league


def test_heaves_take_no_place():
    far = np.r_[np.full(30, 500), np.full(shots.LAST, 100)]
    file = shots.pack(pd.concat([table(y=far), table(y=np.full(5, 500))], ignore_index=True), [7])
    _, y = of(file, 0)
    assert len(y) == shots.LAST and set(y) == {100}


def test_shots_are_sorted_by_kind():
    made, three = np.array([0, 1, 1, 0, 1, 0], bool), np.array([1, 0, 1, 0, 0, 1], bool)
    file = shots.pack(table(made=made, three=three, x=[10, 20, 30, 40, 50, 60]), [7])
    assert file["counts"] == [2, 1, 1, 2] and len(shots.KINDS) == 4
    assert of(file, 0)[0].tolist() == [20, 50, 30, 40, 10, 60]


def test_places_survive_the_packing():
    rng = np.random.default_rng(5)
    x = rng.integers(-shots.WIDTH, shots.WIDTH + 1, 300)
    y = rng.integers(-shots.BEHIND, shots.HALF_COURT + 1, 300)
    got_x, got_y = of(shots.pack(table(x=x, y=y), [7]), 0)
    assert abs(got_x - x).max() <= shots.STEP / 2 and abs(got_y - y).max() <= shots.STEP / 2


def test_the_box_score_is_the_judge():
    played = table(three=[True, False, False], made=[True, False, True])
    box = pd.DataFrame({"game_id": [1], "person_id": [7], "fga": [3], "fgm": [2], "fg3a": [1]})
    assert shots.agreement(played, box) == 1
    assert shots.agreement(played[1:], box) == 0


@pytest.fixture(scope="module")
def file() -> dict:
    return json.loads((WEB / "data" / "shots.json").read_text())


def test_the_file_fits_the_league(file):
    players = json.loads((WEB / "data" / "league.json").read_text())["players"]
    counts = np.array(file["counts"]).reshape(-1, 4)
    assert len(counts) == len(players["id"])
    assert counts.sum() == len(shots.unpack(file)[0])
    assert counts.sum(axis=1).max() == file["last"] == shots.LAST


def test_threes_lie_outside_the_line_and_twos_inside(file):
    """The source gives place and value separately, so this checks scale, direction and order at once."""
    x, y = shots.unpack(file)
    counts = np.array(file["counts"])
    three = np.repeat(np.tile([False, True, False, True], len(counts) // 4), counts)
    outside = np.where(y < np.sqrt(LINE**2 - CORNER**2), abs(x) - CORNER, np.hypot(x, y) - LINE)
    assert (outside[three] > -5).mean() > 0.99 and (outside[~three] < 5).mean() > 0.99


def test_the_habits_are_those_of_the_league(file):
    x, y = shots.unpack(file)
    counts = np.array(file["counts"]).reshape(-1, 4)
    league = file["league"]
    assert counts[:, [1, 3]].sum() / counts.sum() == pytest.approx(league["three"], abs=0.05)
    assert (np.hypot(x, y) <= shots.RIM).mean() == pytest.approx(league["rim"], abs=0.05)
