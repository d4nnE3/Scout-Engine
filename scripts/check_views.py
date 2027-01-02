"""Recount the Utility and Operator views, the combos, the plants and the heat map, for every team, map and side with plain Python, not the views' own queries.
Agents is recounted for every agent, map and side.

The app takes the nearest site to a plant in a straight line, and this one by walking.
Reads derived/matches.duckdb, whose rows check_build.py compares with the raw feeds. Run: uv run python scripts/check_views.py [league]
"""

import sys
from collections import Counter, defaultdict
from itertools import combinations
from math import atan2, degrees, sqrt
from concurrent.futures import ProcessPoolExecutor

from check_build import folder_of

from c9hack.analysis import agents as agent_page
from c9hack.analysis import kills, places, tells
from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.combos import combos
from c9hack.analysis.economy import timeline
from c9hack.analysis.filters import Filters
from c9hack.analysis.operator import operator
from c9hack.analysis.plants import plants
from c9hack.analysis.utility import utility
from c9hack.analysis.zones import CELL_CM, load_zones
from c9hack.config import OUR_TEAMS
from c9hack.pipeline.store import open_store

PARTS = 6
SIDE = {"attacker": "attack", "defender": "defense"}
STARTS = {"0-20s": 0, "20-40s": 20, "40s+": 40}


def window(seconds: float) -> str:
    return "0-20s" if seconds < 20 else "20-40s" if seconds < 40 else "40s+"


def stands_out(k: int, n: int, others: list[tuple[int, int]]) -> bool:
    """The rules for a habit, written out again: 5 rounds, others with 20 rounds from 2 teams, and the low end of the 95% interval above their rate."""
    had = [(a, b) for a, b in others if b]
    if k < 5 or len(had) < 2 or sum(b for _, b in had) < 20:
        return False
    z = 1.96
    low = (k / n + z * z / (2 * n) - z * sqrt(k / n * (1 - k / n) / n + z * z / (4 * n * n))) / (1 + z * z / n)
    return low > sum(a for a, _ in had) / sum(b for _, b in had)


