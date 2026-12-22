"""Reproduce the data-sheet study and write docs/DATA_STUDY.md (totals only, no copied rows)."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from c9hack.pipeline.sheets import (
    Row,
    composition,
    game_key,
    games_in_event,
    lineups,
    read_sheet,
    valid_games,
)


@dataclass(frozen=True)
class Finding:
    group: str
    label: str
    expected: object  # what docs/BUILD_PROMPT.md Part 1 says
    found: object

    @property
    def matches(self) -> bool:
        return self.expected == self.found


def team_map_counts(games: list[Row]) -> Counter[tuple[str, str]]:
    """How many maps of data each team has on each map."""
    return Counter((g[f"team{i}_id"], g["map"]) for g in games for i in (1, 2))


def common_comp_shares(games: list[Row], rosters: list[Row], at_least: int = 3) -> list[float]:
    """For team-map pairs played often enough: share of games with the most common five agents."""
    maps = {game_key(g): g["map"] for g in games}
    comps: dict[tuple[str, str], Counter[frozenset[str]]] = defaultdict(Counter)
    for (key, team), lineup in lineups(rosters).items():
        if key in maps:
            comps[team, maps[key]][composition(lineup)] += 1
    return [max(c.values()) / c.total() for c in comps.values() if c.total() >= at_least]


def teams_using_more_than_five(games: list[Row], rosters: list[Row]) -> int:
    keys = {game_key(g) for g in games}
    players: dict[str, set[str]] = defaultdict(set)
    for (key, team), lineup in lineups(rosters).items():
        if key in keys:
            players[team] |= {row["player_id"] for row in lineup}
    return sum(len(p) > 5 for p in players.values())


def run_study(data: Path) -> list[Finding]:
    series = read_sheet(data, "val/series.csv")
    games = read_sheet(data, "meta/games.csv")
    rosters = read_sheet(data, "meta/rosters.csv")
    teams = read_sheet(data, "meta/teams.csv")
    players = read_sheet(data, "meta/players.csv")

    active = lineups(rosters)
    names = Counter(t["name"] for t in teams)
    na = valid_games(games_in_event(games, series, "Game Changers NA", "2026"))
    pairs = team_map_counts(na)
    vct_last = max(s["scheduled_start"] for s in series if s["event"].startswith("VCT Americas"))

    sheets, gc = "All VALORANT sheets", "Game Changers NA 2026, valid maps"
    return [
        Finding(sheets, "Matches", 857, len(series)),
        Finding(
            sheets,
            "Matches with no ability supplement",
            "2855902",
            ", ".join(s["series_id"] for s in series if not s["ability_supplement"]),
        ),
        Finding(sheets, "Maps", 2081, len(games)),
        Finding(sheets, "Maps marked invalid", 98, len(games) - len(valid_games(games))),
        Finding(sheets, "Maps with no winner", 3, sum(not g["winner_team_id"] for g in games)),
        Finding(
            sheets,
            "Active players per team per map",
            "always 5",
            "always 5"
            if len(active) == 2 * len(games) and all(len(x) == 5 for x in active.values())
            else "varies",
        ),
        Finding(
            sheets,
            "Substitute (inactive) rows",
            68,
            sum(r["participation_status"] == "inactive" for r in rosters),
        ),
        Finding(
            sheets,
            "Names shared by two teams",
            "Shopify Rebellion Gold",
            ", ".join(name for name, n in names.items() if n > 1),
        ),
        Finding(sheets, "Players", 820, len(players)),
        Finding(sheets, "Agents", 29, len(read_sheet(data, "meta/characters.csv"))),
        Finding(sheets, "Tournament stages", 63, len(read_sheet(data, "meta/tournaments.csv"))),
        Finding(sheets, "Last VCT Americas match", "2025-08", vct_last[:7]),
        Finding(gc, "Maps", 176, len(na)),
        Finding(gc, "Matches", 76, len({g["series_id"] for g in na})),
        Finding(gc, "Teams", 25, len({team for team, _ in pairs})),
        Finding(gc, "Team-and-map pairs", 145, len(pairs)),
        Finding(gc, "Median maps of data per pair", 2, median(pairs.values())),
        Finding(gc, "Pairs with 3 or more maps", 50, sum(n >= 3 for n in pairs.values())),
        Finding(gc, "Pairs with 5 or more maps", 17, sum(n >= 5 for n in pairs.values())),
        Finding(
            gc,
            "Most common five agents, median share (pairs with 3+ maps)",
            "67%",
            f"{median(common_comp_shares(na, rosters)):.0%}",
        ),
        Finding(
            gc, "Teams that used more than five players", 12, teams_using_more_than_five(na, rosters)
        ),
        Finding(gc, "FlyQuest Red maps on Haven", 7, pairs["52324", "haven"]),
        Finding(gc, "Cloud9 GC maps on Lotus", 7, pairs["3429", "lotus"]),
    ]


def to_markdown(findings: list[Finding]) -> str:
    lines = [
        "# Data study",
        "",
        "Written by `uv run c9hack study` from the VALORANT rows of `val/series.csv` and `meta/*.csv`.",
        "Totals only; no rows are copied from the sheets.",
        "",
    ]
    differ = [f for f in findings if not f.matches]
    lines.append(
        f"**{len(findings) - len(differ)} of {len(findings)} findings match** Part 1 of the build prompt."
    )
    for group in dict.fromkeys(f.group for f in findings):
        lines += ["", f"## {group}", "", "| Finding | Expected | Found | |", "|---|---|---|---|"]
        lines += [
            f"| {f.label} | {f.expected} | {f.found} | {'match' if f.matches else '**differs**'} |"
            for f in findings
            if f.group == group
        ]
    lines += ["", NOTES]
    return "\n".join(lines)


NOTES = """\
## What this means for the tell engine

- `side` in `games.csv` and `rosters.csv` is where a team finished. Side comes from the feed, per round.
- The median team-and-map pair has only 2 maps, so team and player tells must carry thin maps.
- Compositions use `active` players only. Maps marked invalid are dropped before any count.

## Found while reading the feeds

- **Rolled-back events.** An undo such as `player-!used-ability` has the same `correlationId` as the event
  it cancels. 7 of the 82 Game Changers NA 2026 matches (valid or not) contain some.
- **Rounds nobody won.** Some older matches hold rounds that went live and were voided. They are named and
  left out, so scores match `games.csv`.
- **Stray positions.** Some feeds place a few players 3.6 or more map widths outside the bounds. These are
  ignored when drawing. The bounds are not exact either: real play on Summit goes 0.2 widths past them.
- **Poor position data.** When a cast has no movement sample within half a second, GRID's own position is used.
- **Long setup times.** Setup casts are timed back from the round going live, so timeouts stretch them.
"""
