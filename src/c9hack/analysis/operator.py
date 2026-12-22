"""Who has the Operator (or Odin), when they can afford it, and where they were seen with it.

Positions are samples from events, not a track. A round counts in a time window only with a sample there.
"""

from collections import Counter

import duckdb

from c9hack.analysis.filters import BANDS, Filters, choose
from c9hack.analysis.wording import nice, player_name

WINDOWS = (("0-20s", 0), ("20-40s", 20), ("40s+", 40))
THIRDS = ("deep", "middle", "forward")
BOTH_ENDS = ("fracture",)  # attackers can come from both ends, so forward and deep mean less

# One row per holder, round and window: the real sample nearest the middle of them all, and how far along the line from the defenders' start (0)
# to the attackers' start (1). For attackers "forward" is towards the defenders, so it is turned round.
PROGRESS = """
WITH ends AS (
  SELECT map, median(start_x) FILTER (side = 'attacker') AS ax, median(start_y) FILTER (side = 'attacker') AS ay,
         median(start_x) FILTER (side = 'defender') AS dx, median(start_y) FILTER (side = 'defender') AS dy
  FROM round_teams JOIN games USING (series_id, game_id) GROUP BY 1
), sample AS (
  SELECT turn, win, player_id, side, map, seconds, x, y, zone, median(x) OVER w AS mx, median(y) OVER w AS my, count(*) OVER w AS samples
  FROM held JOIN turns USING (turn) WHERE weapon = $weapon AND map = $map AND side = $side
  WINDOW w AS (PARTITION BY turn, win, player_id)
), spot AS (
  SELECT * FROM sample
  QUALIFY row_number() OVER (PARTITION BY turn, win, player_id ORDER BY (x - mx) ** 2 + (y - my) ** 2, seconds, x, y) = 1
)
SELECT turn, win, player_id, x, y, zone, samples, ntile(3) OVER (PARTITION BY win ORDER BY along, turn, player_id) AS third,
       count(*) OVER (PARTITION BY win)
FROM (SELECT *, ((x - dx) * (ax - dx) + (y - dy) * (ay - dy)) * (CASE WHEN side = 'attacker' THEN -1 ELSE 1 END) AS along
      FROM spot JOIN ends USING (map))
"""


def operator(db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str, weapon: str, f: Filters) -> dict:
    """Player and agent filters mean the holder here, so they do not change how many rounds were played."""
    turns = choose(db, team, side, map_name, Filters(patch=f.patch, five=f.five))
    holds = db.execute(
        "SELECT turns.turn, h.player_id, p.agent, h.until FROM holds h JOIN turns USING (series_id, game_id, round, team_id) "
        "JOIN played p ON p.turn = turns.turn AND p.player_id = h.player_id "
        "WHERE weapon = ? AND list_contains(?, turns.turn) AND ? IN ('', h.player_id) AND ? IN ('', p.agent) ORDER BY 1, 2",
        [weapon, turns, f.player, f.agent],
    ).fetchall()
    until: dict[int, float] = {}
    for turn, _, _, end in holds:
        until[turn] = max(end, until.get(turn, 0))
    held = sorted(until)
    return {
        "weapon": weapon, "rounds": len(turns), "held": len(held),
        "bands": _bands(db, team, side, map_name, weapon, f.patch, turns, held),
        "matches": _matches(db, turns, holds),
        "windows": _windows(db, side, map_name, weapon, {(turn, who) for turn, who, _, _ in holds}, until),
        "other_side": _other_side(db, team, side, map_name, weapon, f),
        "both_ends": map_name in BOTH_ENDS,
    }


def _other_side(db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str, weapon: str, f: Filters) -> dict:
    """The same count on the other side, so an empty screen can say where they do use it."""
    turns = choose(db, team, "attacker" if side == "defender" else "defender", map_name, Filters(patch=f.patch, five=f.five))
    [held] = db.execute(
        "SELECT count(DISTINCT turn) FROM played, unnest(items) i(item) WHERE item = ? AND list_contains(?, turn) "
        "AND ? IN ('', player_id) AND ? IN ('', agent)", [weapon, turns, f.player, f.agent]).fetchone()
    return {"rounds": held, "of": len(turns)}