def check(league: str, part: int) -> tuple[list, int, int, int]:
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

    # Combos: every two casts of one team in one round, both after the start, from two agents and at most 3 seconds apart.
    live, agents = defaultdict(list), defaultdict(set)
    for game, number, team, agent, ability, seconds in db.execute("SELECT game_id, round, team_id, agent, ability, seconds FROM casts WHERE phase = 'live'").fetchall():
        if ability in GROUP_OF:
            live[game, number, team].append((ability, agent, seconds))
    for game, number, team, agent in db.execute("SELECT game_id, round, team_id, agent FROM round_players").fetchall():
        agents[game, number, team].add(agent)
    close, pairs_in = defaultdict(set), Counter()
    for (team, map_name, side), some in rounds.items():
        for r in some:
            for one, two in combinations(live[*r, team], 2):
                if one[1] != two[1] and abs(one[2] - two[2]) <= 3 + 1e-6:
                    key = (team, map_name, side, *sorted((one[:2], two[:2])))
                    close[key].add(r)
                    pairs_in[key] += 1
    teams = {team for team, *_ in rounds}

    walks, straight = {}, {}
    for m, found in places.listed().items():
        if m in zones:
            floor = set(zones[m])
            walks[m] = places.nearest(floor, places.on_floor([p for p in found if p["name"] == f"{p['area']} Site"], floor))
            straight[m] = places.site_of(found)
    planted = {(g, n): places.at(walks[maps[g]], x, y)[0] if x is not None else "" for g, n, x, y in db.execute("SELECT game_id, round, plant_x, plant_y FROM rounds WHERE planted").fetchall()}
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

    # Operator: who held it in which round, and which of their kills give a direction.
    match_of = dict(db.execute("SELECT game_id, series_id FROM games").fetchall())
    holding = defaultdict(dict)
    for game, number, team, player, weapon, end in db.execute("SELECT game_id, round, team_id, player_id, weapon, until FROM holds").fetchall():
        holding[weapon, team][game, number, player] = end
    shots = defaultdict(list)
    for game, number, player, team, weapon, at, *line in db.execute(
        "SELECT game_id, round, killer_id, killer_team, weapon, seconds, kx, ky, vx, vy FROM kills WHERE kx IS NOT NULL AND vx IS NOT NULL").fetchall():
        if 0 <= at <= holding[weapon, team].get((game, number, player), -1) and line[:2] != line[2:]:
            shots[weapon, team].append(((game, number), player, "40s+" if at >= 40 else "20-40s" if at >= 20 else "0-20s", degrees(atan2(line[3] - line[1], line[2] - line[0]))))

    wrong, checked, found_pairs = [], 0, 0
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
            # The list of holders, then the first one alone: their rounds, portraits and cones.
            mine_held = {k: v for k, v in holding[weapon, team].items() if k[:2] in mine}
            who = Counter(k[2] for k in mine_held)
            got["holders"] = {p: sum(x["rounds"] for x in found["holders"]["list"] if x["id"] == p) for p in {x["id"] for x in found["holders"]["list"]}}, found["holders"]["matches"]
            want["holders"] = dict(who), len({match_of[g] for g, *_ in mine_held})
            for player in ["", *[p for p, _ in who.most_common(1)]]:
                alone = operator(db, team, side, map_name, weapon, Filters(player=player)) if player else found
                for w in alone["windows"]:
                    own = [s for s in shots[weapon, team] if s[0] in mine and s[2] == w["window"] and player in ("", s[1])]
                    turns = sorted(degrees(atan2(s["to"][1], s["to"][0])) for s in w["shots"])
                    apart = [abs((a - b + 180) % 360 - 180) < 0.2 for a, b in zip(turns, sorted(s[3] for s in own))]
                    got["cones", player, w["window"]] = len(turns), all(apart), sum(i["rounds"] for i in w["icons"])
                    want["cones", player, w["window"]] = len(own), True, sum(z["rounds"] for z in w["zones"])
            for w in found["windows"]:
                name = w["window"]
                spots = [s for s in seen[weapon, team] if s[2] == name and s[:2] in had]
                sampled = {s[:2] for s in spots}
                want[name] = len(sampled), sum(had[r] <= STARTS[name] for r in had if r not in sampled), len(had)
                got[name] = w["seen"], w["gone"], w["seen"] + w["gone"] + w["no_sample"]
                # Every spot is a real sample, and the zones count exactly those spots.
                zone_at = {(x, y): z for *_, z, x, y in spots}
                want[name, "spots"] = len(sampled), Counter(z for x, y in w["spots"] if (z := zone_at.get((x, y))))
                got[name, "spots"] = sum((x, y) in zone_at for x, y in w["spots"]), {z["zone"]: z["rounds"] for z in w["zones"]}
            checked += 1
            wrong += [(team, map_name, side, weapon, k, got[k], want[k]) for k in want if got[k] != want[k]]
        # The heat map: the whole side, then won, lost and pistol rounds, then its busiest player.
        star = Counter(who for r in mine for who, *_ in fights[team, *r]).most_common(1)
        for kind, who, fits in (("", "", lambda r: True), ("won", "", lambda r: won[r] == team), ("lost", "", lambda r: won[r] != team),
                                  ("pistol", "", lambda r: r in pistol), ("", star[0][0] if star else "", lambda r: True)):
            some = [r for r in mine if fits(r) and (not who or (*r, who) in there)]
            each = [f for r in some for f in fights[team, *r] if who in ("", f[0])]
            k, d, f = (sum(e[1] == "kill" for e in each), sum(e[1] == "death" for e in each), sum(e[1] == "kill" and e[2] for e in each))
            page = kills.spots([db], [(*r, team) for r in kills.rounds_for(db, team, map_name, side=SIDE[side], rounds=kind)], who=who)
            got, want = (page["rounds"], *(page[x]["n"] for x in ("kills", "deaths", "first"))), (len([r for r in mine if fits(r)]), k, d, f)
            checked += 1
            if got != want:
                wrong.append((team, map_name, side, "heat", kind, who, got, want))
        if side == "attacker":
            others = {r for (t, m, s), some in rounds.items() if (m, s) == (map_name, side) and t != team for r in some}
            ours, theirs = (Counter(planted[r] for r in some if r in planted) for some in (mine, others))
            page = plants(db, team, map_name, straight[map_name])
            got = page["rounds"], page["planted"], page["unplaced"], {s["site"]: (s["n"], s["of"], *s["others"].values()) for s in page["sites"]}
            known, rest = ours.total() - ours[""], theirs.total() - theirs[""]
            want = len(mine), ours.total(), ours[""], {s: (ours[s], known, theirs[s], rest) for s in sorted(set(ours) | set(theirs)) if s}
            checked += 1
            if got != want:
                wrong.append((team, map_name, side, "plants", got, want))
        found = utility(db, team, side, map_name, Filters())
        got = {a["id"]: a["rounds"] for g in found["groups"] for a in g["abilities"]}
        want = {a: len(r) for (t, m, s, a), r in used.items() if (t, m, s) == (team, map_name, side)}
        if got != want or len(found["casts"]) != casts[team, map_name, side] or found["rounds"] != len(mine):
            wrong.append((team, map_name, side, "utility", got, want))
        want = {}
        for (who, m, s, a, b), did in close.items():
            if (who, m, s) == (team, map_name, side):
                could = {t: [r for r in rounds.get((t, m, s), ()) if {a[1], b[1]} <= agents[*r, t]] for t in teams}
                others = [(len(close.get((t, m, s, a, b), ())), len(could[t])) for t in teams - {team}]
                if stands_out(len(did), len(could[team]), others):
                    want[f"{a[0]}+{b[0]}"] = (len(did), len(could[team]), sum(x for x, _ in others), sum(x for _, x in others), len({match_of[g] for g, _ in did}),
                                              len({match_of[g] for g, _ in could[team]}), pairs_in[who, m, s, a, b])
        got = {c["id"]: (c["rounds"], c["of"], *c["others"].values(), c["matches"], c["of_matches"], len(c["links"])) for c in combos(db, team, side, map_name, Filters())}
        if got != want:
            wrong.append((team, map_name, side, "combos", got, want))
        found_pairs += len(want)
        checked += 2
    return wrong, checked, len(share), found_pairs


