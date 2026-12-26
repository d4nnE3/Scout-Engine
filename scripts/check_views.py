"""Recount the Utility and Operator views, and the heat map, for every team, map and side with plain Python, not the views' own queries.

Reads derived/matches.duckdb, whose rows check_build.py compares with the raw feeds. Run: uv run python scripts/check_views.py [league]
"""

import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from check_build import folder_of

from c9hack.analysis import kills, tells
from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.economy import timeline
from c9hack.analysis.filters import Filters
from c9hack.analysis.kills import heat
from c9hack.analysis.operator import operator
from c9hack.analysis.utility import utility
from c9hack.analysis.zones import CELL_CM, load_zones
from c9hack.pipeline.store import open_store

PARTS = 6
SIDE = {"attacker": "attack", "defender": "defense"}
STARTS = {"0-20s": 0, "20-40s": 20, "40s+": 40}


def window(seconds: float) -> str:
    return "0-20s" if seconds < 20 else "20-40s" if seconds < 40 else "40s+"


def check(league: str, part: int) -> tuple[list, int, int]:
    """One share of the team, map and side choices, so several can be checked at the same time."""
    folder = folder_of(league)
    db = open_store(folder / "matches.duckdb")
    zones = load_zones(db, folder / "zones.json")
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

    won = {(g, n): w for g, n, w in db.execute("SELECT game_id, round, winner FROM rounds").fetchall()}
    there = set(db.execute("SELECT game_id, round, player_id FROM round_players").fetchall())
    half = defaultdict(dict)  # the side each team was on, round by round, to find where the second half starts
    for (team, map_name, side), some in rounds.items():
        for game, number in some:
            half[game, team][number] = side
    pistol = set()
    for (game, _), played in half.items():
        order = sorted(played)
        pistol |= {(game, order[0])} | {(game, b) for b in [b for a, b in zip(order, order[1:]) if played[a] != played[b]][:1]}
    fights = defaultdict(list)
    for game, number, killer, team, victim, other, first in db.execute(
        "SELECT game_id, round, killer_id, killer_team, victim_id, victim_team, first FROM kills").fetchall():
        fights[team, game, number].append((killer, "kill", first))
        fights[other, game, number].append((victim, "death", first))

    wrong, checked = [], 0
    share = sorted(rounds.items())[part::PARTS]
    for (team, map_name, side), mine in share:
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
        # The heat map: the whole side, then won, lost and pistol rounds, then its busiest player.
        star = Counter(who for r in mine for who, *_ in fights[team, *r]).most_common(1)
        for kind, who, fits in (("", "", lambda r: True), ("won", "", lambda r: won[r] == team), ("lost", "", lambda r: won[r] != team),
                                  ("pistol", "", lambda r: r in pistol), ("", star[0][0] if star else "", lambda r: True)):
            some = [r for r in mine if fits(r) and (not who or (*r, who) in there)]
            each = [f for r in some for f in fights[team, *r] if who in ("", f[0])]
            k, d, f = (sum(e[1] == "kill" for e in each), sum(e[1] == "death" for e in each), sum(e[1] == "kill" and e[2] for e in each))
            page = heat(db, team, map_name, who=who, side=SIDE[side], rounds=kind)
            got, want = (page["rounds"], page["total"], len(page["events"])), (len(some), {"kills": k, "deaths": d, "first": f, "kd": round(k / d, 2) if d else None}, k + d)
            checked += 1
            if got != want:
                wrong.append((team, map_name, side, "heat", kind, who, got, want))
            # The heat map on Prep, Utility and What If counts a list of rounds with a query of its own.
            small = kills.spots([db], [(*r, team) for r in kills.rounds_for(db, team, map_name, side=SIDE[side], rounds=kind)], who=who)
            if (got := tuple(small[x]["n"] for x in ("kills", "deaths", "first"))) != (k, d, f):
                wrong.append((team, map_name, side, "small heat", kind, who, got, (k, d, f)))
        found = utility(db, team, side, map_name, Filters())
        got = {a["id"]: a["rounds"] for g in found["groups"] for a in g["abilities"]}
        want = {a: len(r) for (t, m, s, a), r in used.items() if (t, m, s) == (team, map_name, side)}
        if got != want or len(found["casts"]) != casts[team, map_name, side] or found["rounds"] != len(mine):
            wrong.append((team, map_name, side, "utility", got, want))
        checked += 1
    return wrong, checked, len(share)


def main() -> None:
    league = sys.argv[1] if len(sys.argv) > 1 else "gc-na-2026"
    with ProcessPoolExecutor(PARTS) as pool:
        found = list(pool.map(check, [league] * PARTS, range(PARTS)))
    wrong = [line for part, _, _ in found for line in part]
    print(f"{'ok  ' if not wrong else 'WRONG'} {sum(n for _, n, _ in found)} views over {sum(n for *_, n in found)} team, map and side choices")
    for line in wrong[:10]:
        print("    ", line)
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
