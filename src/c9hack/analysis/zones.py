"""Divide each map into zones, using only where players stood. No Riot art or place names are involved.

Squares where players were seen are the floor; everything else is wall. A piece of floor that is too wide
is cut in two where the cut is shortest for the area it frees, so cuts tend to fall in doorways and
corridors. Zones use all teams and dates and are the same for everyone: they say where places are, not who
used them. This design won a blind comparison against two others.
"""

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterator
from heapq import heappop, heappush
from math import dist
from pathlib import Path

import duckdb

from c9hack.analysis.abilities import GROUP_OF

Cell = tuple[int, int]  # a 1.5 m square
Zones = dict[str, dict[Cell, int]]  # map -> square -> zone number
CELL_CM = 150

SPLIT = 14.5  # cells: a piece wider than this (walking) is cut
LIMIT = 15.5  # cells: hard cap on straight-line width (about 24.75 m)
MOST = 40
SMALL = 60    # cells: a smaller piece joins a neighbour when the cap allows
STEPS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]


def neighbours(floor: set[Cell], c: Cell) -> Iterator[tuple[Cell, float]]:
    """Walkable steps from c. A diagonal may not squeeze past a wall corner."""
    x, y = c
    for dx, dy in STEPS:
        n = (x + dx, y + dy)
        if n in floor and (not (dx and dy) or ((x + dx, y) in floor and (x, y + dy) in floor)):
            yield n, 1.414 if dx and dy else 1.0


def walk(floor: set[Cell], start: Cell) -> dict[Cell, float]:
    """Walking distance from start to every square it can reach."""
    far, queue = {start: 0.0}, [(0.0, start)]
    while queue:
        d, c = heappop(queue)
        for n, step in neighbours(floor, c):
            if d + step < far.get(n, 1e9):
                far[n] = d + step
                heappush(queue, (d + step, n))
    return far


def pieces(floor: set[Cell]) -> Iterator[set[Cell]]:
    left = set(floor)
    while left:
        part = set(walk(left, min(left)))
        left -= part
        yield part


def furthest(far: dict[Cell, float]) -> Cell:
    return max(far, key=lambda c: (far[c], c))  # ties go by position, so results repeat


def width(cells: set[Cell]) -> float:
    edge = [(x, y) for x, y in cells
            if not {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} <= cells]
    return max((dist(a, b) for a in edge for b in edge), default=0)


def cut(part: set[Cell]) -> tuple[set[Cell], set[Cell]] | None:
    """The two halves, or None when the piece is narrow enough already."""
    a = furthest(walk(part, min(part)))
    from_a = walk(part, a)
    b = furthest(from_a)
    if from_a[b] <= SPLIT and width(part) <= LIMIT - 1:
        return None
    from_b = walk(part, b)
    mid = furthest({c: min(from_a[c], from_b[c]) for c in part})
    from_mid = walk(part, mid)
    best = None
    for field in ({c: from_a[c] - from_b[c] for c in part}, from_a, from_b, from_mid):
        order = sorted(part, key=lambda c: (field[c], c))
        side, border = set(), 0
        for i, c in enumerate(order[:-1], 1):
            for n, _ in neighbours(part, c):
                border += -1 if n in side else 1
            side.add(c)
            small = min(i, len(part) - i)
            if small >= .25 * len(part):
                score = (border + 2) / small
                if best is None or score < best[0]:
                    best = (score, set(side))
    return best[1], part - best[1]


def split(floor: set[Cell]) -> list[set[Cell]]:
    todo, done = list(pieces(floor)), []
    while todo:
        part = todo.pop()
        halves = cut(part) if len(part) > 2 else None
        if halves:
            todo += [p for half in halves for p in pieces(half)]
        else:
            done.append(part)
    return done


def touching(a: set[Cell], b: set[Cell], gap: int) -> int:
    """How many cells of a lie within `gap` cells of b."""
    reach = range(-gap, gap + 1)
    return sum(any((x + i, y + j) in b for i in reach for j in reach) for x, y in a)


