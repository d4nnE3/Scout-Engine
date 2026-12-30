"""Who has the Operator (or Odin), when they can afford it, and where they were seen with it.

Positions are samples from events, not a track. A round counts in a time window only with a sample there.
The feed never says which way a player looks. A kill does: the line from the holder to the victim.
"""

from collections import Counter
from math import hypot
from statistics import median

import duckdb

from c9hack.analysis.filters import BANDS, Filters, choose
from c9hack.analysis.wording import nice, player_name
from c9hack.analysis.zones import CELL_CM

WINDOWS = (("0-20s", 0), ("20-40s", 20), ("40s+", 40))

# One row per holder, round and window: the real sample nearest the middle of them all.
SIGHTINGS = """
WITH sample AS (
  SELECT turn, win, player_id, seconds, x, y, zone, median(x) OVER w AS mx, median(y) OVER w AS my, count(*) OVER w AS samples
  FROM held JOIN turns USING (turn) WHERE weapon = $weapon AND map = $map AND side = $side
  WINDOW w AS (PARTITION BY turn, win, player_id)
)
SELECT turn, win, player_id, x, y, zone, samples FROM sample
QUALIFY row_number() OVER (PARTITION BY turn, win, player_id ORDER BY (x - mx) ** 2 + (y - my) ** 2, seconds, x, y) = 1
ORDER BY turn, win, player_id
"""

# Every kill with the weapon while its holder still had it, with where both players stood.
SHOTS = """
SELECT turn, CASE WHEN seconds < 20 THEN '0-20s' WHEN seconds < 40 THEN '20-40s' ELSE '40s+' END, killer_id, kx, ky, vx, vy, coalesce(zone, 0)
FROM kills k JOIN holds h USING (series_id, game_id, round, weapon) JOIN turns t USING (series_id, game_id, round, team_id)
LEFT JOIN places p ON p.map = t.map AND p.cx = floor(kx / CELL) AND p.cy = floor(ky / CELL)
WHERE k.killer_id = h.player_id AND weapon = $weapon AND t.map = $map AND side = $side AND seconds BETWEEN 0 AND h.until
  AND kx IS NOT NULL AND vx IS NOT NULL ORDER BY turn, seconds, event_id
""".replace("CELL", str(CELL_CM))


def operator(db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str, weapon: str, f: Filters) -> dict:
    """Player and agent filters mean the holder here, so they do not change how many rounds were played."""
    turns = choose(db, team, side, map_name, Filters(patch=f.patch, five=f.five))
    everyone = db.execute(
        "SELECT turns.turn, h.player_id, p.agent, h.until FROM holds h JOIN turns USING (series_id, game_id, round, team_id) "
        "JOIN played p ON p.turn = turns.turn AND p.player_id = h.player_id "
        "WHERE weapon = ? AND list_contains(?, turns.turn) ORDER BY 1, 2", [weapon, turns],
    ).fetchall()
    holds = [x for x in everyone if f.player in ("", x[1]) and f.agent in ("", x[2])]
    until: dict[int, float] = {}
    for turn, _, _, end in holds:
        until[turn] = max(end, until.get(turn, 0))
    held = sorted(until)
    return {
        "weapon": weapon, "rounds": len(turns), "held": len(held),
        "bands": _bands(db, team, side, map_name, weapon, f.patch, turns, held),
        "matches": _matches(db, turns, holds),
        "holders": _holders(db, everyone),
        "windows": _windows(db, side, map_name, weapon, {(turn, who): agent for turn, who, agent, _ in holds}, until),
        "other_side": _other_side(db, team, side, map_name, weapon, f),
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


def _holders(db: duckdb.DuckDBPyConnection, everyone: list[tuple]) -> dict:
    """Everyone who started a round with it, whoever is chosen. In how many matches each did shows whether it moves between players."""
    match_of = dict(db.execute("SELECT turn, series_id FROM turns").fetchall())
    turns: dict[tuple[str, str], set[int]] = {}
    for turn, who, agent, _ in everyone:
        turns.setdefault((who, agent), set()).add(turn)
    return {"of": len({x[0] for x in everyone}), "matches": len({match_of[x[0]] for x in everyone}),
            "list": [{"id": who, "player": player_name(db, who), "agent": nice(agent), "agent_id": agent, "rounds": len(mine), "matches": len({match_of[t] for t in mine})}
                     for (who, agent), mine in sorted(turns.items(), key=lambda kv: (-len(kv[1]), kv[0]))]}


def _icons(spots: list[tuple]) -> list[dict]:
    """The chosen holder at each place: the real spot nearest the middle of the ones there."""
    zones: dict[int, list[tuple]] = {}
    for spot in spots:
        if spot[2]:
            zones.setdefault(spot[2], []).append(spot)
    out = []
    for zone, there in sorted(zones.items(), key=lambda zs: (-len(zs[1]), zs[0])):
        mx, my = median(x for x, *_ in there), median(y for _, y, *_ in there)
        x, y, *_ = min(there, key=lambda s: ((s[0] - mx) ** 2 + (s[1] - my) ** 2, s))
        out.append({"zone": zone, "x": x, "y": y, "rounds": len(there), "agent": nice(Counter(s[3] for s in there).most_common(1)[0][0])})
    return out


def _windows(db: duckdb.DuckDBPyConnection, side: str, map_name: str, weapon: str, chosen: dict[tuple[int, str], str],
             until: dict[int, float]) -> list[dict]:
    """Seen, no sample, or already gone. The three always add up to every round with the weapon.

    A round is one spot per window, so spots and zones count the same rounds.
    With two holders, it is the one with more samples.
    """
    spots: dict[tuple[int, str], tuple] = {}
    for turn, win, who, x, y, zone, samples in db.execute(
        SIGHTINGS, {"weapon": weapon, "side": side, "map": map_name}
    ).fetchall():
        if (turn, who) in chosen and samples > spots.get((turn, win), (0,))[0]:
            spots[turn, win] = samples, round(x), round(y), zone, chosen[turn, who]
    shots: dict[str, list[dict]] = {win: [] for win, _ in WINDOWS}
    for turn, win, who, kx, ky, vx, vy, zone in db.execute(SHOTS, {"weapon": weapon, "side": side, "map": map_name}).fetchall():
        if (turn, who) in chosen and (far := hypot(vx - kx, vy - ky)):
            shots[win].append({"zone": zone, "x": round(kx), "y": round(ky), "agent": nice(chosen[turn, who]), "to": [round((vx - kx) / far, 3), round((vy - ky) / far, 3)]})
    out = []
    for win, start in WINDOWS:
        seen = [turn for turn in until if (turn, win) in spots]
        zones = Counter(spots[turn, win][3] for turn in seen if spots[turn, win][3])
        gone = sum(end <= start for turn, end in until.items() if (turn, win) not in spots)
        out.append({
            "window": win, "seen": len(seen), "gone": gone, "no_sample": len(until) - len(seen) - gone,
            "zones": [{"zone": z, "rounds": n} for z, n in sorted(zones.items(), key=lambda zn: (-zn[1], zn[0]))],
            "spots": [list(spots[turn, win][1:3]) for turn in seen],
            "icons": _icons([spots[turn, win][1:] for turn in seen]), "shots": shots[win],
        })
    return out
