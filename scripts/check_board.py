"""Answer varied What If boards again from the raw feeds, and compare every number with what the app says.

Reads the feeds with check_build.py and check_kills.py, and keeps each round as plain sets, so none of the app's queries or matching is used.
It shares three things with the app: the zone shapes, the names and points of places, and the list of abilities that count.
The site of a plant is worked out another way: the app takes the nearest site in a straight line, and this one by walking.
Checks the suggested setups the same way, at every stop of the slider: which rounds are closest to the board, and the wins and first fights of every pick.
For Plan B it also works out again which rounds are left when nothing placed for the opponent happened, who can move, and who has to stay.
Also times the answers. Run after `c9hack build`: uv run python scripts/check_board.py [league] [boards]
"""

import json
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from random import Random
from time import perf_counter

from check_build import folder_of, raw
from check_kills import recount
from check_tells import low_end, sheet, window

from c9hack.analysis import places
from c9hack.analysis.abilities import GROUP_OF
from c9hack.pipeline.leagues import BY_ID
from c9hack.server import Answers

PARTS = ["setup", "0-20s", "20-40s", "40s+"]
STARTS = {"setup": 0, "0-20s": 0, "20-40s": 20, "40s+": 40}
FLIP = {"attacker": "defender", "defender": "attacker"}
EARLIER = {"gc-na-2026": "gc-na-2025"}
NAMES = {"kay/o": "KAY/O", "frag-ment": "FRAG/ment", "flash-drive": "FLASH/drive", "zero-point": "ZERO/point"}


def call(raw_id: str) -> str:
    return NAMES.get(raw_id) or raw_id.replace("-", " ").capitalize()


