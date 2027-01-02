"""The files people edit: counters and zone names."""

import tomllib
from functools import cache
from pathlib import Path
from string import Formatter

from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.tells import Habit
from c9hack.analysis.zones import CELL_CM, Zones

ASKS = {"action", "group", "window", "kind", "side"}
PLANS = ("safe", "risky")
WORDS = {"ability", "zone", "player", "when"}
OUR_NAMES = ("Cloud9 GC", "Cloud9")
FOLDER = Path(__file__).parents[1] / "library"


@cache
def rules() -> list[dict]:
    """Checked when read, so a typing mistake is named instead of breaking a screen later."""
    found = tomllib.loads((FOLDER / "counters.toml").read_text(encoding="utf-8")).get("rule", [])
    for number, rule in enumerate(found, 1):
        if wrong := set(rule) - ASKS - set(PLANS):
            raise ValueError(f"counters.toml, rule {number}: unknown word {sorted(wrong)[0]!r}")
        if missing := [plan for plan in PLANS if plan not in rule]:
            raise ValueError(f"counters.toml, rule {number}: it has no {missing[0]} plan")
        if wrong := {name for plan in PLANS for _, name, _, _ in Formatter().parse(rule[plan]) if name is not None} - WORDS:
            raise ValueError(f"counters.toml, rule {number}: unknown word in braces {sorted(wrong)[0]!r}")
    return found


def counter(habit: Habit, side: str, words: dict[str, str]) -> dict[str, str]:
    """A safe and a risky plan from the first rule that fits this habit, with its words filled in. `side` is the side of the team that has it."""
    facts = {"action": habit.action, "group": GROUP_OF.get(habit.action), "window": habit.window, "kind": habit.kind,
             "side": side}
    for rule in rules():
        if all(facts[name] in wanted for name, wanted in rule.items() if name not in PLANS):
            return {plan: rule[plan].format(**words) for plan in PLANS}
    raise LookupError(f"No counter fits {habit}. Add a rule to {FOLDER / 'counters.toml'}")


def in_words(plans: dict[str, str]) -> str:
    """Both plans in one text, for the report."""
    return f"Safe: {plans['safe']} Risky: {plans['risky']}"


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
