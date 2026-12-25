"""Check the whole database against the sheets and raw feeds. Shares no reading code with `c9hack`.

Compares every match, map, score, round, team, player, cast, weapon holder, holder position and square a player was
seen in, for all matches used.
The `ground` table is not checked: it only draws the map and is never counted.
Run after `c9hack build`: uv run python scripts/check_build.py [league]
"""

import csv
import json
import sys
from collections import Counter
from compression import zstd
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from math import dist, floor
from pathlib import Path
from statistics import median

import duckdb

from c9hack.config import DERIVED, data_dir

GUNS = {"operator", "odin"}
LEAGUES = {  # which events each league's database must hold
    "gc-na-2026": ("Game Changers NA - ", "2026"), "gc-br-2026": ("Game Changers BR - ", "2026"),
    "gc-emea-2026": ("Game Changers EMEA - ", "2026"), "gc-jpn-2026": ("Game Changers JPN - ", "2026"),
    "gc-kr-2026": ("Game Changers KR - ", "2026"), "gc-latam-2026": ("Game Changers LATAM - ", "2026"),
    "gc-na-2025": ("Game Changers NA - ", "2025"), "vct-americas-2025": ("VCT Americas - ", "2025"),
}


def folder_of(league: str) -> Path:
    return DERIVED if league == "gc-na-2026" else DERIVED / "leagues" / league


OTHER_PRIMARIES = {"ares", "bucky", "bulldog", "guardian", "judge", "marshal", "outlaw", "phantom", "spectre",
                   "stinger", "vandal"} | GUNS
DEATH = ("player-killed-player", "player-selfkilled-player", "player-teamkilled-player")
QUERIES = {
    "rounds": "SELECT game_id, round, winner, win_type, planted, plant_x, plant_y, round(ended, 3) FROM rounds",
    "teams": "SELECT game_id, round, team_id, side, loadout, start_x, start_y FROM round_teams",
    "players": "SELECT game_id, round, team_id, player_id, player, agent, array_to_string(items, ' ') FROM round_players",
    "casts": "SELECT event_id, game_id, round, team_id, player_id, side, agent, ability, round(seconds, 3), phase, "
             "x, y, position_from FROM casts",
    "holds": "SELECT game_id, round, team_id, player_id, weapon, round(until, 3), ended FROM holds",
    "seen": "SELECT game_id, round, player_id, win, cx, cy FROM seen",
    "positions": "SELECT game_id, round, player_id, weapon, round(seconds, 3), x, y FROM hold_positions",
}


SHEET_QUERIES = {
    "matches": "SELECT series_id, event, stage, strftime(scheduled_start, '%Y-%m-%dT%H:%M:%SZ'), title, used FROM matches",
    "games": "SELECT series_id, game_id, number, map, patch, epoch_ms(started_at) FROM games",
    "scores": "SELECT game_id, team_id, name, score, won FROM teams",
}


