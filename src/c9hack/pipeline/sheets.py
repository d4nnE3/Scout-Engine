"""Read the VALORANT rows of the data sheets. Nothing here opens a match feed."""

import csv
from collections import defaultdict
from pathlib import Path

Row = dict[str, str]
GameKey = tuple[str, str]  # (game_id, session): three files hold two feed sessions


def read_sheet(data: Path, name: str) -> list[Row]:
    with open(data / name, newline="", encoding="utf-8") as f:
        return [row for row in csv.DictReader(f) if row.get("title", "val") == "val"]


def game_key(row: Row) -> GameKey:
    return row["game_id"], row["session"]


def valid_games(games: list[Row]) -> list[Row]:
    """Drop maps GRID marked invalid."""
    return [g for g in games if g["session_valid"] == "True"]


def games_in_event(games: list[Row], series: list[Row], region: str, year: str) -> list[Row]:
    """Maps from events like "Game Changers NA - Split 1 2026"."""
    wanted = {
        s["series_id"]
        for s in series
        if s["event"].startswith(f"{region} - ") and s["event"].endswith(year)
    }
    return [g for g in games if g["series_id"] in wanted]


def lineups(rosters: list[Row]) -> dict[tuple[GameKey, str], list[Row]]:
    """(game, team) -> the players who played. Substitutes are listed as inactive: skip them."""
    out: dict[tuple[GameKey, str], list[Row]] = defaultdict(list)
    for row in rosters:
        if row["participation_status"] == "active":
            out[game_key(row), row["team_id"]].append(row)
    return dict(out)


def composition(lineup: list[Row]) -> frozenset[str]:
    return frozenset(row["character_id"] for row in lineup)
