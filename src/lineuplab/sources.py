"""Download the public source tables and remember exactly what was used.

The tables are the open `sportsdataverse-data` releases on GitHub: NBA play-by-play, the
ten players on court at every event, box scores, rosters, schedules and injury reports.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from .config import CACHE, FIRST_SEASON, SEASON

BASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"

#: name -> (release, file name)
TABLES = {
    "events": ("nba_stats_pbp", "nba_play_by_play_{y}.parquet"),
    "on_court": ("nba_stats_game_lineups", "nba_lineups_{y}.parquet"),
    "possessions": ("nba_stats_possessions", "nba_possessions_{y}.parquet"),
    "box": ("nba_stats_player_boxscores", "player_boxscores_{y}.parquet"),
    "schedule": ("nba_stats_schedules", "nba_schedule_{y}.parquet"),
    "roster": ("nba_stats_rosters", "rosters_{y}.parquet"),
    "draft": ("nba_stats_draft", "draft_{y}.parquet"),
    "injuries": ("espn_nba_injuries", "injuries_{y}.parquet"),
}
SEASON_TABLES = ("events", "on_court", "possessions", "box", "schedule")

RAW = CACHE / "raw"
LEDGER = CACHE / "sources.json"


def path(table: str, season: int) -> Path:
    return RAW / TABLES[table][1].format(y=season)


def read(table: str, season: int, columns: list[str] | None = None) -> pd.DataFrame:
    return pd.read_parquet(path(table, season), columns=columns)


def _download(url: str, target: Path, tries: int = 4) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    request = urllib.request.Request(url, headers={"User-Agent": "lineuplab"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(request, timeout=120) as response, open(part, "wb") as out:
                while chunk := response.read(1 << 20):
                    out.write(chunk)
            if part.read_bytes()[:4] != b"PAR1":
                raise OSError(f"{url} did not return a parquet file")
            part.replace(target)
            return
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise FileNotFoundError(f"{url} does not exist") from error
            if attempt == tries - 1:
                raise
        except OSError:
            if attempt == tries - 1:
                raise
        time.sleep(2**attempt)


def address(table: str, season: int) -> str:
    release, name = TABLES[table]
    return f"{BASE}/{release}/{name.format(y=season)}"


def _entry(table: str, season: int) -> dict:
    """What the ledger keeps about one file: where it came from, when, and its checksum."""
    file = path(table, season)
    return {
        "url": address(table, season),
        "bytes": file.stat().st_size,
        "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
        "fetched": datetime.fromtimestamp(file.stat().st_mtime, UTC).isoformat(timespec="seconds"),
    }


def fetch(seasons: list[int], refresh_current: bool = True, log=print) -> None:
    """Make sure every table of `seasons` is on disk; the running season is always renewed.

    Rosters and drafts are small and hold facts about people, so all of them are fetched.
    """
    wanted = [(t, y) for y in seasons for t in SEASON_TABLES]
    wanted += [("roster", y) for y in range(FIRST_SEASON, SEASON + 1)]
    wanted += [("draft", y) for y in range(1997, SEASON + 1)] + [("injuries", SEASON)]
    jobs = [j for j in wanted if (refresh_current and j[1] == SEASON) or not path(*j).exists()]
    if jobs:
        log(f"Downloading {len(jobs)} source files ...")
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda job: _download(address(*job), path(*job)), jobs))
        log(f"  {sum(path(*j).stat().st_size for j in jobs) / 1e6:.0f} MB")
    ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else {}
    unknown = [j for j in wanted if j in jobs or path(*j).name not in ledger]
    if unknown:
        ledger.update({path(*j).name: _entry(*j) for j in unknown})
        LEDGER.write_text(json.dumps(ledger, indent=1, sort_keys=True))
