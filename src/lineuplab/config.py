"""Every choice the model makes, in one place.

A season is named by the year it ends in: 2027 is the 2026-27 season.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data"
WEB = ROOT / "web"
WEB_DATA = WEB / "data"
PARAMS = Path(__file__).with_name("params.json")

SEASON = 2027
FIRST_SEASON = 2016  # first season whose lineups come from the league's own rotation log

#: Game types that count. All-star and pre-season games are left out.
GAME_TYPES = ("regular-season", "playoffs", "play-in", "nba-cup")

#: The effect of the score grows with the lead up to this many points and stays the same beyond.
MAX_LEAD = 25


@dataclass(frozen=True)
class Settings:
    """Model settings. Others were tried on 2018-19 to 2022-23, see docs/SETTINGS.md."""

    half_life_days: float = 600.0  # a possession from 600 days ago counts half
    window_days: int = 1500  # older possessions are ignored
    ridge_offence: float = 20000.0  # pull of a player's offence towards the box-score expectation
    ridge_defence: float = 5000.0  # defence is less visible in the box score, so the pull is weaker
    ridge_weights: float = 1000.0  # mild shrinkage of the box-score weights themselves
    pad_possessions: float = 300.0  # league-average possessions mixed into every per-100 rate
    pad_threes: float = 200.0  # same idea for shooting percentages, in attempts
    pad_twos: float = 100.0
    pad_free_throws: float = 40.0
    new_player_possessions: float = 3000.0  # how fast the "new player" adjustment fades


SETTINGS = Settings()

#: Untouched while choosing the settings; all quoted test results come from these seasons.
TEST_SEASONS = (2024, 2025, 2026, 2027)
TUNING_SEASONS = (2019, 2020, 2021, 2022, 2023)