def merge(zones: list[set[Cell]]) -> list[set[Cell]]:
    """Join small pieces across the longest shared opening, else across a small unseen gap."""
    for gap in (1, 3):
        for part in sorted(zones, key=lambda p: (len(p), min(p))):
            if part not in zones or len(part) >= SMALL:
                continue
            options = [(touching(part, o, gap), -len(o), i)
                       for i, o in enumerate(zones) if o is not part]
            for shared, _, i in sorted(options, reverse=True):
                if shared and width(part | zones[i]) <= LIMIT:
                    zones[i] |= part
                    zones.remove(part)
                    break
    while len(zones) > MOST:  # still too many: share a small piece out among its neighbours
        small = sorted(zones, key=lambda p: (len(p), min(p)))
        shared = next(filter(None, (dissolve(zones, p) for p in small)), None)
        if shared is None:
            break
        zones = shared
    return zones


def dissolve(zones: list[set[Cell]], part: set[Cell]) -> list[set[Cell]] | None:
    """Hand each cell of part to a bordering zone that stays within the cap, or return None."""
    others = [set(z) for z in zones if z is not part]
    left, moved = set(part), True
    while left and moved:
        moved = False
        for c in sorted(left):
            near = sorted((-touching({c}, z, 1), len(z), i) for i, z in enumerate(others)
                          if touching({c}, z, 1))
            for _, _, i in near:
                if width(others[i] | {c}) <= LIMIT:
                    others[i].add(c)
                    left.remove(c)
                    moved = True
                    break
    return None if left else others


def make(casts: set[Cell], seen: set[Cell]) -> dict[Cell, int]:
    """Zones for one map, from squares where utility was cast and where anyone was seen."""
    floor = set(seen)
    # A lone unseen cell inside open floor is a sampling hole, not a wall
    floor |= {(x + dx, y + dy) for x, y in seen for dx, dy in STEPS
              if sum((x + dx + i, y + dy + j) in seen for i, j in STEPS) >= 7}
    zones = [z for z in merge(split(floor)) if len(z) >= 3]
    zones.sort(key=min)
    result = {c: i for i, z in enumerate(zones, 1) for c in z}
    for c in sorted(set(casts) - set(result)):  # casts just off the seen floor
        near = [(dist(c, n), n) for n in result
                if abs(c[0] - n[0]) <= 2 and abs(c[1] - n[1]) <= 2]
        for _, n in sorted(near):
            if width(zones[result[n] - 1] | {c}) <= LIMIT:
                zones[result[n] - 1].add(c)
                result[c] = result[n]
                break
    return result


def squares(db: duckdb.DuckDBPyConnection, before: object = None) -> dict[str, tuple[set[Cell], set[Cell]]]:
    """Per map: squares where utility was cast, and squares where anyone was seen. `before` leaves out later matches."""
    casts, seen = defaultdict(set), defaultdict(set)
    for map_name, ability, cx, cy in db.execute(
        "SELECT DISTINCT map, ability, floor(x / $cell)::INT, floor(y / $cell)::INT FROM ("
        "SELECT series_id, game_id, ability, x, y FROM casts WHERE phase <> 'after' "
        "UNION ALL SELECT series_id, game_id, '', x, y FROM hold_positions) "
        "JOIN games USING (series_id, game_id) JOIN matches USING (series_id) "
        "WHERE $before IS NULL OR scheduled_start < $before",
        {"cell": CELL_CM, "before": before},
    ).fetchall():
        seen[map_name].add((cx, cy))
        if ability in GROUP_OF:
            casts[map_name].add((cx, cy))
    return {m: (casts[m], seen[m]) for m in sorted(seen)}


def load_zones(db: duckdb.DuckDBPyConnection, cache: Path) -> Zones:
    """Zones for every map. Takes about 5 seconds, so the result is kept until the positions or code change."""
    found = squares(db)
    basis = json.dumps([[m, sorted(c), sorted(s)] for m, (c, s) in found.items()])
    key = hashlib.sha256(basis.encode() + Path(__file__).read_bytes()).hexdigest()
    if cache.is_file():
        saved = json.loads(cache.read_text())
        if saved["key"] == key:
            return {m: {(x, y): z for x, y, z in cells} for m, cells in saved["zones"].items()}
    zones = {m: make(*parts) for m, parts in found.items()}
    text = json.dumps({"key": key, "zones": {m: [[*c, z] for c, z in cells.items()] for m, cells in zones.items()}})
    cache.write_text(text)
    return zones