def from_sheets(league: str) -> dict[str, Counter]:
    """What the sheets alone say should be stored."""
    def rows(name: str) -> list[dict]:
        with open(data_dir() / name, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    region, year = LEAGUES[league]
    wanted = [s for s in rows("val/series.csv") if s["event"].startswith(region) and s["event"].endswith(year)]
    ids = {s["series_id"] for s in wanted}
    games = [g for g in rows("meta/games.csv") if g["series_id"] in ids and g["session_valid"] == "True"]
    used = {g["series_id"] for g in games}
    return {
        "matches": Counter((s["series_id"], s["event"], s["stage"], s["scheduled_start"], s["teams"], s["series_id"] in used)
                           for s in wanted),
        "games": Counter((g["series_id"], g["game_id"], int(g["game_number"]), g["map"].lower(), g["patch"],
                          round(datetime.fromisoformat(g["started_at"]).timestamp() * 1000)) for g in games),
        "scores": Counter((g["game_id"], g[f"team{i}_id"], g[f"team{i}_name"], int(g[f"team{i}_score"]),
                           g[f"team{i}_id"] == g["winner_team_id"]) for g in games for i in "12"),
    }


def lines_of(path: Path):
    with zstd.open(path, "rt") as f:
        yield from map(json.loads, f)


def xy(place: dict | None) -> tuple:
    return (place["x"], place["y"]) if place else (None, None)


def place_of_cast(row: dict | None, event: dict) -> tuple:
    if row and row["quality"] == "ok":
        a, b = row["frame_before"], row["frame_after"]
        if a and b and dist(xy(a["position"]), xy(b["position"])) / (b["offset_ms"] - a["offset_ms"]) > 1.5:  # cm/ms
            return *xy(a["position"]), "before a jump"
        return *xy(row["interpolated"]["position"]), "interpolated"
    near = [f for f in ((row or {}).get("frame_before"), (row or {}).get("frame_after")) if f and abs(f["offset_ms"]) <= 500]
    if near:
        near.sort(key=lambda f: abs(f["offset_ms"]))
        return *xy(near[0]["position"]), "nearest frame"
    return *xy(event["actor"]["state"]["game"]["position"]), "grid"


def brief(e: dict) -> dict:
    """The parts of an event we need, so a feed does not fill the memory."""
    game = ((e.get("seriesState") or {}).get("games") or [{}])[-1]
    people = {p["id"]: p for t in game.get("teams", []) for p in t.get("players", [])}
    out = {
        "id": e["id"], "type": e["type"], "who": e["actor"]["id"], "to": e["target"]["id"],
        "spots": {i: xy(p["position"]) for i, p in people.items() if p.get("position")},
        "worth": {i: p.get("loadoutValue") for i, p in people.items()},
    }
    if e["includesFullState"]:
        out["items"] = {i: {x["id"] for x in p["inventory"]["items"]} for i, p in people.items() if p.get("inventory")}
    if e["type"] in ("round-ended-freezetime", "player-used-ability", "team-won-round", "player-completed-plantBomb",
                     "game-started-round", "player-damaged-player"):
        out["raw"] = {"actor": e["actor"], "teams": game.get("teams", [])}
    return out


def follow(block: list, live: int, won: int, who: str, gun: str) -> tuple[int, str]:
    """List every sign on its own, then take the earliest. The pipeline instead walks event by event."""
    here = [i for i in range(live, len(block)) if who in block[i][1]["spots"]]
    round_end = next((i for i in range(won, len(block)) if block[i][1]["type"] == "game-ended-round"), len(block) - 1)
    died = next((i for i in range(live, round_end + 1) if block[i][1]["type"] in DEATH and block[i][1]["to"] == who),
                len(block))
    hits = {}
    for i in range(live, min(died, round_end + 1)):
        e = block[i][1]
        if e["type"] == "player-damaged-player" and e["who"] == who:
            dealt = e["raw"]["actor"].get("stateDelta", {}).get("round", {}).get("damageDealtSources", [])
            hits[i] = {d["source"]["name"] for d in dealt}
    full = {i: gun in block[i][1]["items"].get(who, ()) for i in range(live, min(died, round_end + 1))
            if "items" in block[i][1] and block[i][1]["type"] in
            ("round-ended-freezetime", "player-completed-plantBomb", "game-ended-round")}
    proofs = [i for i, has in full.items() if has] + [i for i, used in hits.items() if gun in used]  # a hit just after the win proves it was still held at the win
    signs = []  # (where the sign appears, where to stop)
    if gun == "operator":
        for a, b in zip(here, here[1:]):
            if b < died and block[a][1]["worth"][who] - block[b][1]["worth"][who] >= 1500:
                signs.append((b, a))
                break
    for i in [i for i, has in full.items() if not has] + [
        i for i, used in hits.items() if i <= won and gun not in used and used & OTHER_PRIMARIES
    ]:
        signs.append((i, max(p for p in proofs if p < i)))
    if signs:
        # A drop dates the swap best, so when signs share an event take the latest stop.
        sign, stop = min(signs, key=lambda s: (s[0], -s[1]))
        if sign <= won or (block[sign][1]["type"] == "game-ended-round" and stop < won):
            return stop, "weapon gone"
    return (died, "died") if died < won else (won, "round won")


def raw(series: str) -> dict[str, list]:
    """Everything we store, from plain JSON. A replayed round keeps its last playing."""
    extra = {r["grid_event_id"]: r for r in lines_of(data_dir() / "val-ability-supplements" / f"{series}.jsonl.zst")}
    feed = [
        (datetime.fromisoformat(row["occurredAt"]), brief(e))
        for row in lines_of(data_dir() / "val" / f"events_{series}_grid.jsonl.zst")
        for e in row["events"]
    ]
    starts = [i for i, (_, e) in enumerate(feed) if e["type"] == "game-started-round"]
    abandoned = {e["to"] for _, e in feed if e["type"] == "series-!started-game"}  # started, then dropped by GRID
    blocks = {}
    for a, b in zip(starts, [*starts[1:], len(feed)], strict=True):
        blocks[feed[a][1]["who"], feed[a][1]["to"]] = feed[a:b]
    out = {name: [] for name in QUERIES}
    for (game, name), block in blocks.items():
        kinds = [e["type"] for _, e in block]
        if "team-won-round" not in kinds or game in abandoned:
            continue
        key = game, int(name.removeprefix("round-"))
        live, won = kinds.index("round-ended-freezetime"), kinds.index("team-won-round")
        t0, start = block[live]

        def after(i: int) -> float:
            return round((block[i][0] - t0).total_seconds(), 3)

        plants = [e for _, e in block[:won] if e["type"] == "player-completed-plantBomb"]
        plant = plants[-1]["raw"]["actor"]["state"]["game"].get("position") if plants else None
        win = block[won][1]
        out["rounds"].append((*key, win["who"], win["raw"]["actor"]["state"]["round"]["winType"], any(k.endswith("completed-plantBomb") for k in kinds[:won]), *xy(plant), after(won)))
        people = {}
        for team in start["raw"]["teams"]:
            begin = next(t for t in block[0][1]["raw"]["teams"] if t["side"] == team["side"])
            spots = [xy(p["position"]) for p in begin["players"] if p.get("position")]
            middle = [median(s[i] for s in spots) for i in (0, 1)] if spots else (None, None)
            out["teams"].append((*key, team["id"], team["side"], team["loadoutValue"], *middle))
            for p in team["players"]:
                if p["participationStatus"] == "active":
                    items = sorted({i["id"] for i in p["inventory"]["items"]})
                    people[p["id"]] = team["id"], team["side"], p["character"]["id"], items
                    out["players"].append((*key, team["id"], p["id"], p["name"], p["character"]["id"], " ".join(items)))
        # Squares each player was seen in: walk each player on their own, up to their death or the win. The pipeline goes event by event.
        for who in people:
            dies = next((i for i in range(live, won) if block[i][1]["type"] in DEATH and block[i][1]["to"] == who), won + 1)  # the win itself still counts
            spots = {("setup", *start["spots"][who])} if who in start["spots"] else set()
            for i in range(live, dies):
                if who in block[i][1]["spots"]:
                    spots.add(("0-20s" if after(i) < 20 else "20-40s" if after(i) < 40 else "40s+", *block[i][1]["spots"][who]))
            out["seen"] += {(*key, who, part, floor(x / 150), floor(y / 150)) for part, x, y in spots if abs(x) < 40_000}
        for i, (_, e) in enumerate(block):
            if e["type"] == "player-used-ability":
                phase = "setup" if i < live else "live" if i < won else "after"
                team, side, agent, _ = people[e["who"]]
                out["casts"].append((e["id"], *key, team, e["who"], side, agent, e["to"], after(i), phase,
                                     *place_of_cast(extra.get(e["id"]), e["raw"])))
        for who, (team, _, _, items) in people.items():
            for gun in GUNS & set(items):
                stop, ended = follow(block, live, won, who, gun)
                out["holds"].append((*key, team, who, gun, after(stop), ended))
                out["positions"] += {
                    (*key, who, gun, after(i), *block[i][1]["spots"][who])
                    for i in range(live, stop + 1)
                    # the feed parks a few players at -50,000
                    if who in block[i][1]["spots"] and abs(block[i][1]["spots"][who][0]) < 40_000
                }
    return out


def main() -> None:
    league = sys.argv[1] if len(sys.argv) > 1 else "gc-na-2026"
    with duckdb.connect(folder_of(league) / "matches.duckdb", read_only=True) as db:
        db.execute("SET TimeZone = 'UTC'")
        ours = {name: Counter(db.execute(sql).fetchall()) for name, sql in (SHEET_QUERIES | QUERIES).items()}
    found: dict[str, Counter] = from_sheets(league) | {name: Counter() for name in QUERIES}
    ids = [row[0] for row in found["matches"] if row[-1]]
    with ProcessPoolExecutor() as pool:
        for part in pool.map(raw, ids):
            for name, rows in part.items():
                found[name].update(rows)
    for name, rows in ours.items():
        missing, extra = found[name] - rows, rows - found[name]
        print(f"{'BAD ' if missing or extra else 'ok  '} {name}: {rows.total()} stored, {found[name].total()} in the "
              f"source data, {missing.total()} missing, {extra.total()} extra")
        for label, some in (("missing", missing), ("extra", extra)):
            for row in sorted(some, key=str)[:3]:
                print(f"     {label} {row}")
    sys.exit(ours != found)


if __name__ == "__main__":
    main()
