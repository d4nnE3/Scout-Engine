"""Read every match of one league and season into one local DuckDB file, rereading only what changed.

Nothing is dropped silently: whatever is left out, taken back by the feed or less precise is explained in
`skipped`.
"""

import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

import duckdb

from c9hack.pipeline.leagues import DEFAULT, League
from c9hack.pipeline.match import CAST, GAME_START, ROUND_START, DamagedFile, Match, read_match
from c9hack.pipeline.sheets import Row, read_sheet, valid_games

UNREADABLE = "could not read"

TABLES = {
    "matches": "series_id TEXT, event TEXT, stage TEXT, scheduled_start TIMESTAMPTZ, title TEXT, "
    "used BOOLEAN, fingerprint TEXT",
    "skipped": "series_id TEXT, game_id TEXT, what TEXT, why TEXT",
    "teams": "series_id TEXT, game_id TEXT, team_id TEXT, name TEXT, score INTEGER, won BOOLEAN",
    "games": "series_id TEXT, game_id TEXT, number INTEGER, map TEXT, patch TEXT, started_at TIMESTAMPTZ, "
    "min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE",
    "rounds": "series_id TEXT, game_id TEXT, round INTEGER, winner TEXT, win_type TEXT, "
    "planted BOOLEAN, plant_x DOUBLE, plant_y DOUBLE, ended DOUBLE",
    "round_teams": "series_id TEXT, game_id TEXT, round INTEGER, team_id TEXT, side TEXT, loadout INTEGER, "
    "start_x DOUBLE, start_y DOUBLE",
    "round_players": "series_id TEXT, game_id TEXT, round INTEGER, team_id TEXT, player_id TEXT, player TEXT, "
    "agent TEXT, items TEXT[]",
    "casts": "series_id TEXT, game_id TEXT, round INTEGER, event_id TEXT, team_id TEXT, side TEXT, "
    "player_id TEXT, agent TEXT, ability TEXT, seconds DOUBLE, phase TEXT, x DOUBLE, y DOUBLE, "
    "position_from TEXT",
    "holds": "series_id TEXT, game_id TEXT, round INTEGER, team_id TEXT, player_id TEXT, weapon TEXT, "
    "until DOUBLE, ended TEXT",
    "hold_positions": "series_id TEXT, game_id TEXT, round INTEGER, player_id TEXT, weapon TEXT, "
    "seconds DOUBLE, x DOUBLE, y DOUBLE",
    # 1.5 m squares where a living player was seen at any event, by part of the round. "setup" is where they stood as it went live.
    "seen": "series_id TEXT, game_id TEXT, round INTEGER, player_id TEXT, win TEXT, cx SMALLINT, cy SMALLINT",
    # Kills of an opponent only. Team kills and self kills go in other_deaths, so they are counted but never mixed in.
    "kills": "series_id TEXT, game_id TEXT, round INTEGER, event_id TEXT, seconds DOUBLE, phase TEXT, killer_id TEXT, killer_team TEXT, "
    "victim_id TEXT, victim_team TEXT, weapon TEXT, first BOOLEAN, kx DOUBLE, ky DOUBLE, vx DOUBLE, vy DOUBLE",
    "other_deaths": "series_id TEXT, game_id TEXT, round INTEGER, player_id TEXT, team_id TEXT, kind TEXT",
    # 1.5 m squares where anyone was seen in any event. Only for drawing the map, never for counting.
    "ground": "series_id TEXT, game_id TEXT, cx INTEGER, cy INTEGER",
}
Rows = dict[str, list[tuple]]


def code_key() -> str:
    """Changes when the code that reads or stores matches does, so old results are never reused."""
    here = Path(__file__).parent
    return hashlib.sha256(b"".join((here / f).read_bytes() for f in ("match.py", "sheets.py", "store.py"))).hexdigest()


def fingerprint(data: Path, series: Row, games: list[Row]) -> str:
    """Changes when a match's files or its rows in the sheets do."""
    files = []
    for name in (series["file"], series["ability_supplement"]):
        path = data / name if name else None
        stat = path.stat() if path and path.is_file() else None
        files.append([name, stat and stat.st_size, stat and stat.st_mtime_ns])
    return hashlib.sha256(json.dumps([files, series, games]).encode()).hexdigest()


