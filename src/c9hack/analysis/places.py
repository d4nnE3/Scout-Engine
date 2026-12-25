"""Give our zones the names players use, such as "C Garage".

The names and their points are in library/places.toml. Every floor square belongs to the nearest named place, by
walking. A zone is named for the place most utility in it was cast from, by any team, or for two places when it is split
between them. A habit is named the same way from its own casts, so its name says where it really happened.
These are labels only: which rounds count, and every number, still come from the zones.
"""

import re
import tomllib
from collections import Counter
from collections.abc import Callable
from heapq import heappop, heappush
from math import atan2, degrees, dist
from pathlib import Path

from c9hack.analysis.zones import CELL_CM, Cell, neighbours

FILE = Path(__file__).parents[1] / "library" / "places.toml"
PICTURES = FILE.with_name("map_images.toml")
OFF_FLOOR = 6  # squares (9 m): a point further than this from any floor is a mistake in the list, so it is left out
SPLIT = 0.6    # a second place with at least this share of the first one's squares is named too
# "Map top", not "upper": to a player, upper means height.
ROUND = ["map top", "map top right", "map right", "map bottom right", "map bottom", "map bottom left", "map left",
         "map top left"]


def listed() -> dict[str, list[dict]]:
    return tomllib.loads(FILE.read_text(encoding="utf-8"))


def pictures() -> dict[str, dict[str, int]]:
    """Where Riot's picture of each map sits, in game units."""
    return tomllib.loads(PICTURES.read_text(encoding="utf-8"))


def on_map(places: list[dict], floor: set[Cell], starts: dict[str, list[int]]) -> list[dict]:
    """The places we can trust. A spawn that misses the floor is put where the teams really start, from match data."""
    good = on_floor(places, floor)
    real = {"Attacker Spawn": starts.get("attack"), "Defender Spawn": starts.get("defense")}
    return [p if p["name"] in good else p | {"x": real[p["name"]][0], "y": real[p["name"]][1]}
            for p in places if p["name"] in good or real.get(p["name"])]


def most(count: Counter) -> str:
    """The commonest place, or the top two when the second is nearly as common."""
    (first, n), *rest = sorted(count.items(), key=lambda item: (-item[1], item[0]))
    return f"{first} / {rest[0][0]}" if rest and rest[0][1] >= SPLIT * n else first


def of_spots(owner: dict[Cell, str], spots: list[list[int]]) -> str | None:
    """The place some casts came from. A spot just off the drawn floor counts for the nearest square."""
    if not owner or not spots:
        return None
    return most(Counter(at(owner, *spot) for spot in spots))


def site_of(places: list[dict]) -> Callable[[float, float], str] | None:
    """The site (A, B or C) a plant belongs to: the nearest one, since a spike can only be planted on a site. None when the map lists no sites.

    The nearest named place of any kind will not do. On Lotus, one corner of B Site is nearer to C Link.
    """
    sites = {p["area"]: (p["x"], p["y"]) for p in places if p["name"] == f"{p['area']} Site"}
    return (lambda x, y: min(sites, key=lambda s: (dist(sites[s], (x, y)), s))) if sites else None


def at(owner: dict[Cell, str], x: float, y: float) -> str:
    cell = int(x // CELL_CM), int(y // CELL_CM)
    return owner[cell if cell in owner else min(owner, key=lambda o: (dist(o, cell), o))]


def on_floor(places: list[dict], floor: set[Cell]) -> dict[str, Cell]:
    """The square each place sits on. Places that miss the floor are dropped rather than guessed."""
    out = {}
    for place in places:
        point = place["x"] / CELL_CM - 0.5, place["y"] / CELL_CM - 0.5
        cell = min(floor, key=lambda c: (dist(c, point), c))
        if dist(cell, point) <= OFF_FLOOR:
            out[place["name"]] = cell
    return out


def nearest(floor: set[Cell], points: dict[str, Cell]) -> dict[Cell, str]:
    """The nearest place to every square, by walking. A piece of floor with no place in it uses straight lines."""
    owner: dict[Cell, str] = {}
    queue = [(0.0, name, cell) for name, cell in sorted(points.items())]
    while queue:
        far, name, cell = heappop(queue)
        if cell in owner:
            continue
        owner[cell] = name
        for step, length in neighbours(floor, cell):
            if step not in owner:
                heappush(queue, (far + length, name, step))
    for cell in floor - set(owner) if points else ():
        owner[cell] = min(points, key=lambda name: (dist(points[name], cell), name))
    return owner


def label(zones: dict[Cell, int], places: list[dict], owner: dict[Cell, str], casts: dict[Cell, int] | None = None,
          ) -> tuple[dict[int, str], dict[int, str]]:
    """The name and the area (A, B, C, Mid, Attacker, Defender) of every zone. Empty when the map has no places.
    `casts` counts casts by square. A zone without any is named for its floor."""
    used: dict[int, Counter] = {}
    covers: dict[int, Counter] = {}
    cells: dict[int, list[Cell]] = {}
    for cell, number in zones.items():
        cells.setdefault(number, []).append(cell)
        if cell in owner:
            covers.setdefault(number, Counter())[owner[cell]] += 1
            if casts and casts.get(cell):
                used.setdefault(number, Counter())[owner[cell]] += casts[cell]
    area = {place["name"]: place["area"] for place in places}
    same: dict[str, list[int]] = {}
    for number, count in sorted(covers.items()):
        same.setdefault(most(used.get(number, count)), []).append(number)
    middle = {n: (sum(x for x, _ in c) / len(c), sum(y for _, y in c) / len(c)) for n, c in cells.items()}
    names = {n: name if len(group) == 1 else f"{name} ({word})"
             for name, group in same.items() for n, word in zip(group, apart([middle[n] for n in group]), strict=True)}
    return names, {n: area[max(sorted(count), key=count.__getitem__)] for n, count in covers.items()}


def named(words: str, names: dict[int, str]) -> str:
    """The same sentence with "zone 22" said the way players say it."""
    return re.sub(r"[Zz]one (\d+)", lambda m: names.get(int(m[1]), m[0]), words)


def apart(points: list[tuple[float, float]]) -> list[str]:
    """Words that tell zones of one place apart, as they look on our map: x goes up the screen and y goes right."""
    if len(points) < 2:
        return [""] * len(points)
    up, right = (sum(p[i] for p in points) / len(points) for i in (0, 1))
    if len(points) == 2:
        (ax, ay), (bx, by) = points
        if abs(ax - bx) > abs(ay - by):
            return ["map top", "map bottom"] if ax > bx else ["map bottom", "map top"]
        return ["map right", "map left"] if ay > by else ["map left", "map right"]
    reach = max(dist(p, (up, right)) for p in points)
    words = ["middle" if dist(p, (up, right)) < reach / 3 else ROUND[round(degrees(atan2(p[1] - right, p[0] - up)) / 45) % 8]
             for p in points]
    if len(set(words)) == len(words):
        return words
    order = sorted(range(len(points)), key=lambda i: (-points[i][0], points[i][1]))
    return [str(order.index(i) + 1) for i in range(len(points))]
