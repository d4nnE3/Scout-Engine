"""A coach's own match files, added to a copy of one league.

The league's own database is never touched: the copy holds its matches and the imported ones, and is listed as "… + yours".
So the organizers' numbers stay as they are, and removing an import takes back everything it did. Files stay in `derived/imports/`, which git ignores.
The organizers' matches come with sheets of teams, scores and maps. A coach's file does not, so `facts` reads the same details from the feed itself.
"""

import gzip
import json
import re
import shutil
import zipfile
from collections.abc import Iterator
from compression import zstd
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from c9hack.pipeline.leagues import LEAGUES, League, with_mine
from c9hack.pipeline.match import DamagedFile, stream
from c9hack.pipeline.sheets import Row
from c9hack.pipeline.store import TABLES, Rows, _insert, open_store, read_one

BIGGEST_FILE = 2 << 30  # bytes, as it is sent. GRID's own files are up to 3 MB packed, and about 250 MB unpacked
BIGGEST_FEED = 4 << 30  # bytes, unpacked
# Nearly every large event repeats "valid": true, so only the ends and the events that say false are read for it.
WORDS = ('"grid-started-feed"', '"tournament-started-series"', '"series-ended-game"', '"tournament-ended-series"', '"valid":false', '"valid": false')
NOT_A_FEED = "This is not a GRID match file. Choose a file named like events_1234567_grid.jsonl.zst."


class Refused(Exception):
    """Why a file cannot be added, in words for the coach."""


def folder_of(derived: Path, league: League) -> Path:
    return with_mine(league).folder(derived)


def kept(folder: Path) -> list[dict]:
    """The imported matches: each has the rows the organizers' sheets would hold for it."""
    file = folder / "matches.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else []


def _keep(folder: Path, matches: list[dict]) -> None:
    (folder / "matches.json").write_text(json.dumps(matches, indent=1), encoding="utf-8")


@contextmanager
def _unpacked(path: Path) -> Iterator[BinaryIO]:
    """The feed inside a .zst, .gz or .zip file, or the file itself. Told apart by how it begins, not by its name."""
    with open(path, "rb") as f:
        start = f.read(4)
    if start == b"\x28\xb5\x2f\xfd":
        with zstd.open(path, "rb") as f:
            yield f
    elif start[:2] == b"\x1f\x8b":
        with gzip.open(path, "rb") as f:
            yield f
    elif start == b"PK\x03\x04":
        with zipfile.ZipFile(path) as z:
            inside = [i for i in z.infolist() if i.filename.endswith(".jsonl") and "__MACOSX" not in i.filename]
            if len(inside) != 1:
                raise Refused(f"This .zip holds {len(inside)} .jsonl files. Unzip it and choose the match files themselves.")
            with z.open(inside[0]) as f:
                yield f
    else:
        with open(path, "rb") as f:
            yield f


def pack(source: Path, target: Path) -> None:
    """Save the feed the way our reader wants it, whatever it came in."""
    size = 0
    try:
        with _unpacked(source) as feed, zstd.open(target, "wb") as out:
            while part := feed.read(1 << 20):
                if not size and not part.lstrip().startswith(b"{"):
                    raise Refused(NOT_A_FEED)
                size += len(part)
                if size > BIGGEST_FEED:
                    raise Refused("This file is too large to be one match.")
                out.write(part)
    except (zstd.ZstdError, zipfile.BadZipFile, EOFError, OSError, RuntimeError, NotImplementedError) as problem:
        raise Refused("This file is damaged or did not finish downloading. Download it again.") from problem
    if not size:
        raise Refused("This file is empty.")


def facts(path: Path) -> tuple[Row, list[Row]]:
    """What the organizers' `series.csv` and `games.csv` would say about this match, from its own feed.

    scripts/check_import.py compares the two for every VALORANT match they gave us.
    """
    sid, name, started, title, session = "", "", "", "", 0
    teams: list[str] = []
    valid: dict[int, bool] = {}
    ended: dict[tuple[str, int], dict] = {}
    try:
        for envelope in stream(path, WORDS):
            sid = str(envelope["seriesId"])
            for event in envelope["events"]:
                state = event.get("seriesState") or {}
                session += event["type"] == "grid-started-feed"
                if "valid" in state:
                    valid[session] = state["valid"]  # GRID can take a match back later on, so the last word counts
                if event["type"] == "tournament-started-series":
                    name, started = event["actor"]["state"].get("name") or name, started or state["startedAt"]
                    title, teams = state["title"]["nameShortened"], [t["name"] for t in state["teams"]]
                if event["type"] == "series-ended-game":
                    ended[event["target"]["id"], session] = next(g for g in state["games"] if g["id"] == event["target"]["id"])
        if title and title != "val":
            raise Refused("This is not a VALORANT match. The app reads VALORANT only.")
        if not re.fullmatch(r"\d{1,12}", sid) or not title:
            raise Refused(NOT_A_FEED)
        event, _, stage = name.partition(" (")
        series = {"series_id": sid, "event": event or "Your match", "stage": stage.removesuffix(")").partition(":")[0], "scheduled_start": started,
                  "teams": " vs ".join(teams), "file": f"val/events_{sid}_grid.jsonl.zst", "ability_supplement": ""}
        return series, [_game(sid, at, game, valid.get(at, True)) for (_, at), game in ended.items()]
    except DamagedFile as problem:
        raise Refused("This file is damaged or did not finish downloading. Download it again.") from problem
    except (KeyError, TypeError, AttributeError, StopIteration, ValueError) as problem:
        raise Refused(NOT_A_FEED) from problem


