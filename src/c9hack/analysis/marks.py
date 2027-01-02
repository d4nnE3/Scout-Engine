"""The coach's own call on a habit: plan for it, skip it, or only a note. It changes what leads, and never a count or what the app says about the habit.

A mark belongs to a league, team, side and map, and to the habit itself, not to its number in the list. Zones are drawn and numbered again when matches are
added, so a mark keeps a point inside its zone and the zone is looked up from that. One whose habit is not listed now is kept, and shows again if it returns.
"""

from math import dist

from c9hack.analysis.screen import plan_first
from c9hack.analysis.zones import CELL_CM, Cell

CALLS = ("", "plan", "skip")
HABIT = ("kind", "needs", "action", "window", "who")  # with the zone, what makes a habit (`tells.Habit`)
WHERE = ("league", "team", "side", "map")
LONGEST_NOTE, LONGEST_WORD, MOST = 200, 64, 2000
NOWHERE = -1  # a point that is in no zone now. Not 0, which means a habit without a place


class Refused(Exception):
    """A mark that cannot be kept, in words for the page. It never repeats what was typed."""


def point_in(cells: dict[Cell, int], zone: int) -> list[int]:
    """The middle of the square nearest the middle of a zone. It is always inside, whatever the zone's shape."""
    mine = [c for c, z in cells.items() if z == zone]
    middle = [sum(c[i] for c in mine) / len(mine) for i in (0, 1)]
    return [round((n + 0.5) * CELL_CM) for n in min(mine, key=lambda c: (dist(c, middle), c))]


def zone_of(cells: dict[Cell, int], at: list[int] | None) -> int:
    return cells.get((at[0] // CELL_CM, at[1] // CELL_CM), NOWHERE) if at else 0


def made(said: object, cells: dict[Cell, int]) -> dict:
    """The mark a page sent, checked. `cells` is the map as it is cut now."""
    habit = said.get("habit") if isinstance(said, dict) else None
    words = [*(said.get(k) for k in WHERE), *(habit.get(k) for k in HABIT)] if isinstance(habit, dict) else [None]
    if not all(isinstance(w, str) and len(w) <= LONGEST_WORD and (not w or w.isprintable()) for w in words):
        raise Refused("This habit could not be read. Reload the page and try again.")
    zone, call, note = habit.get("zone"), said.get("call"), said.get("note")
    if type(zone) is not int or (zone and zone not in cells.values()) or call not in CALLS or not isinstance(note, str):
        raise Refused("This habit could not be read. Reload the page and try again.")
    note = " ".join(note.split())
    if len(note) > LONGEST_NOTE or not note.isprintable():
        raise Refused(f"Keep the note to {LONGEST_NOTE} plain letters.")
    return {**{k: said[k] for k in WHERE}, **{k: habit[k] for k in HABIT}, "at": point_in(cells, zone) if zone else None, "call": call, "note": note}


def key(mark: dict, cells: dict[Cell, int]) -> tuple:
    return *(mark.get(k) for k in (*WHERE, *HABIT)), zone_of(cells, mark.get("at"))


def put(marks: list[dict], new: dict, cells: dict[Cell, int]) -> list[dict]:
    """The marks with this one in place of any earlier one on the same habit. One that says nothing is taken out."""
    left = [m for m in marks if any(m.get(k) != new[k] for k in WHERE) or key(m, cells) != key(new, cells)]
    if len(left) >= MOST:
        raise Refused("That is as many marks as the app can keep. Delete some first.")
    return [*left, new] if new["call"] or new["note"] else left


def here(marks: list[dict], league: str, team: str, side: str, map_name: str) -> list[dict]:
    return [m for m in marks if tuple(m.get(k) for k in WHERE) == (league, team, side, map_name)]


def lay_on(tells: list[dict], marks: list[dict], cells: dict[Cell, int]) -> list[dict]:
    """The same habits in the same order, each with the coach's mark on it. `first` is what leads: every habit the coach plans for, or else
    the app's own choice among those not skipped."""
    mine = {key(m, cells)[len(WHERE):]: {"call": m.get("call", ""), "note": m.get("note", "")} for m in marks}
    tells = [t | {"mark": mine.get((*(t["key"][k] for k in HABIT), t["zone"] or 0))} for t in tells]
    lead = [t for t in tells if called(t) == "plan"] or [plan_first([t for t in tells if called(t) != "skip"])]
    return [t | {"first": any(t is x for x in lead)} for t in tells]


def called(tell: dict) -> str:
    return (tell.get("mark") or {}).get("call", "")


def leading(tells: list[dict]) -> list[dict]:
    """What leads, then the rest. Skipped ones are left out."""
    return sorted((t for t in tells if called(t) != "skip"), key=lambda t: (not t["first"], t["number"]))