def match_rows(match: Match, games: list[Row]) -> Rows:
    """Turn one match into table rows. `games` is every sheet row for it.

    Left out: maps GRID marked invalid, maps whose score disagrees with the sheet, maps not in the sheet.
    """
    rows: Rows = {name: [] for name in TABLES}
    sid = match.series_id
    rows["skipped"] += [(sid, None, "detail", w) for w in match.warnings]
    if match.undone:
        rounds_back = f" ({', '.join(match.replayed)} had been won and was played again)" if match.replayed else ""
        why = (
            f"the feed took back {match.undone[ROUND_START]} round starts and {match.undone[CAST]} casts"
            f"{rounds_back}; only what stands is counted"
        )
        rows["skipped"].append((sid, None, "detail", why))
    if match.undone[GAME_START]:
        n = match.undone[GAME_START]
        why = f"GRID started {n} map{'s' if n > 1 else ''} and then abandoned {'them' if n > 1 else 'it'}, so nothing from {'them' if n > 1 else 'it'} is counted"
        rows["skipped"].append((sid, None, "detail", why))
    unplaced = [f"{r.map} {r.number}" for r in match.rounds if r.planted and not r.planted_at]
    if unplaced:
        why = f"{len(unplaced)} plants have no position, because GRID did not name the planter: {', '.join(unplaced)}"
        rows["skipped"].append((sid, None, "detail", why))
    listed = {g["game_id"] for g in games}
    rows["skipped"] += [
        (sid, gid, "map", f"{n} rounds in the feed, but games.csv does not list this map")
        for gid, n in Counter(r.game_id for r in match.rounds).items()
        if gid not in listed
    ]
    usable = valid_games(games)
    rows["skipped"] += [(sid, g["game_id"], "map", "GRID marked this map invalid") for g in games if g not in usable]
    for g in usable:
        gid = g["game_id"]
        rounds = [r for r in match.rounds if r.game_id == gid and str(r.session) == g["session"]]
        wins = Counter(r.winner for r in rounds)
        sheet = {g[f"team{i}_id"]: int(g[f"team{i}_score"]) for i in (1, 2)}
        if wins != +Counter(sheet) or len({r.number for r in rounds}) != len(rounds):
            why = f"rounds in the feed give {dict(wins)} but games.csv says {sheet}"
            rows["skipped"].append((sid, gid, "map", why))
            continue
        rows["games"].append((sid, gid, int(g["game_number"]), rounds[0].map, g["patch"], g["started_at"], *rounds[0].bounds))
        rows["teams"] += [
            (sid, gid, team, g[f"team{i}_name"], sheet[team], team == g["winner_team_id"])
            for i, team in enumerate(sheet, 1)
        ]
        rows["ground"] += [(sid, gid, *square) for square in sorted(match.ground[gid])]
        for r in rounds:
            key = (sid, gid, r.number)
            rows["rounds"].append((*key, r.winner, r.win_type, r.planted, *(r.planted_at or (None, None)), r.ended))
            rows["seen"] += [(*key, *square) for square in sorted(r.seen)]
            for team, side in r.sides.items():
                spots = r.start_spots.get(side) or []
                start = [median(axis) for axis in zip(*spots)] if spots else [None, None]
                rows["round_teams"].append((*key, team, side, r.loadouts[team], *start))
            rows["round_players"] += [
                (*key, p.team_id, p.id, p.name, p.agent, sorted(p.items)) for p in r.players.values()
            ]
            rows["kills"] += [
                (*key, k.event_id, k.seconds, k.phase, k.killer_id, r.players[k.killer_id].team_id, k.victim_id,
                 r.players[k.victim_id].team_id, k.weapon, k.first, *(k.killer_at or (None, None)), *(k.victim_at or (None, None)))
                for k in r.kills
            ]
            rows["other_deaths"] += [(*key, who, r.players[who].team_id, kind) for who, kind in r.other_deaths]
            for h in r.holds:
                rows["holds"].append((*key, h.team_id, h.player_id, h.weapon, h.until, h.ended))
                rows["hold_positions"] += [(*key, h.player_id, h.weapon, *seen) for seen in h.seen]
        rows["casts"] += [
            (sid, gid, c.round, c.event_id, c.team_id, c.side, c.player_id, c.agent, c.ability, c.seconds,
             c.phase, c.x, c.y, c.position_from)
            for c in match.casts
            if c.game_id == gid
        ]
    return rows


