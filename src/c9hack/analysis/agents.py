"""How teams play one agent on one map and side: where it starts, what it casts from there and when, and where it is seen later.

This is about every team in the league, ours too, and never about one player. A plan is one starting place. Plans come in order of use. Rounds won are
counted beside them and never set the order: the starts that had won most went on to win about as often as normal (docs/METHODOLOGY.md).
We know the places an agent was in, not its route, and where an ability was cast from, not where it landed.
"""

from collections import Counter, defaultdict
from collections.abc import Collection

import duckdb

from c9hack.analysis.board import BEGINS
from c9hack.analysis.screen import WINDOWS
from c9hack.analysis.tells import BASE_ROUNDS, BASE_TEAMS, MIN_TIMES
from c9hack.analysis.wording import nice
from c9hack.analysis.zones import CELL_CM

PLANS = 3
STEPS = 2  # abilities in one part of the round
SHARE = 5  # a step happens in at least one of this many rounds
LATER = (2, 3)  # parts of the round in which we say where the agent is seen

HERE = "FROM turns t JOIN played p USING (turn) WHERE t.map = $map AND side = $side "
AGENTS = f"SELECT agent, count(DISTINCT turn), count(DISTINCT team_id) {HERE} GROUP BY 1"
ROUNDS = """SELECT turn, any_value(team_id), any_value(won), any_value(ended) FROM turns t JOIN played p USING (turn) JOIN rounds r USING (series_id, game_id, round)
WHERE t.map = $map AND side = $side AND agent = $agent GROUP BY 1 ORDER BY 1"""
# Before the round goes live each player has one square: where they stood as it did.
SEEN = """SELECT DISTINCT turn, s.win, s.cx, s.cy, z.zone FROM turns t JOIN played p USING (turn)
JOIN seen s ON (s.series_id, s.game_id, s.round, s.player_id) = (t.series_id, t.game_id, t.round, p.player_id)
JOIN places z ON (z.map, z.cx, z.cy) = (t.map, s.cx, s.cy)
WHERE t.map = $map AND side = $side AND agent = $agent ORDER BY ALL"""
CASTS = "SELECT turn, ability, win, zone, x, y FROM used JOIN turns t USING (turn) WHERE t.map = $map AND side = $side AND agent = $agent ORDER BY turn, seconds, ability, x, y"


def playable(db: duckdb.DuckDBPyConnection, side: str, map_name: str) -> tuple[list[dict], dict[str, dict]]:
    """The agents with enough rounds for a page, most rounds first, and the rounds and teams of every agent played here."""
    rows = db.execute(AGENTS, {"map": map_name, "side": side}).fetchall()
    enough = sorted((-n, agent) for agent, n, teams in rows if n >= BASE_ROUNDS and teams >= BASE_TEAMS)
    return [{"id": agent, "name": nice(agent), "rounds": -n} for n, agent in enough], {agent: {"rounds": n, "teams": teams} for agent, n, teams in rows}


def plans(db: duckdb.DuckDBPyConnection, side: str, map_name: str, agent: str, us: Collection[str] = ()) -> dict:
    """Up to three plans for an agent, and what they are out of. `us` are our own teams, counted beside everyone."""
    where = {"map": map_name, "side": side, "agent": agent}
    team, won, ended = {}, set(), {}
    for turn, whose, win, end in db.execute(ROUNDS, where).fetchall():
        team[turn], ended[turn] = whose, end
        if win:
            won.add(turn)
    stood: dict[str, dict[int, set[int]]] = defaultdict(lambda: defaultdict(set))  # part of the round -> zone -> rounds
    square: dict[int, Counter] = defaultdict(Counter)
    for turn, part, cx, cy, zone in db.execute(SEEN, where).fetchall():
        stood[part][zone].add(turn)
        if part == WINDOWS[0]:
            square[zone][cx, cy] += 1
    casts = db.execute(CASTS, where).fetchall()
    did: dict[tuple, set[int]] = defaultdict(set)
    for turn, ability, part, zone, *_ in casts:
        did[part, ability].add(turn)
        if zone:
            did[part, ability, zone].add(turn)

    def teams(turns: Collection[int]) -> int:
        return len({team[t] for t in turns})

    def common(turns: set[int], of: set[int]) -> bool:
        return len(turns) >= MIN_TIMES and len(turns) * SHARE >= len(of) and teams(turns) >= BASE_TEAMS

    def most(rows: dict[object, set[int]]) -> tuple | None:
        return min(rows.items(), key=lambda row: (-len(row[1]), row[0]), default=None)

    def steps(mine: set[int]) -> list[dict]:
        out = []
        for number, part in enumerate(WINDOWS):
            there = {t for t in mine if ended[t] > BEGINS[part] or not BEGINS[part]}
            found = {key[1]: turns & there for key, turns in did.items() if key[0] == part and len(key) == 2}
            listed = sorted((-len(turns), ability) for ability, turns in found.items() if common(turns, there))[:STEPS]
            for n, ability in listed:
                place = most({key[2]: turns & there for key, turns in did.items() if len(key) == 3 and key[:2] == (part, ability)})
                known = place and common(place[1], there)
                out.append({"part": number, "id": ability, "ability": nice(ability), "rounds": -n, "of": len(there),
                            "zone": place[0] if known else 0, "from": len(place[1]) if known else 0})
        return out

    def later(mine: set[int]) -> list[dict]:
        out = []
        for number in LATER:
            zones = {zone: turns & mine for zone, turns in stood[WINDOWS[number]].items()}
            there = set().union(*zones.values()) if zones else set()
            place = most(zones)
            if place and common(place[1], there):
                out.append({"part": number, "zone": place[0], "rounds": len(place[1]), "of": len(there)})
        return out

    starts = {zone: turns for zone, turns in stood[WINDOWS[0]].items() if len(turns) >= MIN_TIMES and teams(turns) >= BASE_TEAMS}
    ours = {t for t in team if team[t] in us}
    out = []
    for zone, mine in sorted(starts.items(), key=lambda s: (-len(s[1]), -teams(s[1]), s[0]))[:PLANS]:
        cx, cy = min(square[zone], key=lambda at: (-square[zone][at], at))
        listed = steps(mine)
        which = {(WINDOWS[s["part"]], s["id"]): i for i, s in enumerate(listed)}
        out.append({
            "zone": zone, "at": [round((cx + 0.5) * CELL_CM), round((cy + 0.5) * CELL_CM)], "rounds": len(mine), "teams": teams(mine), "won": len(mine & won), "us": len(mine & ours),
            "steps": listed, "later": later(mine),
            "casts": [[round(x), round(y), WINDOWS.index(part), turn, which[part, ability]] for turn, ability, part, _, x, y in casts if turn in mine and (part, ability) in which]})
    return {"rounds": len(team), "teams": teams(team), "won": len(won), "us": len(ours), "plans": out}