def _bands(db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str, weapon: str, patch: str,
           turns: list[int], held: list[int]) -> list[dict]:
    """Other teams are counted on the same patch. The other filters are about this team, so they do not apply to them."""
    ours = {band: (n, k) for band, n, k in db.execute(
        "SELECT band, count(*), count(*) FILTER (list_contains($held, turn)) FROM turns WHERE list_contains($turns, turn) "
        "GROUP BY 1", {"held": held, "turns": turns}).fetchall()}
    others = {band: (n, k) for band, n, k in db.execute(
        "SELECT band, count(*), count(*) FILTER (EXISTS (SELECT 1 FROM played p, unnest(p.items) i(item) "
        "WHERE p.turn = t.turn AND item = $weapon)) FROM turns t WHERE side = $side AND map = $map AND team_id <> $team "
        "AND $patch IN ('', patch) GROUP BY 1", {"patch": patch, "weapon": weapon, "side": side, "map": map_name, "team": team}).fetchall()}
    return [{"band": b, "of": ours.get(b, (0, 0))[0], "rounds": ours.get(b, (0, 0))[1],
             "others": {"of": others.get(b, (0, 0))[0], "rounds": others.get(b, (0, 0))[1]}} for b in BANDS]


def _matches(db: duckdb.DuckDBPyConnection, turns: list[int], holds: list[tuple]) -> list[dict]:
    """One row per match, newest first. Two holders in one round are both listed, so holders can add to more."""
    out = {}
    for series, began, opponent, n in db.execute(
        "SELECT t.series_id, t.began, any_value(o.name), count(DISTINCT turn) FROM turns t JOIN teams o "
        "ON (o.series_id, o.game_id) = (t.series_id, t.game_id) AND o.team_id <> t.team_id "
        "WHERE list_contains(?, turn) GROUP BY 1, 2 ORDER BY 2 DESC, 1", [turns],
    ).fetchall():
        out[series] = {"id": series, "date": f"{began:%b %d}", "opponent": opponent, "of": n, "rounds": 0, "holders": []}
    match_of = dict(db.execute("SELECT turn, series_id FROM turns WHERE list_contains(?, turn)", [turns]).fetchall())
    seen: dict[str, dict[tuple[str, str], int]] = {}
    for series in out:
        mine = [(turn, who, agent) for turn, who, agent, _ in holds if match_of[turn] == series]
        out[series]["rounds"] = len({turn for turn, _, _ in mine})
        count = seen.setdefault(series, {})
        for _, who, agent in mine:
            count[who, agent] = count.get((who, agent), 0) + 1
        out[series]["holders"] = [
            {"id": who, "player": player_name(db, who), "agent": nice(agent), "rounds": n}
            for (who, agent), n in sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
    return list(out.values())


def _windows(db: duckdb.DuckDBPyConnection, side: str, map_name: str, weapon: str, chosen: set[tuple[int, str]],
             until: dict[int, float]) -> list[dict]:
    """Seen, no sample, or already gone. The three always add up to every round with the weapon.

    A round is one spot per window, so spots, zones and depth all count the same rounds.
    With two holders, it is the one with more samples.
    """
    spots: dict[tuple[int, str], tuple] = {}
    total: dict[str, int] = {}
    for turn, win, who, x, y, zone, samples, third, count in db.execute(
        PROGRESS, {"weapon": weapon, "side": side, "map": map_name}
    ).fetchall():
        total[win] = count
        if (turn, who) in chosen and samples > spots.get((turn, win), (0,))[0]:
            spots[turn, win] = samples, round(x), round(y), THIRDS[third - 1], zone
    out = []
    for win, start in WINDOWS:
        seen = [turn for turn in until if (turn, win) in spots]
        zones = Counter(spots[turn, win][4] for turn in seen if spots[turn, win][4])
        gone = sum(end <= start for turn, end in until.items() if (turn, win) not in spots)
        out.append({
            "window": win, "seen": len(seen), "gone": gone, "no_sample": len(until) - len(seen) - gone,
            "depth": {name: sum(spots[turn, win][3] == name for turn in seen) for name in THIRDS},
            "compared": total.get(win, 0),
            "zones": [{"zone": z, "rounds": n} for z, n in sorted(zones.items(), key=lambda zn: (-zn[1], zn[0]))],
            "spots": [list(spots[turn, win][1:4]) for turn in seen],
        })
    return out
