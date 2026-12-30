"""Check what an import works out from a match file alone. Run: uv run python scripts/check_import.py

First every VALORANT file the organizers gave us: teams, scores, maps, patch, dates, event and stage must be what their own sheets say.
Then three whole matches go in the way a coach's file would, into a throwaway copy of a league without them, and must give the same rows as a build.
"""

import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from c9hack.config import DERIVED, data_dir
from c9hack.pipeline import imports, store
from c9hack.pipeline.leagues import DEFAULT, with_mine
from c9hack.pipeline.sheets import read_sheet

WHOLE = ("2972936", "2934525", "2972883")  # one of them with a round played again


def read(path: Path) -> tuple[dict, list[dict]] | str:
    try:
        return imports.facts(path)
    except imports.Refused as refused:
        return str(refused)


def sheets(data: Path, series: list[dict]) -> list[str]:
    games = defaultdict(list)
    for g in read_sheet(data, "meta/games.csv"):
        games[g["series_id"]].append(g)
    wrong, maps = [], 0
    with ProcessPoolExecutor() as pool:
        for s, found in zip(series, pool.map(read, [data / s["file"] for s in series], chunksize=8), strict=True):
            sid = s["series_id"]
            if isinstance(found, str):
                if games[sid]:
                    wrong.append(f"{sid}: refused: {found}")
                continue
            (own, mine), theirs = found, games[sid]  # match titles are left out: the organizers' list spells a few team names another way
            wrong += [f"{sid} {k}: file {own[k]!r}, sheet {s[k]!r}" for k in ("event", "stage", "file") if own[k] != s[k]]
            a, b = ({(g["game_id"], g["session"]): g for g in some} for some in (mine, theirs))
            maps += len(b)
            if a.keys() != b.keys():
                wrong.append(f"{sid}: maps in the file {sorted(a)}, in the sheet {sorted(b)}")
            wrong += [f"{sid} {key[0]} {k}: file {v!r}, sheet {b[key].get(k)!r}" for key in a.keys() & b.keys() for k, v in a[key].items() if v != b[key].get(k)]
    print(f"{'ok  ' if not wrong else 'WRONG'} {maps} maps in {len(series)} matches: a file alone says what the organizers' sheets say")
    return wrong


def whole(data: Path, series: list[dict]) -> list[str]:
    wrong, chosen = [], [s for s in series if s["series_id"] in WHOLE]
    with tempfile.TemporaryDirectory() as folder:
        derived = Path(folder)
        base = derived / "matches.duckdb"
        base.write_bytes((DERIVED / "matches.duckdb").read_bytes())
        with store.open_store(base, read_only=False) as db:
            for table in store.TABLES:
                db.execute(f"DELETE FROM {table} WHERE series_id IN {WHOLE}")
        for s in chosen:
            imports.add(derived, DEFAULT, data / s["file"])
        with store.open_store(with_mine(DEFAULT).folder(derived) / "matches.duckdb") as copy, store.open_store(DERIVED / "matches.duckdb") as built:
            for table in store.TABLES:
                # Positions of casts come from the organizers' extra file, which a coach's match does not have. All else must be equal.
                what = {"casts": "* EXCLUDE (x, y, position_from)", "matches": "series_id, event, stage, title, used"}.get(table, "*")
                ask = f"SELECT {what} FROM {table} {'WHERE what = $$map$$' if table == 'skipped' else ''} ORDER BY ALL"
                a, b = copy.execute(ask).fetchall(), built.execute(ask).fetchall()
                if a != b:
                    wrong.append(f"{table}: {len(a)} rows after the import, {len(b)} after a build")
            near, casts = copy.execute(f"SELECT count(*) FILTER (x IS NOT NULL), count(*) FROM casts WHERE series_id IN {WHOLE}").fetchone()
    print(f"{'ok  ' if not wrong else 'WRONG'} {len(chosen)} matches imported from their files give the same rows as a build. {near}/{casts} casts have a position")
    return wrong


def main() -> None:
    data = data_dir()
    series = read_sheet(data, "val/series.csv")
    wrong = sheets(data, series) + whole(data, series)
    for line in wrong[:20]:
        print("    ", line[:400])
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
