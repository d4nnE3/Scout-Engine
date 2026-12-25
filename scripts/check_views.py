"""Recount the Utility and Operator views for every team, map and side with plain Python, not the views' own queries.

Reads derived/matches.duckdb, whose rows check_build.py compares with the raw feeds. Run: uv run python scripts/check_views.py
"""

import sys
from collections import Counter, defaultdict

from c9hack.analysis import tells
from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.economy import timeline
from c9hack.analysis.filters import Filters
from c9hack.analysis.operator import operator
from c9hack.analysis.utility import utility
from c9hack.analysis.zones import CELL_CM, load_zones
from c9hack.config import DERIVED
from c9hack.pipeline.store import open_store

SIDE = {"attacker": "attack", "defender": "defense"}
STARTS = {"0-20s": 0, "20-40s": 20, "40s+": 40}


def window(seconds: float) -> str:
    return "0-20s" if seconds < 20 else "20-40s" if seconds < 40 else "40s+"


def main() -> None:
    db = open_store(DERIVED / "matches.duckdb")
    zones = load_zones(db, DERIVED / "zones.json")
    tells.prepare(db, zones)
    maps = dict(db.execute("SELECT game_id, map FROM games").fetchall())
    rounds, loadout = defaultdict(set), {}
    for game, number, team, side, worth in db.execute("SELECT game_id, round, team_id, side, loadout FROM round_teams").fetchall():
        rounds[team, maps[game], side].add((game, number))
        loadout[game, number, team] = worth
    until, seen = defaultdict(dict), defaultdict(set)
    for game, number, team, who, weapon, end in db.execute(
        "SELECT game_id, round, team_id, player_id, weapon, until FROM holds").fetchall():
        until[weapon, team][game, number] = max(end, until[weapon, team].get((game, number), 0))
    for game, number, team, weapon, seconds, x, y in db.execute(
        "SELECT p.game_id, p.round, h.team_id, p.weapon, seconds, x, y FROM hold_positions p "
        "JOIN holds h USING (game_id, round, player_id, weapon)").fetchall():
        zone = zones[maps[game]].get((int(x // CELL_CM), int(y // CELL_CM)))
        seen[weapon, team].add((game, number, window(seconds), zone, round(x), round(y)))
    used = defaultdict(set)
    casts = Counter()
    for game, number, team, side, ability, phase in db.execute(
        "SELECT game_id, round, team_id, side, ability, phase FROM casts").fetchall():
        if ability in GROUP_OF and phase != "after":
            used[team, maps[game], side, ability].add((game, number))
            casts[team, maps[game], side] += 1

    wrong, checked = [], 0
    for (team, map_name, side), mine in rounds.items():
        for weapon in ("operator", "odin"):
            had = {r: end for r, end in until[weapon, team].items() if r in mine}
            found = operator(db, team, side, map_name, weapon, Filters())
            want = {"rounds": len(mine), "held": len(had)}
            got = {name: found[name] for name in want}
            got["bands"] = sum(b["rounds"] for b in found["bands"]), sum(b["of"] for b in found["bands"])
            want["bands"] = len(had), len(mine)
            got["rich"] = found["bands"][3]["rounds"], found["bands"][3]["of"]
            rich = {r for r in mine if loadout[*r, team] >= 20000}
            want["rich"] = len(rich & set(had)), len(rich)
            got["matches"] = sum(m["rounds"] for m in found["matches"]), sum(m["of"] for m in found["matches"])
            want["matches"] = len(had), len(mine)
            # The economy chart marks the same rounds as the match's row in the table, on this side of the map.
            for m in found["matches"]:
                chart = [r for r in timeline(db, m["id"], map_name, team, weapon, Filters())["rounds"] if r["side"] == SIDE[side]]
                got["chart", m["id"]] = sum(any(x["chosen"] for x in r["holders"]) for r in chart), len(chart)
                want["chart", m["id"]] = m["rounds"], m["of"]
            for w in found["windows"]:
                name = w["window"]
                spots = [s for s in seen[weapon, team] if s[2] == name and s[:2] in had]
                sampled = {s[:2] for s in spots}
                want[name] = len(sampled), sum(had[r] <= STARTS[name] for r in had if r not in sampled), len(had)
                got[name] = w["seen"], w["gone"], w["seen"] + w["gone"] + w["no_sample"]
                # Every spot is a real sample, and the zones count exactly those spots.
                zone_at = {(x, y): z for *_, z, x, y in spots}
                want[name, "spots"] = len(sampled), Counter(z for x, y, _ in w["spots"] if (z := zone_at.get((x, y))))
                got[name, "spots"] = sum((x, y) in zone_at for x, y, _ in w["spots"]), {z["zone"]: z["rounds"] for z in w["zones"]}
                want[name, "depth"], got[name, "depth"] = len(sampled), sum(w["depth"].values())
            checked += 1
            wrong += [(team, map_name, side, weapon, k, got[k], want[k]) for k in want if got[k] != want[k]]
        found = utility(db, team, side, map_name, Filters())
        got = {a["id"]: a["rounds"] for g in found["groups"] for a in g["abilities"]}
        want = {a: len(r) for (t, m, s, a), r in used.items() if (t, m, s) == (team, map_name, side)}
        if got != want or len(found["casts"]) != casts[team, map_name, side] or found["rounds"] != len(mine):
            wrong.append((team, map_name, side, "utility", got, want))
        checked += 1
    print(f"{'ok  ' if not wrong else 'WRONG'} {checked} views over {len(rounds)} team, map and side choices")
    for line in wrong[:10]:
        print("    ", line)
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
