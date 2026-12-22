"""Every use of utility on one map and side, for browsing. Unlike the habits, this uses all matches."""

from dataclasses import replace

import duckdb

from c9hack.analysis.abilities import GROUP_OF, GROUPS
from c9hack.analysis.filters import Filters, choose
from c9hack.analysis.screen import WINDOWS
from c9hack.analysis.wording import nice


def owners(db: duckdb.DuckDBPyConnection) -> dict[str, str]:
    """Which agent each ability belongs to."""
    return dict(db.execute("SELECT ability, min(agent) FROM used GROUP BY 1").fetchall())


def utility(db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str, f: Filters) -> dict:
    """An ability can only be used with its agent, so choosing one also narrows the rounds to that agent.

    The list of abilities ignores that choice, so another one can be chosen from it.
    """
    whose = owners(db)
    every = None
    if f.ability:
        every = utility(db, team, side, map_name, replace(f, ability=""))
    if f.ability and not f.agent:
        f = replace(f, agent=whose.get(f.ability, "none"))
    turns = choose(db, team, side, map_name, f)
    casts = db.execute(
        "SELECT x, y, win, turn, ability, agent, zone FROM used WHERE list_contains($turns, turn) "
        "AND $who IN ('', player_id) AND $agent IN ('', agent) AND $ability IN ('', ability) ORDER BY turn, seconds",
        {"turns": turns, "who": f.player, "agent": f.agent, "ability": f.ability},
    ).fetchall()
    rounds_with = dict(db.execute(
        "SELECT agent, count(DISTINCT turn) FROM played WHERE list_contains(?, turn) AND ? IN ('', player_id) GROUP BY 1",
        [turns, f.player]).fetchall())
    names = sorted({c[4] for c in casts})
    used: dict[str, set[int]] = {}
    for *_, turn, ability, _, _ in casts:
        used.setdefault(ability, set()).add(turn)
    return {
        "rounds": len(turns),
        "groups": every["groups"] if every else [
            {"group": group, "abilities": [
                {"id": a, "ability": nice(a), "agent": nice(whose[a]), "rounds": len(used[a]), "of": rounds_with[whose[a]]}
                for a in sorted((a for a in used if GROUP_OF[a] == group), key=lambda a: (-len(used[a]), a))]}
            for group in GROUPS
        ],
        "abilities": [[a, nice(a), GROUP_OF[a]] for a in names],
        "casts": [[round(x), round(y), WINDOWS.index(win), turn, names.index(a), zone]
                  for x, y, win, turn, a, _, zone in casts],
    }
