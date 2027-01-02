"""Recount the Roster page's line-ups with plain loops, and check that Suggest setup never asks one of our five for an agent they are not rated for.

Every player here is made up: the example roster, and random ones. Run: uv run python scripts/check_roster.py [league]
"""

import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations, permutations
from random import Random

from c9hack.analysis import roster
from c9hack.pipeline.leagues import BY_ID
from c9hack.server import Answers, Problem

PARTS = 6


def made_up(dice: Random, agents: list[str], size: int) -> list[dict]:
    return [{"id": str(n), "name": f"P{n}", "note": "", "example": True, "ratings": {a: dice.randint(1, 5) for a in agents if dice.random() < .4}} for n in range(1, size + 1)]


def best_way(agents: tuple[str, ...], five: list[str], ratings: dict) -> tuple[int, int] | None:
    """The lowest rating and the total of the best way to fill a line-up, by trying every order of the players."""
    ways = [[ratings[p].get(a, 0) for a, p in zip(agents, order, strict=True)] for order in permutations(five)]
    return max(((min(w), sum(w)) for w in ways if min(w) >= roster.PLAYS), default=None)


def check(league: str, part: int) -> tuple[list, Counter]:
    app, dice, wrong, seen = Answers(league=BY_ID[league]), Random(part), [], Counter()
    db, (agents, maps) = app.ready(), app.agents_and_maps()
    used, map_of = defaultdict(set), dict(db.execute("SELECT game_id, map FROM games").fetchall())
    for game, team, agent in db.execute("SELECT game_id, team_id, agent FROM round_players").fetchall():
        used[game, team].add(agent)
    for map_name in sorted(maps)[part::PARTS]:
        plain = Counter(tuple(sorted(five)) for (game, _), five in used.items() if map_of[game] == map_name)
        for players in (roster.example(), made_up(dice, agents, 7)):
            ratings, page = {p["id"]: p["ratings"] for p in players}, app.roster({"map": map_name}, {"players": players, "fives": {}})
            found = roster.line_ups(players, roster.played(db, map_name))
            if (page["teams"], page["line_ups"], len(found)) != (sum(plain.values()), len(plain), len(list(combinations(ratings, 5)))):
                wrong.append((map_name, "totals"))
            for f in found:
                can = [(n, way) for line, n in plain.items() if (way := best_way(line, f["five"], ratings))]
                seen["fives"] += 1
                if f["fills"] != len(can) or (f["best"] and (f["best"]["maps"], (f["best"]["low"], f["best"]["total"]))) != max(can, default=None):
                    wrong.append((map_name, f["five"], "line-up"))
    asks = [(t["id"], m["map"], side) for t in app.choices({})["teams"] for m in t["maps"] for side in ("attack", "defense")]
    for team, map_name, side in asks[part::PARTS]:
        players = roster.example()[1:] if dice.random() < .5 else made_up(dice, agents, 5)
        names, ratings = roster.called(players), {p["id"]: p["ratings"] for p in players}
        by_name = {name: ratings[n] for n, name in names.items()}
        try:
            found = app.suggest({"team": team, "map": map_name, "side": side, "when": dice.choice("0123")}, {"names": names, "ratings": ratings})
        except Problem:
            continue
        seen["setups"] += 1
        for plan in (found["picks"], (found["plan_b"] or {}).get("picks", [])):
            who = {p["agent"]: p["player"] for p in plan}
            if len(set(who.values())) != len(who) or any(by_name[name].get(agent, 0) < roster.PLAYS for agent, name in who.items()):
                wrong.append((team, map_name, side, "a player on an agent they are not rated for, or on two"))
    return wrong, seen


def main() -> None:
    league = sys.argv[1] if len(sys.argv) > 1 else "gc-na-2026"
    with ProcessPoolExecutor(PARTS) as pool:
        found = list(pool.map(check, [league] * PARTS, range(PARTS)))
    wrong, seen = [line for part, _ in found for line in part], sum((s for _, s in found), Counter())
    print(f"{'ok  ' if not wrong else 'WRONG'} {seen['fives']} fives recounted, and {seen['setups']} setups use only what their five can play, one agent each")
    for line in wrong[:10]:
        print("    ", line)
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