def read_one(data: Path, series: Row, games: list[Row]) -> Rows:
    """Runs in a worker process. A match we cannot use comes back as one `skipped` row."""

    def skip(why: str) -> Rows:
        return {"skipped": [(series["series_id"], None, "match", why)]}

    if not games:
        return skip("no maps listed in games.csv")
    if not valid_games(games):
        return skip(f"GRID marked all {len(games)} maps invalid")
    if not (data / series["file"]).is_file():
        return skip(f"feed file missing: {series['file']}")
    try:
        match = read_match(data, series["series_id"], with_ground=True, with_holds=True)
    except Exception as problem:  # one damaged feed must not stop the other matches
        return skip(f"{UNREADABLE} {problem if isinstance(problem, DamagedFile) else f'the feed: {problem!r}'}")
    rows = match_rows(match, games)
    extra = series["ability_supplement"]
    if not extra or not (data / extra).is_file():
        why = "no ability supplement, so its casts use GRID's own, less precise positions"
        rows["skipped"].append((series["series_id"], None, "detail", why))
    return rows


def _insert(db: duckdb.DuckDBPyConnection, rows: Rows) -> None:
    for table, values in rows.items():
        if values:
            columns = [list(column) for column in zip(*values, strict=True)]
            db.execute(f"INSERT INTO {table} SELECT {', '.join(['unnest(?)'] * len(columns))}", columns)


def open_store(path: Path, read_only: bool = True) -> duckdb.DuckDBPyConnection:
    """Dates are UTC, as in the sheets, so they do not shift with the reader's own time zone."""
    db = duckdb.connect(path, read_only=read_only)
    db.execute("SET TimeZone = 'UTC'")
    return db


def _prepare(db: duckdb.DuckDBPyConnection) -> None:
    """Start over when the code has changed since the file was written."""
    db.execute("CREATE TABLE IF NOT EXISTS made_by (code TEXT)")
    if db.execute("SELECT code FROM made_by").fetchall() == [(code_key(),)]:
        return
    db.execute("BEGIN")
    for name, columns in TABLES.items():
        db.execute(f"DROP TABLE IF EXISTS {name}")
        db.execute(f"CREATE TABLE {name} ({columns})")
    db.execute("DELETE FROM made_by")
    db.execute("INSERT INTO made_by VALUES (?)", [code_key()])
    db.execute("COMMIT")


def build_store(data: Path, path: Path, league: League = DEFAULT) -> list[str]:
    """Bring the database up to date and return the ids of the matches that were read again."""
    series = {
        s["series_id"]: s
        for s in read_sheet(data, "val/series.csv")
        if league.has(s["event"])
    }
    games: dict[str, list[Row]] = {sid: [] for sid in series}
    for g in read_sheet(data, "meta/games.csv"):
        if g["series_id"] in games:
            games[g["series_id"]].append(g)
    prints = {sid: fingerprint(data, s, games[sid]) for sid, s in series.items()}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open_store(path, read_only=False) as db:
        _prepare(db)
        stored = dict(db.execute("SELECT series_id, fingerprint FROM matches").fetchall())
        todo = [sid for sid in series if stored.get(sid) != prints[sid]]
        with ProcessPoolExecutor() as pool:
            jobs = {sid: pool.submit(read_one, data, series[sid], games[sid]) for sid in todo}
            for sid in [*(s for s in stored if s not in series), *todo]:
                rows = jobs[sid].result() if sid in jobs else {}
                db.execute("BEGIN")  # one match at a time, so stopping early never leaves half of one
                for table in TABLES:
                    db.execute(f"DELETE FROM {table} WHERE series_id = ?", [sid])
                if sid in series:
                    s = series[sid]
                    used = bool(rows.get("games"))
                    failed = any(why.startswith(UNREADABLE) for *_, why in rows["skipped"])
                    done = None if failed else prints[sid]  # try an unreadable feed again next time
                    rows["matches"] = [
                        (sid, s["event"], s["stage"], s["scheduled_start"], s["teams"], used, done)
                    ]
                    _insert(db, rows)
                db.execute("COMMIT")
    return todo


