"""Which rounds a view counts. Every filter narrows the rounds first, so a count and its total always match."""

from dataclasses import dataclass

import duckdb

BANDS = ("under 5k", "5k to 10k", "10k to 20k", "over 20k")  # total loadout of the team; our choice of limits


@dataclass(frozen=True)
class Filters:
    patch: str = ""
    five: bool = False  # only rounds with the team's most common five agents on this map
    player: str = ""
    agent: str = ""
    ability: str = ""


def usual_five(db: duckdb.DuckDBPyConnection, team: str, map_name: str) -> dict | None:
    """The five agents this team used in most of its games on this map, newest first when tied."""
    rows = db.execute(
        "WITH line AS (SELECT game_id, any_value(began) AS began, list_sort(list(DISTINCT agent)) AS five "
        "FROM played JOIN turns USING (turn) WHERE team_id = ? AND map = ? GROUP BY 1) "
        "SELECT five, count(*), sum(count(*)) OVER () FROM line GROUP BY five ORDER BY 2 DESC, max(began) DESC, 1 LIMIT 1",
        [team, map_name],
    ).fetchall()
    return {"agents": rows[0][0], "games": rows[0][1], "of": int(rows[0][2])} if rows else None


def choose(db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str, f: Filters) -> list[int]:
    """The team's rounds on this map and side that fit the patch, line-up, player and agent.

    With both a player and an agent, that player must have been on that agent.
    """
    five = usual_five(db, team, map_name) if f.five else None
    return [turn for (turn,) in db.execute(
        "SELECT turn FROM turns t WHERE team_id = $team AND side = $side AND map = $map "
        "AND ($patch = '' OR patch = $patch) "
        "AND ($who = '' AND $agent = '' OR EXISTS (SELECT 1 FROM played p WHERE p.turn = t.turn "
        "     AND $who IN ('', p.player_id) AND $agent IN ('', p.agent))) "
        "AND ($five IS NULL OR (SELECT list_sort(list(DISTINCT agent)) FROM played p WHERE p.turn = t.turn) = $five) "
        "ORDER BY turn",
        {"team": team, "side": side, "map": map_name, "patch": f.patch, "who": f.player, "agent": f.agent,
         "five": five["agents"] if five else None},
    ).fetchall()]


def options(db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str) -> dict:
    """What each filter can be set to here, before any filter is used."""
    base = [team, side, map_name]
    patches = db.execute(
        "SELECT patch, count(*) FROM turns WHERE (team_id, side, map) = (?, ?, ?) GROUP BY 1", base).fetchall()
    people = db.execute(
        "SELECT player_id, count(DISTINCT turn) FROM played JOIN turns USING (turn) "
        "WHERE (team_id, side, map) = (?, ?, ?) GROUP BY 1 ORDER BY 2 DESC, 1", base).fetchall()
    agents = db.execute(
        "SELECT agent, count(DISTINCT turn) FROM played JOIN turns USING (turn) "
        "WHERE (team_id, side, map) = (?, ?, ?) GROUP BY 1 ORDER BY 2 DESC, 1", base).fetchall()
    return {
        "patches": [{"id": p, "rounds": n} for p, n in sorted(patches, key=lambda r: [int(x) for x in r[0].split(".")])],
        "players": [{"id": p, "rounds": n} for p, n in people],
        "agents": [{"id": a, "rounds": n} for a, n in agents],
        "five": usual_five(db, team, map_name),
    }