def read(league: str, zones: dict, area: dict) -> dict[str, list[dict]]:
    """Every round by map, oldest first: for each side, sets of what was true."""
    ids = {r["series_id"]: r["scheduled_start"] for r in sheet("val/series.csv") if r["event"].startswith(f"{BY_ID[league].region} - ") and r["event"].endswith(BY_ID[league].year)}
    games = {g["game_id"]: g for g in sheet("meta/games.csv") if g["series_id"] in ids and g["session_valid"] == "True"}
    used = sorted({g["series_id"] for g in games.values()})
    with ProcessPoolExecutor() as pool:
        feeds, killed = list(pool.map(raw, used)), dict(pool.map(recount, used))
    rounds = {}
    for feed, series in zip(feeds, used, strict=True):
        for game, n, winner, _, planted, x, y, ended in feed["rounds"]:
            m = games[game]["map"].lower()
            rounds[game, n] = {"map": m, "start": ids[series], "series": series, "game": game, "order": int(games[game]["game_number"]), "n": n, "winner": winner, "ended": ended,
                               "planted": planted, "site": area[m](x, y) if planted and x is not None and m in area else None, "sides": {}, "kills": []}
        side_of = {}
        for game, n, team, side, worth, *_ in feed["teams"]:
            rounds[game, n]["sides"][side] = {"team": team, "worth": worth / 5, "played": set(), "gun": set(), "cast": set(), "held": set(), "seen": set()}
            side_of[game, n, team] = side
        who = {}
        for game, n, team, player, _, agent, items in feed["players"]:
            r = who[game, n, player] = rounds[game, n]["sides"][side_of[game, n, team]], agent, side_of[game, n, team]
            r[0]["played"].add(agent)
            if "operator" in items.split():
                r[0]["gun"].add(agent)

        def zone(game: str, cell: tuple) -> int:
            return zones.get(games[game]["map"].lower(), {}).get(cell, 0)

        for _, game, n, _, player, _, agent, ability, seconds, phase, x, y, _ in feed["casts"]:
            if phase != "after" and ability in GROUP_OF:
                who[game, n, player][0]["cast"].add((agent, ability, "setup" if phase == "setup" else window(seconds), zone(game, (int(x // 150), int(y // 150)))))
        for game, n, player, gun, seconds, x, y in feed["positions"]:
            if gun == "operator":
                who[game, n, player][0]["held"].add((window(seconds), zone(game, (int(x // 150), int(y // 150)))))
        for game, n, player, part, cx, cy in feed["seen"]:
            who[game, n, player][0]["seen"].add((who[game, n, player][1], part, zone(game, (cx, cy))))
        for game, n, seconds, killer, victim, *_ in killed[series]["kills"].values():
            if (game, n) in rounds and seconds <= rounds[game, n]["ended"]:
                (_, by, side), (_, died, other) = who[game, n, killer], who[game, n, victim]
                rounds[game, n]["kills"].append((seconds, side, {(side, by), (other, died)}))
    out = defaultdict(list)
    for r in sorted((r for r in rounds.values() if r["game"] in games), key=lambda r: (r["start"], r["series"], r["order"], r["n"])):
        same = [x for x in out[r["map"]] if x["game"] == r["game"]]
        swapped = same and {s: t["team"] for s, t in same[0]["sides"].items()} != {s: t["team"] for s, t in r["sides"].items()}
        r["swapped"] = swapped
        pistol = not same or (swapped and not same[-1]["swapped"] and not any(x["swapped"] for x in same))
        for t in r["sides"].values():
            w = t["worth"]
            t["buy"] = "Pistol round" if pistol else "Full buy" if w >= 3900 else "Half buy" if w >= 2600 else "Eco" if w >= 1500 else "Save"
        out[r["map"]].append(r)
    return out


def holds(r: dict, piece: dict, level: int, part: str, side: str) -> bool:
    """Whether a round meets a piece, loosened this far."""
    t = r["sides"][side if piece["theirs"] else FLIP[side]]
    kind, agent, zone = piece["kind"], piece["agent"], piece["zone"]
    if kind == "b":
        return level > 0 or t["buy"] == agent
    if kind == "h":
        return [(part, zone) in t["held"], bool(t["gun"]), True][level]
    if kind == "o" and not agent:
        return level > 0 or bool(t["gun"])
    strict = {"a": [], "s": [(agent, part, zone) in t["seen"]], "o": [agent in t["gun"]],
              "c": [(agent, piece["ability"], part, zone) in t["cast"], any(c[:3] == (agent, piece["ability"], part) for c in t["cast"])]}[kind]
    return [*strict, agent in t["played"], True][level]


# When each piece gives something up, as the method says: 1 seen, 2 buy, 3 Operator, 4 where it was cast, 5 that it was cast, 6 the agent.
GIVES = {"s": (1, 6), "b": (2,), "o": (3, 6), "h": (1, 3), "c": (4, 5, 6), "a": (6,)}


def matching(rounds: list[dict], team: str, side: str, pieces: list[dict], part: str, now: set[str]) -> tuple:
    league = [r for r in rounds if STARTS[part] == 0 or r["ended"] > STARTS[part]]
    theirs = [r for r in league if r["sides"][side]["team"] == team and r["series"] in now]
    levels = [int(p["kind"] == "c" and not p["zone"]) for p in pieces]
    drops = sorted((order, -i) for i, p in enumerate(pieces) for order in ((3,) if p["kind"] == "o" and not p["agent"] else GIVES[p["kind"]][levels[i]:]))
    exact = None
    for drop in [None, *drops]:
        if drop:
            levels[-drop[1]] += 1
        found = [[r for r in pool if all(holds(r, p, n, part, side) for p, n in zip(pieces, levels, strict=True))] for pool in (theirs, league)]
        exact = exact or tuple(map(len, found))
        for scope, some in zip(("opponent", "league"), found, strict=True):
            if len(some) >= 20:
                return some, league, scope, levels, exact
    return found[1], league, "league", levels, exact


def given_up(pieces: list[dict], levels: list[int], names: dict[int, str]) -> list[str]:
    out, last = [], {"s": 2, "o": 2, "c": 3, "a": 1}
    asked_for = {(p["theirs"], p["agent"]) for p, level in zip(pieces, levels, strict=True) if p["kind"] in last and p["agent"] and level < last[p["kind"]]}
    for p, level in zip(pieces, levels, strict=True):
        if p["kind"] in last and p["agent"] and level == last[p["kind"]] and (p["theirs"], p["agent"]) in asked_for:
            level -= 1  # another piece still asks for this agent, so only what this piece added was dropped
            if not level:
                continue
        whose = "their" if p["theirs"] else "our"
        thing, start = f"{whose} {call(p['agent'])}", int(p["kind"] == "c" and not p["zone"])
        said = {"b": [f"{whose} buy level: {p['agent'].lower()}"], "s": [f"{thing}'s spot", thing], "o": [f"{thing}'s Operator", thing] if p["agent"] else [f"{whose} Operator"],
                "a": [thing], "h": [f"{whose} Operator's spot", f"{whose} Operator"], "c": [f"{thing} {call(p['ability'])}'s spot", f"{thing} {call(p['ability'])}", thing]}[p["kind"]]
        if level > start:
            out.append(said[level - 1])
    return list(dict.fromkeys(out))


def expected(rounds: list[dict], team: str, side: str, pieces: list[dict], part: str, now: set[str], test: dict, names: dict[int, str]) -> dict:
    strengths = test["strength"]
    some, league, scope, levels, exact = matching(rounds, team, side, pieces, part, now)
    ours = FLIP[side]
    # The shapes of board the test tried: their pieces, then ours. A piece with no place was never in it.
    shape = "".join(sorted(p["kind"] for p in pieces if p["theirs"])) + "/" + "".join(sorted(p["kind"] for p in pieces if not p["theirs"]))
    if shape in {"b/", "/b", "b/b"}:
        test = test["buys"] or {"events": {}, "strength": {}}  # buy levels had their own test, and never with last season added
    in_test = shape in {"b/", "/b", "b/b"} or (shape in {"c/", "cs/", "c/s", "s/s", "cc/s", "cs/s", "ss/s"} and all(p["zone"] for p in pieces))
    order = strengths["casts"]

    def row(event: str, could, did) -> dict:
        a, b = [r for r in some if could(r)], [r for r in league if could(r)]
        k, n, nk, nn = sum(map(did, a)), len(a), sum(map(did, b)), len(b)
        out = {"k": k, "n": n, "matches": len({r["series"] for r in a}), "normal": {"k": nk, "n": nn}}
        if nn:
            out["normal"] |= {"rate": round(100 * nk / nn), "low": round(100 * low_end(nk, nn)), "high": round(100 * (1 - low_end(nn - nk, nn))),
                              "matches": len({r["series"] for r in b})}
        if n < 10 or not nn:
            return out | {"uses": "too few"}
        if not in_test or event not in test["strength"]:
            return out | {"uses": "untested"}
        if not test["events"].get(event, {}).get(part, {}).get("helped"):
            return out | {"uses": "normal"}
        m = test["strength"][event]
        k2, n2 = k + m * nk / nn, n + m
        return out | {"uses": "board", "rate": round(100 * k2 / n2), "low": round(100 * low_end(k2, n2)), "high": round(100 * (1 - low_end(n2 - k2, n2)))}

    def first(r: dict) -> str | None:
        late = [k for k in r["kills"] if STARTS[part] == 0 or k[0] >= STARTS[part]]
        return min(late, key=lambda k: k[0])[1] if late else None  # the feed's order settles a tie

    casts = []
    if part != PARTS[-1]:
        after = PARTS[PARTS.index(part) + 1]
        got_there = lambda r: STARTS[after] == 0 or r["ended"] > STARTS[after]  # noqa: E731
        m = order
        for agent, ability, zone in {(c[0], c[1], c[3]) for r in league for c in r["sides"][side]["cast"] if c[2] == after and c[3]}:
            x = row("casts", lambda r: got_there(r) and agent in r["sides"][side]["played"], lambda r: (agent, ability, after, zone) in r["sides"][side]["cast"])
            if x["normal"]["k"] >= 5 and x["n"] >= 10:
                share = (x["k"] + m * x["normal"]["k"] / x["normal"]["n"]) / (x["n"] + m)
                casts.append((-share, (agent, ability, zone), {"agent": call(agent), "ability": call(ability), "zone": zone, "place": names[zone]} | x))
    return {"scope": scope, "rounds": len(some), "matches": len({r["series"] for r in some}), "exact": {"opponent": exact[0], "league": exact[1]},
            "ignored": given_up(pieces, levels, names),
            "dropped": ["" if n <= (p["kind"] == "c" and not p["zone"]) else "where" if n == 1 and p["kind"] in "shc" else "all" for p, n in zip(pieces, levels, strict=True)], "events": {
                "win": row("win", lambda r: True, lambda r: r["winner"] == r["sides"][ours]["team"]), "plant": row("plant", lambda r: True, lambda r: r["planted"]),
                "kill": row("kill", lambda r: first(r) is not None, lambda r: first(r) == ours),
                "site": [{"site": s} | row("site", lambda r: r["site"] in ("A", "B", "C"), lambda r, s=s: r["site"] == s) for s in "ABC" if any(r["site"] == s for r in rounds)],
                "casts": [x for *_, x in sorted(casts, key=lambda c: (round(c[0], 12), c[1]))[:5]]}}


def alike(rounds: list[dict], team: str, side: str, pieces: list[dict], part: str, now: set[str]) -> list[tuple[int, dict]]:
    """How much each round shares with the board, one point for each different thing."""
    points = []
    for r in (r for r in rounds if STARTS[part] == 0 or r["ended"] > STARTS[part]):
        met = {"team"} if r["sides"][side]["team"] == team and r["series"] in now else set()  # last season never counts as this opponent
        for p in pieces:
            for level in range({"b": 1, "a": 1, "s": 2, "c": 3, "h": 2, "o": 2 if p["agent"] else 1}[p["kind"]]):
                if (p["kind"] != "c" or level or p["zone"]) and holds(r, p, level, part, side):
                    # Two pieces can ask for the same thing, such as one agent being played. That is one point.
                    asks = {"b": ["buy"], "a": ["played"], "s": ["seen", "played"], "c": ["cast", "did", "played"], "h": ["held", "gun"], "o": ["gun", "played"]}[p["kind"]][level]
                    what = {"played": (p["agent"],), "did": (p["agent"], p["ability"]), "gun": (p["agent"],), "buy": (p["agent"],)}.get(asks, (p["agent"], p["ability"], p["zone"]))
                    met.add((p["theirs"], asks, *what))
        points.append((len(met), r))
    return points


def our_rounds(points: list[tuple[int, dict]], ours: str, part: str) -> list[list[dict]]:
    """Our side of the most alike rounds, then wider and wider. Each says if that round was won, and who of ours was in the first fight from here on."""
    def told(r: dict) -> dict:
        late = [k for k in r["kills"] if STARTS[part] == 0 or k[0] >= STARTS[part]]
        fought = {agent for s, agent in min(late, key=lambda k: k[0])[2] if s == ours} if late else set()
        return r["sides"][ours] | {"won": r["winner"] == r["sides"][ours]["team"], "fought": fought}
    return [[told(r) for n, r in points if n >= least] for least in sorted({n for n, _ in points}, reverse=True)]


def suggested(rounds: list[dict], team: str, side: str, pieces: list[dict], part: str, now: set[str], got: dict) -> str:
    """What is wrong with a suggested setup or its Plan B, or nothing."""
    ours, points = FLIP[side], alike(rounds, team, side, pieces, part, now)
    mine = [p for p in pieces if not p["theirs"] and p["agent"] and p["kind"] != "b"]
    chosen, placed = {p["agent"] for p in mine}, {p["agent"]: p["zone"] for p in mine if p["kind"] == "s"}
    pools = our_rounds(points, ours, part)
    of_all, won_all = len(pools[-1]), sum(t["won"] for t in pools[-1])

    def normal(won: int, of: int) -> bool:  # at least as good as this side's rounds as a whole
        return won * of_all >= of * won_all

    def places_of(pool: list[dict], agent: str, but: int = 0) -> bool:
        there = [(s, t["won"]) for t in pool for s in t["seen"] if s[:2] == (agent, part) and s[2] and s[2] != but]
        won = Counter(s for s, good in there if good)
        return any(n >= 10 and normal(won[s], n) for s, n in Counter(s for s, _ in there).items())

    def recount(picks: list[dict], pool: list[dict], wider: list[list[dict]], stands: dict[str, int]) -> str:
        for p in picks:
            key = (p["agent"], part, p["zone"]) if p["kind"] == "s" else (p["agent"], p["ability"], part, p["zone"])
            counts = []
            for some in wider if p["wider"] else [pool]:
                did = [t for t in some if key in t["seen" if p["kind"] == "s" else "cast"]]
                if p["kind"] == "s" or sum((p["agent"], part, stands[p["agent"]]) in t["seen"] for t in did) >= 10:
                    counts.append((sum(t["won"] for t in did), len(did), sum(p["agent"] in t["fought"] for t in did) if p["kind"] == "s" else None))
            if (p["won"], p["of"], p["fights"]) not in counts or p["of"] < 10:
                return f"{key}: app {p['won']}/{p['of']}, first fight {p['fights']}, recount {counts}"
            if not normal(p["won"], p["of"]):
                return f"{key}: {p['won']}/{p['of']} is below this side's normal rate"
        return ""

    for i, pool in enumerate(pools):
        fives = Counter(frozenset(t["played"]) for t in pool if chosen <= t["played"])
        five = sorted(min(fives.items(), key=lambda kv: (-kv[1], sorted(kv[0])))[0]) if fives else []
        often = [a for a, _ in sorted(Counter(a for t in pool for a in t["played"]).items(), key=lambda kv: (-kv[1], kv[0])) if a not in chosen][:10] if len(chosen) < 5 else []
        if len(five) == 5 and all(a in placed or (a in chosen or a in often) and places_of(pool, a) for a in five):
            break
    stands = placed | {p["agent"]: p["zone"] for p in got["picks"] if p["kind"] == "s"}
    if bad := recount(got["picks"], pool, pools[i + 1:], stands):
        return bad
    if len(stands) > 5 or len({(p["kind"], p["agent"]) for p in got["picks"]}) < len(got["picks"]):
        return "more than five agents, or one agent twice"

    # Plan B: the same agents, in rounds where the opponent played those agents and did none of what was placed for them.
    def other_way(r: dict) -> bool:
        for p in (p for p in pieces if p["theirs"]):
            if p["agent"] and p["kind"] != "b" and p["agent"] not in r["sides"][side]["played"]:
                return False
            if p["kind"] != "a" and holds(r, p, int(p["kind"] == "c" and not p["zone"]), part, side):
                return False
        return True

    was = {p["agent"]: p["zone"] for p in got["picks"] if p["kind"] == "s"}
    kept = [p for p in pieces if not p["theirs"] or p["kind"] == "a"]
    left = our_rounds([(n, r) for n, r in alike(rounds, team, side, kept, part, now) if other_way(r)], ours, part)
    for j, some in enumerate(left):
        can = {a for a, zone in was.items() if places_of(some, a, but=zone)}
        if can == set(was):
            break
    if not left or not can:
        return "a Plan B nobody can move for" if got["plan_b"] else ""
    if not got["plan_b"]:
        return f"no Plan B, but {can} could move"
    picks = got["plan_b"]["picks"]
    at = {p["agent"]: p["zone"] for p in picks if p["kind"] == "s"}
    if set(at) != set(was) or {p["agent"] for p in picks if p["stays"]} != set(was) - can or any((at[a] == was[a]) != (a not in can) for a in was):
        return f"Plan B moves {at} from {was}, but {can} can move"
    bad = recount([p for p in picks if not p["stays"]], some, left[j + 1:], placed | at)
    return f"Plan B: {bad}" if bad else ""


def make(rounds: list[dict], pick: Random, zones: list[int], size: int, buys: bool = False) -> tuple[str, str, str, list[dict]]:
    """A board: mostly things that really happened together in one round, sometimes a stray place."""
    part = pick.choice(PARTS)
    r = pick.choice([r for r in rounds if r["ended"] > STARTS[part]])
    side = pick.choice(list(FLIP))
    pieces, placed = [], set()
    if buys:  # buy levels and nothing else
        whose = pick.choice([(True,), (False,), (True, False)])
        return r["sides"][side]["team"], side, part, [{"theirs": t, "kind": "b", "agent": r["sides"][side if t else FLIP[side]]["buy"], "ability": "", "zone": 0} for t in whose]
    for _ in range(size):
        theirs = pick.random() < 0.65
        t, kind = r["sides"][side if theirs else FLIP[side]], pick.choices("scohba", (4, 5, 1, 1, 1, 1))[0]
        p = {"theirs": theirs, "kind": kind, "agent": "", "ability": "", "zone": 0}
        if kind == "b":
            p["agent"] = t["buy"]
        elif kind == "a":
            p["agent"] = pick.choice(sorted(t["played"]))
        elif kind == "h":
            p["zone"] = pick.choice(zones)
        elif kind == "o":
            p["agent"] = pick.choice(["", *sorted(t["gun"] or t["played"])])
        else:
            found = sorted(x for x in t["seen" if kind == "s" else "cast"] if x[-2] == part and x[-1])
            if not found:
                continue
            agent, *ability, _, zone = pick.choice(found)
            p |= {"agent": agent, "ability": ability[0] if ability else "", "zone": pick.choice([zone] * 5 + [pick.choice(zones)] + ([0] if ability else []))}
        once = (theirs, kind, p["agent"] if kind == "s" else "") if kind in "sb" else tuple(p.values())
        if once not in placed:
            placed.add(once)
            pieces.append(p)
    return r["sides"][side]["team"], side, part, pieces


def main() -> None:
    os.environ.pop("GEMINI_API_KEY", None)  # the suggestions here are the app's own, so nothing is ever sent
    league, count = sys.argv[1] if len(sys.argv) > 1 else "gc-na-2026", int(sys.argv[2]) if len(sys.argv) > 2 else 200
    app = Answers(league=BY_ID[league])
    app.ready()
    zones = {m: {tuple(c): z for c, z in cells.items()} for m, cells in app.zones.items()}
    walks = {m: places.nearest(set(zones[m]), places.on_floor([p for p in found if p["name"] == f"{p['area']} Site"], set(zones[m]))) for m, found in places.listed().items() if m in zones}
    area = {m: (lambda x, y, walk=walk: places.at(walk, x, y)[0]) for m, walk in walks.items()}
    rounds = read(league, zones, area)
    now = {r["series"] for found in rounds.values() for r in found}
    older = read(EARLIER[league], zones, area) if league in EARLIER and app.last_season() else {}
    tests = json.loads((folder_of(league) / "board-test.json").read_text())
    pick, wrong, kinds, slow = Random(11), [], Counter(), []
    maps = sorted(rounds, key=lambda m: -len(rounds[m]))
    for i in range(count):
        m, wide = maps[i % len(maps)], bool(older) and i % 4 == 3
        names = {z: app.maps["names"].get(m, {}).get(z, f"Zone {z}") for z in zones[m].values()}
        team, side, part, pieces = make(rounds[m], pick, sorted(names), i % 7, buys=i % 10 == 9)
        text = ";".join(":".join(("t" if p["theirs"] else "o", p["kind"], p["agent"], p["ability"], str(p["zone"]) if p["kind"] in "sch" else "")) for p in pieces)
        asked = {"team": team, "map": m, "side": {"attacker": "attack", "defender": "defense"}[side], "when": str(PARTS.index(part)), "board": text, "wide": "1" if wide else ""}
        app.board(asked)  # the first look at a map reads it
        began = perf_counter()
        got = app.board(asked)
        json.dumps(got)
        slow.append(1000 * (perf_counter() - began))
        pool = rounds[m] + (older.get(m, []) if wide else [])
        want = expected(pool, team, side, pieces, part, now, {**tests["wider" if wide else "usual"], "buys": None if wide else tests["buys"]}, names)
        for key, value in want.items():
            if got[key] != value:
                wrong.append((asked, key, "app", got[key], "recount", value))
        setup = app.suggest({**asked, "risk": str(i % 5 - 2)})
        if bad := suggested(pool, team, side, pieces, part, now, setup):
            wrong.append((asked, "suggestion", bad))
        kinds["full setups"] += len({p["agent"] for p in setup["picks"] if p["kind"] == "s"} | {p["agent"] for p in pieces if not p["theirs"] and p["kind"] == "s"}) == 5
        kinds["suggested agents"] += sum(p["kind"] == "s" for p in setup["picks"])
        kinds["suggested abilities"] += sum(p["kind"] == "c" for p in setup["picks"])
        kinds["plan B"] += bool(setup["plan_b"])
        kinds["plan B agents that move"] += sum(p["kind"] == "s" and not p["stays"] for p in (setup["plan_b"] or {"picks": []})["picks"])
        kinds["plan B agents that stay"] += sum(p["stays"] for p in (setup["plan_b"] or {"picks": []})["picks"])
        kinds[f"{len(pieces)} pieces"] += 1
        kinds["like those tested"] += got["covered"]
        kinds["loosened"] += bool(want["ignored"])
        kinds["whole league"] += want["scope"] == "league"
        kinds["with last season"] += wide
        kinds["under 20 rounds"] += want["rounds"] < 20
    print(f"{'ok  ' if not wrong else 'WRONG'} {count} boards on {len(maps)} maps recounted from the raw feeds: {dict(kinds)}")
    print(f"      answers took {sorted(slow)[len(slow) * 95 // 100]:.1f} ms (95th percentile)")
    for line in wrong[:6]:
        print("    ", str(line)[:900])
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
