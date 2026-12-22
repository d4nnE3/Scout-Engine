"""Check five casts, and every number on one plotted map, against the raw feed.

The raw side is read here with plain JSON lookups and shares no code with `c9hack`.
Run: uv run python scripts/check_five_casts.py
"""

import json
import re
import sys
from collections import defaultdict
from compression import zstd
from datetime import datetime

from c9hack.analysis.spot_map import render
from c9hack.config import data_dir
from c9hack.pipeline.match import read_match

REPLAYED = "2934525"  # round 14 of its second map was rolled back and played again
SERIES, TEAM, MAP, SIDE = "2972936", "57787", "abyss", "defender"


def raw_casts(data, series: str) -> dict[str, dict]:
    """Every cast that stands, worked out from the raw lines.

    A replayed round appears twice with the same number, so only its last playing is kept.
    """
    lines = []
    with zstd.open(data / "val" / f"events_{series}_grid.jsonl.zst", "rt") as f:
        for line in f:
            row = json.loads(line)
            lines += [(datetime.fromisoformat(row["occurredAt"]), e) for e in row["events"]]
    extra = {}
    with zstd.open(data / "val-ability-supplements" / f"{series}.jsonl.zst", "rt") as f:
        for line in f:
            row = json.loads(line)
            extra[row["grid_event_id"]] = row
    starts = [i for i, (_, e) in enumerate(lines) if e["type"] == "game-started-round"]
    blocks = {}
    for first, last in zip(starts, starts[1:] + [len(lines)], strict=True):
        start = lines[first][1]
        blocks[start["actor"]["id"], start["target"]["id"]] = lines[first:last]
    out = {}
    for block in blocks.values():
        live_at, live = next((t, e) for t, e in block if e["type"] == "round-ended-freezetime")
        won = next(i for i, (_, e) in enumerate(block) if e["type"] == "team-won-round")
        game = live["seriesState"]["games"][-1]
        for i, (at, e) in enumerate(block):
            if e["type"] != "player-used-ability":
                continue
            team = next(t for t in game["teams"] if t["id"] == e["actor"]["state"]["teamId"])
            who = next(p for p in team["players"] if p["id"] == e["actor"]["id"])
            sup = extra.get(e["id"])
            if sup is None:
                raise SystemExit(f"no supplement for {e['id']}")
            if sup["quality"] == "ok":
                a, b = sup["frame_before"], sup["frame_after"]
                gone = [b["position"][k] - a["position"][k] for k in "xy"]
                too_fast = (gone[0] ** 2 + gone[1] ** 2) ** 0.5 > 1.5 * (b["offset_ms"] - a["offset_ms"])
                pos = a["position"] if too_fast else sup["interpolated"]["position"]
            else:
                near = sorted((abs(f["offset_ms"]), n) for n, f in
                              (("frame_before", sup["frame_before"]), ("frame_after", sup["frame_after"])))
                pos = (sup[near[0][1]]["position"] if near[0][0] <= 500
                       else e["actor"]["state"]["game"]["position"])
            out[e["id"]] = {
                "map": game["map"]["name"],
                "round": live["actor"]["state"]["sequenceNumber"],
                "team_id": team["id"],
                "side": team["side"],
                "player": who["name"],
                "agent": who["character"]["id"],
                "ability": e["target"]["id"],
                "seconds": round((at - live_at).total_seconds(), 3),
                "x": pos["x"],
                "y": pos["y"],
                "quality": sup["quality"],
                "after_won": i > won,
            }
    return out


def main() -> int:
    data = data_dir()
    match = read_match(data, SERIES, with_ground=True)
    ours = {c.event_id: c for c in match.casts}
    raw = raw_casts(data, SERIES)
    rules = {
        "buy phase": lambda r: r["seconds"] < 0,
        "live, first half": lambda r: r["seconds"] > 0 and r["round"] <= 12 and not r["after_won"],
        "live, after the side switch": lambda r: r["seconds"] > 0 and r["round"] > 12 and not r["after_won"],
        "after the round was won": lambda r: r["after_won"],
        "poor position data": lambda r: r["quality"] == "gap_exceeded",
    }
    fields = ("map", "round", "team_id", "side", "player", "agent", "ability", "seconds", "x", "y")
    failed, used = 0, set()
    for name, rule in rules.items():
        found = [k for k, r in raw.items() if rule(r) and k not in used]
        event_id = found[len(found) // 2]
        used.add(event_id)
        r, c = raw[event_id], ours.get(event_id)
        bad = [f for f in fields if c is None or getattr(c, f) != r[f]]
        failed += bool(bad)
        print(f"{'FAIL' if bad else 'ok  '} {name}: {r['map']} round {r['round']}, {r['side']}, {r['player']} "
              f"({r['agent']}) {r['ability']} at {r['seconds']:.1f}s, x {r['x']:.0f} y {r['y']:.0f} {bad or ''}")
    all_same = raw.keys() == ours.keys() and all(
        getattr(ours[k], f) == r[f] for k, r in raw.items() for f in fields
    )
    print(f"{'ok  ' if all_same else 'FAIL'} all {len(raw)} casts agree on all {len(fields)} fields")

    replayed = raw_casts(data, REPLAYED)
    kept = {c.event_id: c for c in read_match(data, REPLAYED).casts}
    undo_ok = replayed.keys() == kept.keys() and all(
        getattr(kept[k], f) == r[f] for k, r in replayed.items() for f in fields
    )
    print(f"{'ok  ' if undo_ok else 'FAIL'} replayed-round match {REPLAYED}: {len(replayed)} standing casts agree")

    # Every square's number, recounted from the raw casts.
    rounds: dict[tuple, set[int]] = defaultdict(set)
    for r in raw.values():
        if (r["map"], r["team_id"], r["side"]) == (MAP, TEAM, SIDE) and not r["after_won"]:
            rounds[r["x"] // 800, r["y"] // 800, r["ability"], r["seconds"] < 0].add(r["round"])
    best: dict[tuple, int] = defaultdict(int)
    for (x, y, *_), seen in rounds.items():
        best[x, y] = max(best[x, y], len(seen))
    page = render(match, MAP, TEAM, SIDE)
    drawn = sorted(int(n) for n in re.findall(r'class="n"[^>]*>(\d+)<', page))
    cards = [int(n) for n in re.findall(r"<b>(\d+)/12</b> rounds,", page)]
    top = sorted((len(seen) for seen in rounds.values() if len(seen) >= 3), reverse=True)[:5]
    plot_ok = drawn == sorted(best.values()) and cards == top
    print(f"{'ok  ' if plot_ok else 'FAIL'} plotted map: {len(drawn)} squares and {len(cards)} spot counts agree")
    return 1 if failed or not all_same or not undo_ok or not plot_ok else 0


if __name__ == "__main__":
    sys.exit(main())
