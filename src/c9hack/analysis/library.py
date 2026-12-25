"""The files people edit: counters, zone names and upcoming events."""

import tomllib
from datetime import date, datetime
from functools import cache
from pathlib import Path
from string import Formatter

from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.tells import Habit
from c9hack.analysis.zones import CELL_CM, Zones

ASKS = {"action", "group", "window", "kind", "side"}
WORDS = {"ability", "zone", "player", "when"}
EVENT = {"date", "event", "opponent", "source"}
FOLDER = Path(__file__).parents[1] / "library"


@cache
def rules() -> list[dict]:
    """Checked when read, so a typing mistake is named instead of breaking a screen later."""
    found = tomllib.loads((FOLDER / "counters.toml").read_text(encoding="utf-8")).get("rule", [])
    for number, rule in enumerate(found, 1):
        if wrong := set(rule) - ASKS - {"text"}:
            raise ValueError(f"counters.toml, rule {number}: unknown word {sorted(wrong)[0]!r}")
        if "text" not in rule:
            raise ValueError(f"counters.toml, rule {number}: it has no text")
        if wrong := {name for _, name, _, _ in Formatter().parse(rule["text"]) if name is not None} - WORDS:
            raise ValueError(f"counters.toml, rule {number}: unknown word in braces {sorted(wrong)[0]!r}")
    return found


def counter(habit: Habit, side: str, words: dict[str, str]) -> str:
    """The first rule that fits this habit, with its words filled in. `side` is the side of the team that has it."""
    facts = {"action": habit.action, "group": GROUP_OF.get(habit.action), "window": habit.window, "kind": habit.kind,
             "side": side}
    for rule in rules():
        if all(facts[name] in wanted for name, wanted in rule.items() if name != "text"):
            return rule["text"].format(**words)
    raise LookupError(f"No counter fits {habit}. Add a rule to {FOLDER / 'counters.toml'}")


def zone_names(zones: Zones) -> dict[str, dict[int, str]]:
    """Names a person gave, by map and zone number."""
    named = tomllib.loads((FOLDER / "zone_names.toml").read_text(encoding="utf-8"))
    out: dict[str, dict[int, str]] = {}
    for map_name, places in named.items():
        for place in places:
            if missing := {"name", "x", "y"} - set(place):
                raise ValueError(f"zone_names.toml: a place on {map_name} has no {sorted(missing)[0]}")
            cell = int(place["x"] // CELL_CM), int(place["y"] // CELL_CM)
            number = zones.get(map_name, {}).get(cell)
            if number is None:
                raise ValueError(f"zone_names.toml: {place['name']!r} is not inside any zone on {map_name}")
            out.setdefault(map_name, {})[number] = place["name"]
    return out


def events(today: date) -> tuple[list[dict], int]:
    """Upcoming events a person added, soonest first, and how many are past. Read each time, so an edit shows after a reload."""
    file = FOLDER / "events.toml"
    if not file.is_file():
        raise ValueError(f"events.toml is missing. Make an empty file at {file}")
    asked = tomllib.loads(file.read_text(encoding="utf-8"))
    found = asked.get("event", [])
    if set(asked) - {"event"} or not isinstance(found, list) or not all(isinstance(e, dict) for e in found):
        raise ValueError("events.toml: start each event with a line that says [[event]], with two brackets on each side")
    for number, event in enumerate(found, 1):
        if wrong := set(event) - EVENT:
            raise ValueError(f"events.toml, event {number}: unknown word {sorted(wrong)[0]!r}")
        if missing := EVENT - {"opponent"} - set(event):
            raise ValueError(f"events.toml, event {number}: it has no {sorted(missing)[0]}")
        if isinstance(event["date"], datetime) or not isinstance(event["date"], date):
            raise ValueError(f"events.toml, event {number}: write the date like 2027-01-31, without quotes")
        if wrong := next((k for k in ("event", "opponent", "source") if not isinstance(event.get(k, ""), str)), None):
            raise ValueError(f"events.toml, event {number}: write the {wrong} in quotes")
        if not event["source"].startswith(("https://", "http://")):
            raise ValueError(f"events.toml, event {number}: the source must be a link that starts with https://")
    coming = sorted((e for e in found if e["date"] >= today), key=lambda e: e["date"])
    return coming, len(found) - len(coming)