def report(path: Path, league: League = DEFAULT) -> str:
    """What was used, what was left out and why. Holds team names, so it stays in `derived/`."""
    with open_store(path) as db:
        def one(sql: str) -> tuple:
            return db.execute(sql).fetchone()

        def count(table: str, where: str = "true") -> int:
            return one(f"SELECT count(*) FROM {table} WHERE {where}")[0]

        listed, used = count("matches"), count("matches", "used")
        first, last = one("SELECT min(scheduled_start)::DATE, max(scheduled_start)::DATE FROM matches WHERE used")
        lines = [
            f"# Build report: {league.name}",
            "",
            f"Used {used} of {listed} matches ({first} to {last}): {count('games')} maps, "
            f"{count('rounds')} rounds, {count('casts')} casts.",
            "Round wins equal the scores in games.csv on every map used. A map that disagrees is left out.",
            "",
            "## Matches left out",
            "",
        ]
        left_out = db.execute(
            "SELECT m.series_id, m.title, m.scheduled_start::DATE, coalesce(s.why, 'every map was left out, see below') "
            "FROM matches m LEFT JOIN skipped s ON s.series_id = m.series_id AND s.what = 'match' "
            "WHERE NOT m.used ORDER BY m.scheduled_start, m.series_id"
        ).fetchall()
        lines += [f"- {sid} {title} ({day}): {why}" for sid, title, day, why in left_out] or ["None."]
        details = db.execute(
            "SELECT s.series_id, m.title, s.game_id, s.why FROM skipped s JOIN matches m USING (series_id) "
            "WHERE s.what <> 'match' ORDER BY m.scheduled_start, s.series_id, s.what, s.why"
        ).fetchall()
        lines += ["", "## Notes on matches we used", ""]
        lines += [f"- {sid} {title}{f', map {gid}' if gid else ''}: {why}" for sid, title, gid, why in details] or ["None."]
        lines += ["", "## Weapons held at round start", ""]
        for weapon in ("operator", "odin"):
            total, died, won, gone, unseen = one(
                "SELECT count(*), count(*) FILTER (ended = 'died'), count(*) FILTER (ended = 'round won'), "
                "count(*) FILTER (ended = 'weapon gone'), count(*) FILTER (NOT EXISTS (SELECT 1 FROM hold_positions p "
                "WHERE (p.game_id, p.round, p.player_id, p.weapon) = (h.game_id, h.round, h.player_id, h.weapon) "
                f"AND p.seconds > 0)) FROM holds h WHERE weapon = '{weapon}'"
            )
            lines.append(
                f"- {weapon.capitalize()}: {total} player-rounds. Followed until they died ({died}), the round was won "
                f"({won}), or the weapon was gone ({gone}). No position after the "
                f"start: {unseen}."
            )
        with_kill, unnamed, unplaced, late = one(
            "SELECT count(DISTINCT (game_id, round)), count(*) FILTER (weapon IS NULL), count(*) FILTER (kx IS NULL OR vx IS NULL), "
            "count(*) FILTER (phase = 'after') FROM kills")
        own, team = one("SELECT count(*) FILTER (kind = 'self'), count(*) FILTER (kind = 'team') FROM other_deaths")
        lines += ["", "## Kills", "",
                  f"- {count('kills')} kills in {with_kill} of {count('rounds')} rounds. {unnamed} have no weapon named, {unplaced} have "
                  f"no usable position, and {late} came after the round was won.",
                  f"- Not counted as kills: {own} self kills and {team} team kills."]
        by_source = db.execute("SELECT position_from, count(*) FROM casts GROUP BY 1 ORDER BY 2 DESC").fetchall()
        lines += ["", "## Cast positions", "", *(f"- {source}: {n}" for source, n in by_source)]
    return "\n".join(lines) + "\n"
