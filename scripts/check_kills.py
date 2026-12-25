"""Count every kill again from the raw feeds, in every match used, and compare with the database.

Shares no code with `c9hack`. It checks two ways: the kill events left after those GRID took back (killer, victim, weapon,
time and both positions), and GRID's own running kills and deaths for each player at the end of each map.
Run after `c9hack build`: uv run python scripts/check_kills.py [league]
"""

import json
import os
import sys
from collections import Counter, defaultdict
from compression import zstd
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("STL_DATA_DIR") or ROOT.parent / "stl-hackathon-2026-grid-starter").expanduser()
NEEDED = (b'killed-player"', b'started-round"', b'ended-round"', b'won-round"', b'ended-freezetime"', b'won-game"', b'ended-game"')
FAR = 40_000  # the feed parks a few players at -50,000


def place(person: dict) -> tuple:
    spot = person["state"]["game"].get("position")
    return (spot["x"], spot["y"]) if spot and abs(spot["x"]) < FAR else (None, None)


def recount(series: str) -> tuple[str, dict]:
    """Two passes: first note what was taken back, then keep the last playing of each round."""
    events, back, totals, scored = [], Counter(), {}, Counter()
    with zstd.open(DATA / "val" / f"events_{series}_grid.jsonl.zst", "rb") as f:
        for line in f:
            row = json.loads(line) if any(w in line for w in NEEDED) else None
            for e in row["events"] if row else ():
                kind, mark = e["type"], (row["correlationId"], e["type"].replace("!", ""), e["actor"]["id"], e["target"]["id"])
                if "-!" in kind:
                    back[mark] += 1
                game = ((e.get("seriesState") or {}).get("games") or [{}])[-1]
                if e["includesFullState"] and game.get("teams"):
                    totals[game["id"]] = {p["id"]: (p.get("kills", 0), p.get("deaths", 0)) for t in game["teams"] for p in t["players"]}
                events.append((mark, kind, row["occurredAt"], game.get("id"), e))
    blocks, now = {}, None
    for mark, kind, at, game, e in events:
        if kind == "game-started-round":
            now = blocks[e["actor"]["id"], e["target"]["id"]] = {"live": None, "won": False, "deaths": []}
        elif now is None:
            continue
        elif kind == "round-ended-freezetime":
            now["live"] = datetime.fromisoformat(at)
        elif kind == "team-won-round":
            now["won"] = True
        elif kind in ("player-killed-player", "player-selfkilled-player", "player-teamkilled-player"):
            now["deaths"].append((mark, kind, datetime.fromisoformat(at), e))
    kills, others = {}, Counter()
    for (game, name), block in blocks.items():
        if not block["won"]:
            continue
        first = True
        for mark, kind, at, e in block["deaths"]:
            if back[mark]:
                back[mark] -= 1
                continue
            number = int(name.removeprefix("round-"))
            if kind != "player-killed-player":
                others[game, number, e["target"]["id"], "self" if "self" in kind else "team"] += 1
                scored[game, e["target"]["id"]] += e["target"]["stateDelta"]["round"].get("deaths", 0)  # GRID adds a death for only a few of these
                continue
            guns = list(e["actor"]["stateDelta"]["round"].get("weaponKills", {}))
            kills[e["id"]] = (game, number, round((at - block["live"]).total_seconds(), 3), e["actor"]["id"], e["target"]["id"],
                              guns[0] if guns else None, first, *place(e["actor"]), *place(e["target"]))
            first = False
    return series, {"kills": kills, "others": others, "totals": totals, "scored": scored}


def main() -> None:
    folder = ROOT / "derived"
    path = (folder / "leagues" / sys.argv[1] if sys.argv[1:] and sys.argv[1] != "gc-na-2026" else folder) / "matches.duckdb"
    ours, others, used = defaultdict(dict), defaultdict(Counter), defaultdict(set)
    with duckdb.connect(path, read_only=True) as db:
        for series, event, *rest in db.execute(
            "SELECT series_id, event_id, game_id, round, round(seconds, 3), killer_id, victim_id, weapon, first, "
            "kx, ky, vx, vy FROM kills").fetchall():
            ours[series][event] = tuple(rest)
        for series, *key in db.execute("SELECT series_id, game_id, round, player_id, kind FROM other_deaths").fetchall():
            others[series][tuple(key)] += 1
        for series, game in db.execute("SELECT series_id, game_id FROM games").fetchall():
            used[series].add(game)
    wrong, n, compared, added, differ = [], 0, 0, 0, []
    with ProcessPoolExecutor() as pool:
        for series, found in pool.map(recount, used):
            theirs = {i: k for i, k in found["kills"].items() if k[0] in used[series]}
            n += len(theirs)
            wrong += [(series, i, ours[series].get(i), theirs.get(i)) for i in ours[series].keys() | theirs.keys() if ours[series].get(i) != theirs.get(i)]
            if others[series] != Counter({k: c for k, c in found["others"].items() if k[0] in used[series]}):
                wrong.append((series, "other deaths"))
            killed, died, extra = Counter(), Counter(), found["scored"]
            for game, _, _, killer, victim, *_ in ours[series].values():
                killed[game, killer] += 1
                died[game, victim] += 1
            for game in used[series]:
                for who, (k, d) in found["totals"][game].items():
                    compared += 1
                    added += extra[game, who]
                    if (killed[game, who], died[game, who] + extra[game, who]) != (k, d):
                        differ.append((series, game[:8], who, "ours", killed[game, who], died[game, who], "GRID", k, d))
    print(f"{'ok  ' if not wrong else 'WRONG'} {n} kills in {len(used)} matches equal the raw feeds: killer, victim, weapon, time, first kill and both positions")
    print(f"{'ok  ' if not differ else 'WRONG'} kills and deaths of {compared} players on their maps equal GRID's own running totals, once the {added} self or team kills it adds to deaths are set aside")
    for line in (wrong[:8] + differ[:12]):
        print("    ", line)
    sys.exit(bool(wrong or differ))


if __name__ == "__main__":
    main()
