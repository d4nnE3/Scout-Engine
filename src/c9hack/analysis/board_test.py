"""Does the What If board know more than the normal rate? Older matches make the estimates, the newest ones score them.

The recipe was written down before any result was seen: the oldest 60% of matches and the next 20% choose how strongly to pull toward
normal, then the oldest 80% predict the newest 20%. Boards are made from what really happened in the scored rounds.
"""

import json
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from random import Random

import duckdb

from c9hack.analysis.board import EVENTS, OTHER, PARTS, STOP_AT, Count, Piece, Rounds, events, likeliest, load, next_casts, pull, similar

STRENGTHS = (0, 5, 10, 20, 40, 80, 160, 320)
SEED, DRAWS = 5, 1000
FILE = "board-test.json"
Scores = dict[tuple[str, str, int], list[tuple[str, float, float]]]  # event, part, strength -> match, the board's score, the normal rate's


def cuts(db: duckdb.DuckDBPyConnection) -> tuple[datetime, datetime]:
    """When the matches that choose the strength begin, and when the matches that score begin."""
    began = [at for (at,) in db.execute("SELECT DISTINCT ON (series_id) began FROM turns ORDER BY series_id").fetchall()]
    began.sort()
    return began[len(began) * 6 // 10], began[len(began) * 8 // 10]


def happened(r: Rounds, some: int) -> dict[tuple[int, str, str, str], list[tuple]]:
    """What each side did in each of these rounds: (round, side, part, "cast" or "seen") -> agents, abilities and zones."""
    out = defaultdict(list)
    for (side, what, *rest), rounds in sorted((k, v) for k, v in r.has.items() if k[1] in ("cast", "seen")):
        rounds &= some
        while rounds:
            bit = rounds & -rounds
            rounds ^= bit
            agent, *ability, part, zone = rest
            out[bit.bit_length() - 1, side, part, what].append((agent, *ability, zone))
    return out


def boards(did: dict, i: int, side: str, part: str, pick: Random) -> list[list[Piece]]:
    """Three boards a coach could have set up for this round. `side` is the opponent's."""
    def one(theirs: bool, what: str) -> Piece | None:
        found = did.get((i, side if theirs else OTHER[side], part, what))
        if not found:
            return None
        agent, *ability, zone = pick.choice(found)
        return Piece(theirs, what, agent, *ability, zone=zone)

    def either() -> Piece | None:
        return one(True, pick.choice(("cast", "seen"))) or one(True, "seen")

    wanted = [[one(True, "cast")], [one(True, "cast"), one(True, "seen")], [either(), either(), one(False, "seen")]]
    return [list(dict.fromkeys(b)) for b in wanted if all(b)]


def score(r: Rounds, build: int, scored: int, strengths: dict[str, tuple[int, ...]], pick: Random) -> Scores:
    out: Scores = defaultdict(list)
    did = happened(r, scored)

    def add(event: str, part: str, series: str, guesses: Callable[[float], list[tuple[Count, bool]]]) -> None:
        for m in strengths[event]:
            pairs = guesses(m)
            if pairs:
                ours = sum((pull(c.k, c.n, c.normal, m) - was) ** 2 for c, was in pairs)
                out[event, part, m].append((series, ours, sum((c.normal - was) ** 2 for c, was in pairs)))

    for i, (series, *_) in enumerate(r.keys):
        bit = 1 << i
        if not bit & scored:
            continue
        for side in OTHER:
            team = r.teams[i][side]
            for part in PARTS:
                if not r.reached[part] & bit:
                    continue
                truth = events(r, side, part, bit)
                for pieces in boards(did, i, side, part, pick):
                    some = similar(r, side, team, pieces, part, build).rounds
                    found = events(r, side, part, some, build)
                    for event in ("win", "plant", "kill"):
                        c, was = found[event], truth[event]
                        if was.n and c.normal_n:
                            add(event, part, series, lambda _, c=c, was=was: [(c, bool(was.k))])
                    if any(c.n for c in truth["site"].values()) and any(c.normal_n for c in found["site"].values()):
                        pairs = [(c, bool(truth["site"][s].k)) for s, c in found["site"].items()]
                        add("site", part, series, lambda _, pairs=pairs: pairs)
                    casts = next_casts(r, side, part, some, build)
                    if casts:
                        def shown(m: float, casts: dict = casts, bit: int = bit, side: str = side, part: str = part) -> list[tuple[Count, bool]]:
                            after = PARTS[PARTS.index(part) + 1]
                            could = [(key, c) for key, c in likeliest(casts, m) if r.reached[after] & r.has[side, "played", key[0]] & bit]
                            return [(c, bool(r.has[side, "cast", key[0], key[1], after, key[2]] & bit)) for key, c in could]
                        add("casts", part, series, shown)
    return out


def spread(rows: list[tuple[str, float, float]], pick: Random) -> tuple[float, float]:
    """The 95% range of the mean difference, drawing whole matches again, because rounds of one match are alike."""
    by_match: dict[str, list[float]] = defaultdict(lambda: [0.0, 0])
    for series, ours, normal in rows:
        by_match[series][0] += ours - normal
        by_match[series][1] += 1
    sums, found = list(by_match.values()), []
    for _ in range(DRAWS):
        drawn = pick.choices(sums, k=len(sums))
        found.append(sum(s for s, _ in drawn) / sum(n for _, n in drawn))
    found.sort()
    return found[round(DRAWS * .025)], found[round(DRAWS * .975) - 1]


def every_map(db: duckdb.DuckDBPyConnection, area_of: Callable[[str], Callable | None], older: duckdb.DuckDBPyConnection | None = None) -> dict[str, Rounds]:
    return {m: with_older(load(db, m, area_of(m)), older, m, area_of(m)) for (m,) in db.execute("SELECT DISTINCT map FROM games ORDER BY 1").fetchall()}


def with_older(r: Rounds, older: duckdb.DuckDBPyConnection | None, map_name: str, area: Callable | None) -> Rounds:
    """The same map with an earlier season added to the whole league. Never to one opponent, because rosters change between seasons."""
    if older:
        ours = r.all
        load(older, map_name, area, into=r)
        for key in [k for k in r.has if k[1] == "team"]:
            r.has[key] &= ours
    return r


def run(maps: dict[str, Rounds], tune: datetime, test: datetime) -> dict:
    """Choose the strengths on the middle matches, then score once on the newest."""
    def collect(cut: datetime, end: datetime | None, strengths: dict[str, tuple[int, ...]]) -> Scores:
        out: Scores = defaultdict(list)
        for name, r in maps.items():
            build = r.before(cut)
            for key, rows in score(r, build, (r.before(end) if end else r.all) & ~build, strengths, Random(f"{SEED} {name}")).items():
                out[key] += rows
        return out

    tuning = collect(tune, test, dict.fromkeys(EVENTS, STRENGTHS))
    strength = {}
    for event in EVENTS:
        lost = {m: [ours for (e, _, s), rows in tuning.items() if (e, s) == (event, m) for _, ours, _ in rows] for m in STRENGTHS}
        # On a tie the stronger pull wins, because it claims less.
        strength[event] = min(STRENGTHS, key=lambda m: (sum(lost[m]) / len(lost[m]) if lost[m] else 0, -m))
    final, pick, found = collect(test, None, {e: (m,) for e, m in strength.items()}), Random(SEED), {}
    for (event, part, _), rows in sorted(final.items(), key=lambda kv: (EVENTS.index(kv[0][0]), PARTS.index(kv[0][1]))):
        low, high = spread(rows, pick)
        ours, normal = (sum(row[i] for row in rows) / len(rows) for i in (1, 2))
        found.setdefault(event, {})[part] = {"board": round(ours, 4), "normal": round(normal, 4), "low": round(low, 4), "high": round(high, 4), "boards": len(rows),
                                             "matches": len({series for series, *_ in rows}), "helped": ours < normal and high < 0}
    return {"strength": strength, "tune_from": f"{tune:%Y-%m-%d}", "test_from": f"{test:%Y-%m-%d}", "stop_at": STOP_AT, "events": found}


def save(folder: Path, found: dict, wider: dict | None) -> None:
    """Scores only, but it sits with the match data because it is made from it."""
    (folder / FILE).write_text(json.dumps({"usual": found, "wider": wider}, indent=1), encoding="utf-8")


def saved(folder: Path) -> dict:
    """The scores, or nothing when the matches were read again after the test."""
    file, database = folder / FILE, folder / "matches.duckdb"
    fresh = file.is_file() and database.is_file() and file.stat().st_mtime >= database.stat().st_mtime
    return json.loads(file.read_text(encoding="utf-8")) if fresh else {}
