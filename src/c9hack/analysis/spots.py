"""Count how many rounds a team used one ability from one square of the map.

Setup and live casts are separate spots: a habit has one time window.
"""

from collections import defaultdict
from dataclasses import dataclass
from statistics import quantiles

from c9hack.pipeline.match import Cast, Round

SQUARE_CM = 800  # 8 m. Shared zones replace these squares later.
ENOUGH_ROUNDS = 10  # below this, docs/METHODOLOGY.md calls the evidence thin
ENOUGH_TIMES = 5  # a tell needs at least this many rounds
WORTH_SHOWING = 3  # fewer rounds than this is not worth a card

Square = tuple[int, int]


@dataclass(frozen=True)
class Spot:
    ability: str
    agent: str
    square: Square
    phase: str  # setup or live
    casts: tuple[Cast, ...]
    eligible: tuple[int, ...]  # rounds where the agent was played

    @property
    def rounds(self) -> tuple[int, ...]:
        """Each round once, however many casts it had."""
        return tuple(sorted({c.round for c in self.casts}))


def square_of(x: float, y: float) -> Square:
    return int(x // SQUARE_CM), int(y // SQUARE_CM)


def side_rounds(rounds: list[Round], map_name: str, team_id: str, side: str) -> list[Round]:
    return [r for r in rounds if r.map == map_name and r.sides.get(team_id) == side]


def usable_casts(casts: list[Cast], map_name: str, team_id: str, side: str) -> list[Cast]:
    """This team's casts on this side, up to the moment the round was won, with a known position."""
    return [
        c
        for c in casts
        if (c.map, c.team_id, c.side) == (map_name, team_id, side)
        and c.phase != "after"
        and c.x is not None
    ]


def find_spots(casts: list[Cast], rounds: list[Round], team_id: str) -> list[Spot]:
    """Most repeated first. Ties go to the spot with fewer casts per round, then by name."""
    played: dict[str, list[int]] = defaultdict(list)
    for r in rounds:
        for agent in {p.agent for p in r.players.values() if p.team_id == team_id}:
            played[agent].append(r.number)
    groups: dict[tuple[str, str, Square, str], list[Cast]] = defaultdict(list)
    for c in casts:
        groups[c.ability, c.agent, square_of(c.x, c.y), c.phase].append(c)
    spots = [
        Spot(ability, agent, square, phase, tuple(group), tuple(sorted(played[agent])))
        for (ability, agent, square, phase), group in groups.items()
    ]
    return sorted(spots, key=lambda s: (-len(s.rounds), len(s.casts), s.ability, s.square, s.phase))


def rounds_with_neighbours(spot: Spot, spots: list[Spot]) -> tuple[int, ...]:
    """Rounds for the same ability and phase in this square or any square touching it.

    Fixed squares can cut one habit in two; this shows when that may have happened.
    """
    x, y = spot.square
    seen = {
        n
        for s in spots
        if (s.ability, s.agent, s.phase) == (spot.ability, spot.agent, spot.phase)
        and abs(s.square[0] - x) <= 1
        and abs(s.square[1] - y) <= 1
        for n in s.rounds
    }
    return tuple(sorted(seen))


def busiest_per_square(spots: list[Spot]) -> dict[Square, Spot]:
    best: dict[Square, Spot] = {}
    for spot in spots:  # already in order, so the first seen is the busiest
        best.setdefault(spot.square, spot)
    return best


def middle_half(seconds: list[float]) -> tuple[float, float]:
    """Where the middle half of casts fall; the full range when there are under four."""
    if len(seconds) < 4:
        return min(seconds), max(seconds)
    low, _, high = quantiles(seconds, n=4, method="inclusive")
    return low, high