def check_agents(league: str) -> tuple[list, int, int]:
    """Every agent's page again, one round at a time. The rules are written out here, not taken from the app."""
    folder = folder_of(league)
    db = open_store(folder / "matches.duckdb")
    zones = load_zones(db, folder / "zones.json")
    tells.prepare(db, zones)
    maps = dict(db.execute("SELECT game_id, map FROM games").fetchall())
    over = {(g, n): (winner, ended) for g, n, winner, ended in db.execute("SELECT game_id, round, winner, ended FROM rounds").fetchall()}
    sides = {(g, n, t): side for g, n, t, side in db.execute("SELECT game_id, round, team_id, side FROM round_teams").fetchall()}
    stood, cast = defaultdict(lambda: defaultdict(set)), defaultdict(list)
    for g, n, who, part, cx, cy in db.execute("SELECT game_id, round, player_id, win, cx, cy FROM seen").fetchall():
        if zone := zones[maps[g]].get((cx, cy)):
            stood[g, n, who][part].add(zone)
    for g, n, who, ability, phase, at, x, y in db.execute("SELECT game_id, round, player_id, ability, phase, seconds, x, y FROM casts").fetchall():
        if ability in GROUP_OF and phase != "after":
            cast[g, n, who].append(("setup" if phase == "setup" else window(at), ability, zones[maps[g]].get((int(x // CELL_CM), int(y // CELL_CM)))))
    pages = defaultdict(list)
    for g, n, team, who, agent in db.execute("SELECT game_id, round, team_id, player_id, agent FROM round_players").fetchall():
        pages[maps[g], sides[g, n, team], agent].append({"team": team, "won": over[g, n][0] == team, "ended": over[g, n][1], "stood": stood[g, n, who], "cast": cast[g, n, who]})

    def often(rows: list[dict], has, of: list[dict]) -> int:
        """In how many rounds it happened, or 0 when that is not 5 rounds, 2 teams and a fifth."""
        did = [r for r in rows if has(r)]
        return len(did) if len(did) >= 5 and len({r["team"] for r in did}) >= 2 and len(did) / len(of) >= 0.2 else 0

    def top(rows: list[dict], values) -> tuple[int, int] | None:
        """The zone in most rounds, the lowest number first when two are equal."""
        count = Counter(z for r in rows for z in set(values(r)))
        return min(((-n, z) for z, n in count.items()), default=None)

    wrong, shown, listed = [], 0, defaultdict(list)
    for (map_name, side, agent), rows in sorted(pages.items()):
        if len(rows) < 20 or len({r["team"] for r in rows}) < 2:
            continue
        shown += 1
        listed[map_name, side].append((agent, len(rows)))
        starts = defaultdict(list)
        for r in rows:
            for zone in r["stood"]["setup"]:
                starts[zone].append(r)
        order = sorted((-len(v), -len({r["team"] for r in v}), z) for z, v in starts.items() if len(v) >= 5 and len({r["team"] for r in v}) >= 2)[:3]
        want = []
        for _, _, zone in order:
            mine, steps, later = starts[zone], [], []
            for number, (part, begins) in enumerate((("setup", -1), ("0-20s", 0), ("20-40s", 20), ("40s+", 40))):
                there = [r for r in mine if number < 2 or r["ended"] > begins]
                found = [(-k, a) for a in {a for r in there for p, a, _ in r["cast"] if p == part} if (k := often(there, lambda r: any(c[:2] == (part, a) for c in r["cast"]), there))]
                for k, a in sorted(found)[:2]:
                    best = top(there, lambda r: [z for p, b, z in r["cast"] if (p, b) == (part, a) and z])
                    known = best and often(there, lambda r: (part, a, best[1]) in r["cast"], there)
                    steps.append((number, a, -k, len(there), best[1] if known else 0, known or 0))
                if number > 1:
                    alive = [r for r in mine if r["stood"][part]]
                    best = top(alive, lambda r: r["stood"][part])
                    if best and (k := often(alive, lambda r: best[1] in r["stood"][part], alive)):
                        later.append((number, best[1], k, len(alive)))
            drawn = sum((("setup", "0-20s", "20-40s", "40s+").index(p), a) in {s[:2] for s in steps} for r in mine for p, a, _ in r["cast"])
            want.append((zone, len(mine), len({r["team"] for r in mine}), sum(r["won"] for r in mine), sum(r["team"] in OUR_TEAMS for r in mine), steps, later, drawn))
        page = agent_page.plans(db, side, map_name, agent, OUR_TEAMS)
        got = [(p["zone"], p["rounds"], p["teams"], p["won"], p["us"], [(s["part"], s["id"], s["rounds"], s["of"], s["zone"], s["from"]) for s in p["steps"]],
                [(x["part"], x["zone"], x["rounds"], x["of"]) for x in p["later"]], len(p["casts"])) for p in page["plans"]]
        whole = len(rows), len({r["team"] for r in rows}), sum(r["won"] for r in rows), sum(r["team"] in OUR_TEAMS for r in rows)
        if got != want or whole != tuple(page[k] for k in ("rounds", "teams", "won", "us")):
            wrong.append((map_name, side, agent, got, want))
        listed["plans"].append(len(want))
    for (map_name, side), want in ((k, v) for k, v in listed.items() if k != "plans"):
        got = [(a["id"], a["rounds"]) for a in agent_page.playable(db, side, map_name)[0]]
        if got != sorted(want, key=lambda a: (-a[1], a[0])):
            wrong.append((map_name, side, "agents", got, want))
    return wrong, shown, sum(listed["plans"])


def main() -> None:
    league = sys.argv[1] if len(sys.argv) > 1 else "gc-na-2026"
    with ProcessPoolExecutor(PARTS) as pool:
        pages = pool.submit(check_agents, league)
        found = list(pool.map(check, [league] * PARTS, range(PARTS)))
        unlike, shown, plans = pages.result()
    wrong = [line for part, *_ in found for line in part] + unlike
    print(f"{'ok  ' if not wrong else 'WRONG'} {sum(n for _, n, *_ in found)} views over {sum(n for *_, n, _ in found)} team, map and side choices, with {sum(n for *_, n in found)} combos; {shown} agent pages with {plans} plans")
    for line in wrong[:10]:
        print("    ", line)
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
