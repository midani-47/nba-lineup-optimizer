import numpy as np
import pandas as pd
import pytest

from lineuplab.features import COUNTS, NAMES, Scout


@pytest.fixture
def table():
    rng = np.random.default_rng(3)
    games, players = 60, 12
    rows = pd.DataFrame({
        "game_id": np.repeat(np.arange(games), players), "person_id": np.tile(np.arange(players), games),
        "date": np.repeat(pd.date_range("2026-01-01", periods=games), players), "season": 2026,
        "off": 50.0, "def": 50.0, "mp": rng.uniform(5, 38, games * players), "start": 1.0, "pts": 10.0,
    })  # fmt: skip
    for name in COUNTS.values():
        rows[name] = rng.poisson(3, len(rows)).astype(float)
    rows["fga"], rows["fg3a"], rows["fg3m"], rows["fgm"] = rows.fga + 6, 3.0, 1.0, 3.0
    bios = pd.DataFrame(
        {"born": pd.Timestamp("2000-01-01"), "inches": 79.0, "pick": 10.0}, index=np.arange(players)
    )
    return rows, bios


def test_nothing_from_later_games_is_known(table):
    rows, bios = table
    cut = pd.Timestamp("2026-02-01")
    changed = rows.copy()
    later = changed.date >= cut
    changed.loc[later, ["mp", "pts", *COUNTS.values()]] *= 17
    a, b = (Scout(t, bios, bios.index.to_numpy()).on(cut) for t in (rows, changed))
    np.testing.assert_array_equal(a.inputs, b.inputs)
    np.testing.assert_array_equal(a.usage, b.usage)


def test_inputs_have_one_column_per_name_and_average_usage_is_twenty(table):
    rows, bios = table
    known = Scout(rows, bios, bios.index.to_numpy()).on(pd.Timestamp("2026-04-01"))
    assert known.inputs.shape == (12, len(NAMES))
    assert np.average(known.usage, weights=known.weight) == pytest.approx(20)


def test_a_player_without_games_gets_average_rates(table):
    rows, bios = table
    bios.loc[99] = [pd.Timestamp("2006-01-01"), 79.0, 1.0]
    known = Scout(rows, bios, bios.index.to_numpy()).on(pd.Timestamp("2026-04-01"))
    assert np.allclose(
        known.inputs[-1, :13], 0, atol=0.01
    )  # made shots are rate times accuracy, so not exactly 0
    assert known.inputs[-1, NAMES.index("new")] == pytest.approx(1)
