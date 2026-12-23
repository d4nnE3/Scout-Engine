"""Smooth outlines for our own map drawing, made from the squares where players stood. No Riot art is involved."""

from collections import defaultdict
from math import dist

import duckdb

from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.zones import CELL_CM, Cell

Point = tuple[float, float]
SMALL_HOLE, SMALL_ISLAND = 6, 8  # squares: smaller gaps and specks are sampling noise, not walls or rooms


def groups(cells: set[Cell]) -> list[set[Cell]]:
    """Cells joined edge to edge."""
    left, out = set(cells), []
    while left:
        todo, part = [left.pop()], set()
        while todo:
            x, y = c = todo.pop()
            part.add(c)
            near = {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & left
            left -= near
            todo += near
        out.append(part)
    return out


def tidy(cells: set[Cell]) -> set[Cell]:
    """Fill pinholes and drop specks. For drawing only: counting never uses this."""
    xs, ys = [x for x, _ in cells], [y for _, y in cells]
    box = {(x, y) for x in range(min(xs) - 1, max(xs) + 2) for y in range(min(ys) - 1, max(ys) + 2)}
    filled = cells | {c for hole in groups(box - cells) if len(hole) < SMALL_HOLE for c in hole}
    parts = groups(filled)
    big = [p for p in parts if len(p) >= SMALL_ISLAND] or [max(parts, key=len)]
    return set().union(*big)


def edges(cells: set[Cell]) -> list[list[Point]]:
    """Closed loops around the cells, one point per square edge. Holes come out as their own loops."""
    after: dict[Cell, list[Cell]] = {}
    for x, y in cells:
        for a, b, beyond in (((x, y), (x + 1, y), (x, y - 1)), ((x + 1, y), (x + 1, y + 1), (x + 1, y)),
                             ((x + 1, y + 1), (x, y + 1), (x, y + 1)), ((x, y + 1), (x, y), (x - 1, y))):
            if beyond not in cells:
                after.setdefault(a, []).append(b)
    loops = []
    while after:
        start = at = min(after)
        loop, came = [], None
        while at in after:
            ways = after[at]
            # Where two squares touch only at a corner, turn left so they stay separate.
            left = (at[0] - (at[1] - came[1]), at[1] + (at[0] - came[0])) if came else None
            to = ways.pop(ways.index(left) if left in ways else 0)
            if not ways:
                del after[at]
            loop.append(((at[0] + to[0]) / 2, (at[1] + to[1]) / 2))
            came, at = at, to
            if at == start:
                break
        loops.append(loop)
    return loops


def smooth(loop: list[Point], times: int = 2) -> list[Point]:
    """Average each point with its neighbours, so a staircase becomes a slope."""
    for _ in range(times):
        around = zip([loop[-1], *loop[:-1]], loop, [*loop[1:], loop[0]], strict=True)
        loop = [((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4) for a, b, c in around]
    return loop


def thin(line: list[Point], within: float = 0.12) -> list[Point]:
    """Leave out points that lie on a nearly straight line (Douglas-Peucker)."""
    if len(line) < 3:
        return line
    (ax, ay), (bx, by) = line[0], line[-1]
    long = dist(line[0], line[-1])
    off = [abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / long if long else dist((x, y), line[0]) for x, y in line]
    far = max(range(len(line)), key=off.__getitem__)
    if off[far] <= within:
        return [line[0], line[-1]]
    return thin(line[: far + 1], within)[:-1] + thin(line[far:], within)


def outline(cells: set[Cell]) -> list[list[list[int]]]:
    """Smooth loops in game units (centimetres). Fill with the even-odd rule, so holes stay empty."""
    out = []
    for loop in edges(cells):
        soft = smooth(loop)
        out.append([[round(x * CELL_CM), round(y * CELL_CM)] for x, y in thin([*soft, soft[0]])[:-1]])
    return out


def spread(zones: dict[Cell, int], floor: set[Cell]) -> dict[Cell, int]:
    """Give each floor square the zone it touches first, so zones fill the drawing. Counting uses the originals."""
    out = {c: n for c, n in zones.items() if c in floor}
    edge = sorted(out)
    while edge:
        found: dict[Cell, int] = {}
        for x, y in edge:
            for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if c in floor and c not in out:
                    found.setdefault(c, out[x, y])
        out |= found
        edge = sorted(found)
    return out


def ground_of(db: duckdb.DuckDBPyConnection) -> dict[str, set[Cell]]:
    """Every square a player was seen on, by map."""
    ground: dict[str, set[Cell]] = defaultdict(set)
    for map_name, cx, cy in db.execute(
        "SELECT DISTINCT map, cx, cy FROM ground JOIN games USING (series_id, game_id)"
    ).fetchall():
        ground[map_name].add((cx, cy))
    return ground


def cast_squares(db: duckdb.DuckDBPyConnection) -> dict[str, dict[Cell, int]]:
    """How many times any team cast utility from each square, by map. For naming zones."""
    found: dict[str, dict[Cell, int]] = defaultdict(dict)
    for map_name, cx, cy, n in db.execute(
        "SELECT map, floor(x / $cell)::INT, floor(y / $cell)::INT, count(*) FROM casts "
        "JOIN games USING (series_id, game_id) WHERE phase <> 'after' AND ability IN (SELECT unnest($known)) GROUP BY ALL",
        {"cell": CELL_CM, "known": list(GROUP_OF)},
    ).fetchall():
        found[map_name][cx, cy] = n
    return found


def areas(zones: dict[Cell, int], ground: set[Cell]) -> dict[Cell, int]:
    """The zones, grown to fill the floor we draw. For drawing and naming only: counting uses the originals."""
    return spread(zones, tidy(ground | set(zones))) or zones


def map_shape(zones: dict[Cell, int], ground: set[Cell]) -> dict:
    """What the page needs to draw one map: the floor, and each zone with a point well inside it."""
    floor = tidy(ground | set(zones))
    by_zone: dict[int, set[Cell]] = {}
    for cell, number in areas(zones, ground).items():
        by_zone.setdefault(number, set()).add(cell)
    return {
        "floor": outline(floor),
        "zones": {n: {"shape": outline(cells), "at": inside(cells)} for n, cells in sorted(by_zone.items())},
    }


def inside(cells: set[Cell]) -> list[int]:
    """The middle of the square nearest the zone's centre, so a label never sits outside a bent zone."""
    centre = sum(x for x, _ in cells) / len(cells), sum(y for _, y in cells) / len(cells)
    x, y = min(cells, key=lambda c: (dist(c, centre), c))
    return [round((x + 0.5) * CELL_CM), round((y + 0.5) * CELL_CM)]
