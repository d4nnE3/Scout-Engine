"""The files people edit: counters, AI notes, zone names, upcoming events and scores."""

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
WEAPONS = ("operator", "odin")
LONGEST_NOTE = 160  # characters in each part of an AI note
OUR_NAMES = ("Cloud9 GC", "Cloud9")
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


@cache
def notes() -> dict:
    """The AI notes that ship with the app, checked when read. They are general, so a number in one can only be a mistake."""
    if not (file := FOLDER / "notes.toml").is_file():
        raise ValueError(f"notes.toml is missing. Get it back from the project's own copy, and put it at {file}")
    found = tomllib.loads(file.read_text(encoding="utf-8"))
    if wrong := set(found) - {"ability", "when"}:
        raise ValueError(f"notes.toml: unknown word {sorted(wrong)[0]!r}")
    parts = [(f"notes.toml, {name}", text) for name, text in found.get("ability", {}).items()]
    if wrong := set(found.get("ability", {})) - set(GROUP_OF) - set(WEAPONS):
        raise ValueError(f"notes.toml: there is no ability called {sorted(wrong)[0]!r}")
    for number, rule in enumerate(found.get("when", []), 1):
        where = f"notes.toml, when {number}"
        if wrong := set(rule) - {"action", "group", "window", "side", "watch", "practise"}:
            raise ValueError(f"{where}: unknown word {sorted(wrong)[0]!r}")
        if missing := {"watch", "practise"} - set(rule):
            raise ValueError(f"{where}: it has no {sorted(missing)[0]}")
        parts += [(where, rule["watch"]), (where, rule["practise"])]
    for where, text in parts:
        if not isinstance(text, str) or not text.strip() or len(text) > LONGEST_NOTE:
            raise ValueError(f"{where}: write one or two sentences, up to {LONGEST_NOTE} characters")
        if any(c.isnumeric() for c in text):
            raise ValueError(f"{where}: a note may not hold a number, because it does not come from the data")
    return found


def note(action: str, window: str, side: str) -> dict[str, str]:
    """The AI note for an ability or weapon: what it does, what to watch for and what to practise. `side` is the side of the team that uses it."""
    facts = {"action": action, "group": GROUP_OF.get(action), "window": window, "side": side}
    about = notes()["ability"].get(action)
    for rule in notes()["when"]:
        if about and all(facts[name] in wanted for name, wanted in rule.items() if name in facts):
            return {"about": about, "watch": rule["watch"], "practise": rule["practise"]}
    raise LookupError(f"No AI note fits {action}, {window}, {side}. Add one to {FOLDER / 'notes.toml'}")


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


def _entries(file_name: str, word: str, needed: set[str], optional: set[str]) -> list[dict]:
    """The [[word]] blocks of a file people edit. A mistake is named by its place in the file, never skipped."""
    file = FOLDER / file_name
    if not file.is_file():
        raise ValueError(f"{file_name} is missing. Make an empty file at {file}")
    asked = tomllib.loads(file.read_text(encoding="utf-8"))
    found = asked.get(word, [])
    if set(asked) - {word} or not isinstance(found, list) or not all(isinstance(e, dict) for e in found):
        raise ValueError(f"{file_name}: start each {word} with a line that says [[{word}]], with two brackets on each side")
    for number, entry in enumerate(found, 1):
        where = f"{file_name}, {word} {number}"
        if wrong := set(entry) - needed - optional:
            raise ValueError(f"{where}: unknown word {sorted(wrong)[0]!r}")
        if missing := needed - set(entry):
            raise ValueError(f"{where}: it has no {sorted(missing)[0]}")
        if isinstance(entry["date"], datetime) or not isinstance(entry["date"], date):
            raise ValueError(f"{where}: write the date like 2027-01-31, without quotes")
        if wrong := next((k for k in ("event", "opponent", "team", "source") if not isinstance(entry.get(k, ""), str)), None):
            raise ValueError(f"{where}: write the {wrong} in quotes")
        if entry.get("team", OUR_NAMES[0]) not in OUR_NAMES:
            raise ValueError(f"{where}: the team must be {' or '.join(map(repr, OUR_NAMES))}")
        if not entry["source"].startswith(("https://", "http://")):
            raise ValueError(f"{where}: the source must be a link that starts with https://")
    return found


def events(today: date, team: str = OUR_NAMES[0]) -> tuple[list[dict], int]:
    """Upcoming events a person added for one Cloud9 team, soonest first, and how many are past. Read each time, so an edit shows after a reload."""
    found = [e for e in _entries("events.toml", "event", {"date", "event", "source"}, {"opponent", "team"}) if e.get("team", OUR_NAMES[0]) == team]
    coming = sorted((e for e in found if e["date"] >= today), key=lambda e: e["date"])
    return coming, len(found) - len(coming)


def results(team: str, newest: date | None) -> tuple[list[dict], int]:
    """Scores a person added for one Cloud9 team, newest first, and how many are from before our data ends.

    Those are left out so no match is shown twice. It is not a mistake: newer match data often catches up with a typed score.
    """
    found = _entries("results.toml", "result", {"date", "event", "opponent", "maps", "source"}, {"team"})
    for number, entry in enumerate(found, 1):
        where = f"results.toml, result {number}"
        if not entry["maps"] or not isinstance(entry["maps"], list) or not all(_is_score(m) for m in entry["maps"]):
            raise ValueError(f'{where}: write maps like [["haven", 13, 9], ["lotus", 7, 13]], our score first')
        if entry["date"] > date.today():
            raise ValueError(f"{where}: its date has not come yet. Put it in events.toml instead")
    mine = [e for e in found if e.get("team", OUR_NAMES[0]) == team]
    later = [e for e in mine if not newest or e["date"] > newest]
    return sorted(later, key=lambda e: e["date"], reverse=True), len(mine) - len(later)


def _is_score(entry: object) -> bool:
    return (isinstance(entry, list) and len(entry) == 3 and isinstance(entry[0], str) and bool(entry[0])
            and all(type(n) is int and n >= 0 for n in entry[1:]) and entry[1] != entry[2])