def _game(sid: str, session: int, game: dict, valid: bool) -> Row:
    row = {"title": "val", "series_id": sid, "game_id": game["id"], "game_number": str(game["sequenceNumber"]), "map": game["map"]["name"],
           "patch": (game.get("titleVersion") or {}).get("name", ""), "started_at": game["startedAt"], "session": str(session), "session_valid": str(valid),
           "winner_team_id": next((t["id"] for t in game["teams"] if t["won"]), "")}
    one, two = game["teams"]
    return row | {f"team{i}_{key}": str(team[key]) for i, team in enumerate((one, two), 1) for key in ("id", "name", "score")}


def _check(base: Path, league: League, series: Row, games: list[Row], already: list[dict]) -> None:
    """Refuse a match that would be counted twice, or that does not belong with this league."""
    sid, named = series["series_id"], f"{series['teams']}, {series['scheduled_start'][:10]}"
    if any(m["series"]["series_id"] == sid for m in already):
        raise Refused(f"{named}: you have already added this match.")
    if not games:
        raise Refused(f"{named}: no map in this file was finished.")
    if theirs := next((x for x in LEAGUES if x.has(series["event"]) and x.id != league.id), None):
        raise Refused(f"{named}: this match is from {theirs.name}. Choose that league first, so two leagues are never mixed.")
    with open_store(base) as db:
        if db.execute("SELECT 1 FROM matches WHERE series_id = ? AND used", [sid]).fetchone():
            raise Refused(f"{named}: this match is already in {league.name}.")
        ids = {g[f"team{i}_id"] for g in games for i in (1, 2)}
        if not db.execute("SELECT 1 FROM teams WHERE list_contains(?, team_id) LIMIT 1", [sorted(ids)]).fetchone():
            raise Refused(f"{named}: neither team played in {league.name}, so there is nothing to compare it with.")


def _write(path: Path, sid: str, series: Row | None, rows: Rows) -> None:
    """Put one match in, or take it out when `series` is None. All of it or nothing."""
    with open_store(path, read_only=False) as db:
        db.execute("BEGIN")
        for table in TABLES:
            db.execute(f"DELETE FROM {table} WHERE series_id = ?", [sid])
        if series:
            _insert(db, rows | {"matches": [(sid, series["event"], series["stage"], series["scheduled_start"], series["teams"], True, None)]})
        db.execute("COMMIT")


def _read(folder: Path, series: Row, games: list[Row]) -> Rows:
    rows = read_one(folder, series, games)
    if not rows.get("games"):
        raise Refused(f"{series['teams']}: nothing in this match could be used. {rows['skipped'][-1][-1]}.")
    return rows


def _copy(base: Path, path: Path) -> None:
    """A fresh copy of the league, with its board test: that test was made on the organizers' matches and says so for both."""
    new = path.with_suffix(".new")
    shutil.copyfile(base, new)
    new.replace(path)
    if (test := base.with_name("board-test.json")).is_file():
        shutil.copyfile(test, path.with_name(test.name))


def add(derived: Path, league: League, upload: Path) -> dict:
    """Read one match file into the league's copy. Nothing changes when it is refused. No other connection to the copy may be open."""
    base, folder = league.folder(derived) / "matches.duckdb", folder_of(derived, league)
    if not base.is_file():
        raise Refused(f"{league.name} has not been read yet, so there is nothing to add to.")
    (folder / "val").mkdir(parents=True, exist_ok=True)
    waiting = folder / "val" / "incoming.zst"
    try:
        pack(upload, waiting)
        (series, games), already = facts(waiting), kept(folder)
        _check(base, league, series, games, already)
        feed = folder / series["file"]
        waiting.replace(feed)
        try:
            rows = _read(folder, series, games)
        except Refused:
            feed.unlink()
            raise
    finally:
        waiting.unlink(missing_ok=True)
    path = folder / "matches.duckdb"
    if not already:
        _copy(base, path)
    elif not path.is_file():
        refresh(derived, league)
    _write(path, series["series_id"], series, rows)
    match = {"series": series, "games": games, "used": [g[1] for g in rows["games"]], "rounds": len(rows["rounds"]), "notes": [why for *_, what, why in rows["skipped"] if what == "map"]}
    _keep(folder, [*already, match])
    return match


def remove(derived: Path, league: League, sid: str) -> None:
    """Take one imported match out again. Without any left, the copy goes too."""
    folder = folder_of(derived, league)
    matches = kept(folder)
    gone = [m for m in matches if m["series"]["series_id"] == sid]
    left = [m for m in matches if m not in gone]
    path = folder / "matches.duckdb"
    if left and path.is_file():
        _write(path, sid, None, {})
    _keep(folder, left)
    if not left:
        path.unlink(missing_ok=True)
    for match in gone:
        (folder / match["series"]["file"]).unlink(missing_ok=True)


def refresh(derived: Path, league: League) -> int:
    """Make the copy again after the league itself was read again. A match the organizers have since added is counted once: theirs."""
    base, folder = league.folder(derived) / "matches.duckdb", folder_of(derived, league)
    path, matches = folder / "matches.duckdb", kept(folder)
    if not matches or (path.is_file() and path.stat().st_mtime >= base.stat().st_mtime):
        return 0
    _copy(base, path)
    with open_store(base) as db:
        theirs = {sid for (sid,) in db.execute("SELECT series_id FROM matches WHERE used").fetchall()}
    left = [m for m in matches if m["series"]["series_id"] not in theirs]
    for m in left:
        _write(path, m["series"]["series_id"], m["series"], _read(folder, m["series"], m["games"]))
    _keep(folder, left)
    if not left:
        path.unlink(missing_ok=True)
    return len(left)
