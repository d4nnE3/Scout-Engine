"""Who killed whom, and where both players stood.

Counts come from GRID's kill events, after the ones it took back are removed. Kills after a round was won count too, as on
the game's own scoreboard. Team kills and self kills are never in these counts; they are listed beside them.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable

import duckdb

from c9hack.analysis.wording import SIDE

RAW = {word: raw for raw, word in SIDE.items()}
CHOICES = ("", "won", "lost", "pistol")


def ratio(kills: int, deaths: int) -> float | None:
    """Kills per death. None when nobody died, because nothing can be divided by zero."""
    return round(kills / deaths, 2) if deaths else None


def score(kills: int, deaths: int, first: int) -> dict:
    return {"kills": kills, "deaths": deaths, "first": first, "kd": ratio(kills, deaths)}


def scoreboard(db: duckdb.DuckDBPyConnection, series: str) -> dict[tuple[str, str], dict]:
    """(map id, player) -> kills, deaths and first kills. Everyone who played is listed, with zeros if need be."""
    return {(game, player): score(*counts) for game, player, *counts in db.execute(
        "WITH who AS (SELECT DISTINCT game_id, player_id FROM round_players WHERE series_id = $s), "
        "k AS (SELECT game_id, killer_id AS player_id, count(*) AS n, count(*) FILTER (first) AS f FROM kills WHERE series_id = $s GROUP BY 1, 2), "
        "d AS (SELECT game_id, victim_id AS player_id, count(*) AS n FROM kills WHERE series_id = $s GROUP BY 1, 2) "
        "SELECT game_id, player_id, coalesce(k.n, 0), coalesce(d.n, 0), coalesce(k.f, 0) "
        "FROM who LEFT JOIN k USING (game_id, player_id) LEFT JOIN d USING (game_id, player_id)", {"s": series}).fetchall()}


def not_counted(db: duckdb.DuckDBPyConnection, series: str) -> dict[str, dict[str, int]]:
    """map id -> how many self kills and team kills were left out."""
    out: dict[str, dict[str, int]] = defaultdict(lambda: {"self": 0, "team": 0})
    for game, kind, n in db.execute("SELECT game_id, kind, count(*) FROM other_deaths WHERE series_id = ? GROUP BY 1, 2", [series]).fetchall():
        out[game][kind] = n
    return out


def pistols(db: duckdb.DuckDBPyConnection) -> set[tuple[str, int]]:
    """(map id, round) of both pistol rounds: the first round, and the first one after the first switch of sides.

    The second is usually round 13. When a round had no winner and was played again, GRID can skip its number, so it comes later.
    """
    return set(db.execute(
        "WITH s AS (SELECT game_id, team_id, round, side, first_value(side) OVER (PARTITION BY game_id, team_id ORDER BY round) AS began FROM round_teams) "
        "SELECT game_id, min(round) FROM s GROUP BY 1 UNION SELECT game_id, min(round) FROM s WHERE side <> began GROUP BY 1").fetchall())


def rounds_for(db: duckdb.DuckDBPyConnection, team: str, map_name: str, series: str = "", side: str = "", rounds: str = "") -> list[tuple[str, int]]:
    """The rounds this team played on a map that fit the choices. `rounds` is won, lost, pistol, or one round's number."""
    if rounds not in CHOICES and not rounds.isdigit():
        raise ValueError(f"unknown rounds {rounds!r}")
    if side and side not in RAW:
        raise ValueError(f"unknown side {side!r}")
    found = db.execute(
        "SELECT game_id, t.round FROM round_teams t JOIN rounds r USING (series_id, game_id, round) JOIN games g USING (series_id, game_id) "
        "WHERE t.team_id = $team AND g.map = $map AND $series IN ('', series_id) AND $side IN ('', t.side) AND CASE $rounds "
        "WHEN '' THEN true WHEN 'won' THEN r.winner = t.team_id WHEN 'lost' THEN r.winner <> t.team_id "
        "WHEN 'pistol' THEN true ELSE t.round = TRY_CAST($rounds AS INTEGER) END ORDER BY ALL",
        {"team": team, "map": map_name, "series": series, "side": RAW.get(side, ""), "rounds": rounds}).fetchall()
    if rounds != "pistol":
        return found
    both = pistols(db)
    return [r for r in found if r in both]


def spots(dbs: Iterable[duckdb.DuckDBPyConnection], rounds: Iterable[tuple[str, int, str]], place_of: Callable[[float, float], str] | None = None,
          who: str = "", agent: str = "") -> dict:
    """Where the kills and deaths of these rounds happened: a kill where the killer stood, a death where the victim stood.

    Each round is a map id, its number and the team to follow, because similar rounds can come from many teams. `who` and `agent` narrow it to one
    player or one agent. `n` counts every event, also those with no usable place. The rounds may be spread over more than one database.
    """
    rounds = list(rounds)
    games, numbers, teams = ([r[i] for r in rounds] for i in range(3))
    found: dict[str, list] = {"kills": [], "deaths": [], "first": []}
    for db in dbs:
        for kill, first, x, y in db.execute(
            "WITH chosen AS (SELECT unnest($games) AS game_id, unnest($numbers) AS round, unnest($teams) AS team), "
            "e AS (SELECT game_id, round, killer_team = team AS kill, first, CASE WHEN killer_team = team THEN killer_id ELSE victim_id END AS player_id, "
            "CASE WHEN killer_team = team THEN kx ELSE vx END AS x, CASE WHEN killer_team = team THEN ky ELSE vy END AS y "
            "FROM chosen JOIN kills USING (game_id, round) WHERE team IN (killer_team, victim_team)) "
            "SELECT kill, first, x, y FROM e JOIN round_players USING (game_id, round, player_id) WHERE $who IN ('', player_id) AND $agent IN ('', agent) ORDER BY ALL",
            {"games": games, "numbers": numbers, "teams": teams, "who": who, "agent": agent}).fetchall():
            spot = None if x is None else (round(x), round(y))
            found["kills" if kill else "deaths"].append(spot)
            if kill and first:
                found["first"].append(spot)
    out: dict = {"rounds": len(rounds)}
    for kind, all_of in found.items():
        placed = [s for s in all_of if s]
        named = Counter(place_of(*s) for s in placed) if place_of else Counter()
        out[kind] = {"n": len(all_of), "spots": placed, "places": [{"place": p, "n": n} for p, n in sorted(named.items(), key=lambda kv: (-kv[1], kv[0]))]}
    return out
