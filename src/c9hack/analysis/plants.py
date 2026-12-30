"""Which site a team plants on when it attacks a map, beside every other team."""

from collections import Counter
from collections.abc import Callable

import duckdb


def plants(db: duckdb.DuckDBPyConnection, team: str, map_name: str, area: Callable[[float, float], str] | None) -> dict:
    """Plants by site, out of plants whose place we know. A plant counts only if it came before the round was won, as everywhere else.

    `area` finds the site of a position. `unplaced` counts plants GRID gave no position for.
    """
    rounds, planted, unplaced = 0, 0, 0
    ours, others = Counter(), Counter()
    for mine, did, x, y in db.execute(
        "SELECT t.team_id = ?, r.planted, plant_x, plant_y FROM rounds r JOIN games g USING (series_id, game_id) "
        "JOIN round_teams t USING (series_id, game_id, round) WHERE g.map = ? AND t.side = 'attacker'", [team, map_name]).fetchall():
        site = area(x, y) if did and x is not None and area else None
        if site:
            (ours if mine else others)[site] += 1
        if mine:
            rounds, planted, unplaced = rounds + 1, planted + bool(did), unplaced + bool(did and not site)
    return {"rounds": rounds, "planted": planted, "unplaced": unplaced,
            "sites": [{"site": s, "n": ours[s], "of": ours.total(), "others": {"rounds": others[s], "of": others.total()}} for s in sorted(ours | others)]}
