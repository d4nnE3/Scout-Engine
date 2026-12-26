"""Who killed whom, and where both players stood.

Counts come from GRID's kill events, after the ones it took back are removed. Kills after a round was won count too, as on
the game's own scoreboard. Team kills and self kills are never in these counts; they are listed beside them.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable

import duckdb

from c9hack.analysis.wording import SIDE, day, nice, player_name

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


def busiest(events: list[dict], place_of: Callable[[float, float], str]) -> dict[str, list[dict]]:
    """The named places with most kills (by the killer's place), deaths (by the victim's) and first kills."""
    kinds = {"kills": lambda e: e["kind"] == "kill", "deaths": lambda e: e["kind"] == "death", "first": lambda e: e["kind"] == "kill" and e["first"]}
    out = {}
    for name, fits in kinds.items():
        spots = [e["to" if name == "deaths" else "from"] for e in events if fits(e)]
        out[name] = [{"place": p, "n": n} for p, n in sorted(Counter(place_of(*s) for s in spots if s).items(), key=lambda kv: (-kv[1], kv[0]))]
    return out


def heat(db: duckdb.DuckDBPyConnection, team: str, map_name: str, series: str = "", who: str = "", side: str = "", rounds: str = "") -> dict:
    """Every kill and death of one team, or one of its players, in the chosen rounds of a map.

    Each event keeps both places: a kill is drawn where the killer stood, a death where the victim stood.
    """
    chosen = set(rounds_for(db, team, map_name, series, side, rounds))
    if who:  # only rounds this player was in, so the count and its total match
        chosen &= set(db.execute("SELECT game_id, round FROM round_players WHERE team_id = ? AND player_id = ?", [team, who]).fetchall())
    names: dict[str, str] = {}

    def person(player: str, agent: str) -> dict:
        return {"id": player, "name": names.setdefault(player, player_name(db, player)), "agent": nice(agent)}

    events = []
    for game, number, seconds, mine, killer, agent, victim, other, weapon, first, kx, ky, vx, vy, at, versus in db.execute(
        "SELECT k.game_id, k.round, k.seconds, k.killer_team = $team, k.killer_id, a.agent, k.victim_id, b.agent, k.weapon, k.first, "
        "k.kx, k.ky, k.vx, k.vy, m.scheduled_start, o.name FROM kills k JOIN matches m USING (series_id) JOIN games g USING (series_id, game_id) "
        "JOIN round_players a ON (a.game_id, a.round, a.player_id) = (k.game_id, k.round, k.killer_id) "
        "JOIN round_players b ON (b.game_id, b.round, b.player_id) = (k.game_id, k.round, k.victim_id) "
        "JOIN teams o ON o.game_id = k.game_id AND o.team_id <> $team "
        "WHERE g.map = $map AND $series IN ('', k.series_id) AND $team IN (k.killer_team, k.victim_team) "
        "ORDER BY m.scheduled_start, k.game_id, k.round, k.seconds, k.event_id", {"team": team, "map": map_name, "series": series}
    ).fetchall():
        if (game, number) in chosen and who in ("", killer if mine else victim):
            events.append({"kind": "kill" if mine else "death", "first": first, "round": number, "seconds": round(seconds),
                           "killer": person(killer, agent), "victim": person(victim, other), "weapon": weapon and nice(weapon),
                           "from": None if kx is None else [round(kx), round(ky)], "to": None if vx is None else [round(vx), round(vy)],
                           "date": day(at), "against": versus})
    kills, deaths = ([e for e in events if e["kind"] == kind] for kind in ("kill", "death"))
    people = db.execute(
        "SELECT player_id, count(*) FROM round_players JOIN games USING (series_id, game_id) WHERE team_id = ? AND map = ? AND ? IN ('', series_id) "
        "GROUP BY 1 ORDER BY 2 DESC, 1", [team, map_name, series]).fetchall()
    return {
        "team": team, "map": map_name, "side": side, "which": rounds, "rounds": len(chosen), "maps": len({game for game, _ in chosen}),
        "total": score(len(kills), len(deaths), sum(e["first"] for e in kills)), "events": events,
        "players": [{"id": p, "name": names.setdefault(p, player_name(db, p)), "rounds": n} for p, n in people],
        "numbers": [n for _, n in rounds_for(db, team, map_name, series)] if series else [],
    }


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
