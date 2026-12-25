"""Where the match data lives, and what to say when it is not there."""

import os
from pathlib import Path

APP_NAME = "SCOUT ENGINE"
OUR_TEAMS = {"79", "3429"}  # Cloud9 and Cloud9 GC, by GRID team id
REPO_ROOT = Path(__file__).resolve().parents[2]
DERIVED = REPO_ROOT / "derived"
DEFAULT_DATA_DIR = REPO_ROOT.parent / "stl-hackathon-2026-grid-starter"


class DataMissing(Exception):
    """The match data folder, or a file in it, was not found."""


def data_dir() -> Path:
    folder = Path(os.environ.get("STL_DATA_DIR") or DEFAULT_DATA_DIR).expanduser()
    if not (folder / "val" / "series.csv").is_file():
        raise DataMissing(
            f"Match data not found at {folder}\n"
            "Fix it one of two ways:\n"
            "  1. Clone the data next to this folder:\n"
            "     git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git "
            f"{DEFAULT_DATA_DIR}\n"
            "  2. Or point to your copy: export STL_DATA_DIR=/path/to/stl-hackathon-2026-grid-starter"
        )
    if not (folder / "meta" / "games.csv").is_file():
        raise DataMissing(
            f"The data at {folder} has no meta/ folder, which holds the scores and rosters.\n"
            "If you cloned only part of it, run this inside that folder:\n"
            "  git sparse-checkout add meta"
        )
    return folder
