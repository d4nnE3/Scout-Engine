"""Check the Dashboard, the Opponents pages and the economy timeline against the sheets and the raw feeds.

Results for every team are counted again from meta/games.csv. Side, winner, loadout and weapon holders of a few whole
matches come from the raw feeds, read by check_build.py. Neither uses the project's own reading or counting code.
Run after `c9hack build`: uv run python scripts/check_record.py [series ...]
"""

import csv
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from check_build import raw

from c9hack.analysis import record, tells
from c9hack.analysis.economy import timeline
from c9hack.analysis.filters import Filters
from c9hack.analysis.zones import load_zones
from c9hack.config import DERIVED, data_dir
from c9hack.pipeline.store import open_store

US = "3429"
SERIES = ("2972883", "2972936", "2972926", "2934525")  # three of Cloud9's, with overtime and long maps, and one with a replayed round
OWNER = {"matches": (4, 9), "maps": (10, 21), "attack": (121, 221), "defense": (111, 221), "lotus": (5, 7)}  # from the owner's plan


def sheet() -> tuple[dict, dict]:
    """(team -> match -> maps won and lost) and (team -> map -> won, played), from the sheet alone."""
    def rows(name: str) -> list[dict]:
        with open(data_dir() / name, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    ours = {s["series_id"] for s in rows("val/series.csv") if s["event"].startswith("Game Changers NA - ") and s["event"].endswith("2026")}
    matches, maps = defaultdict(lambda: defaultdict(Counter)), defaultdict(lambda: defaultdict(Counter))
    for g in rows("meta/games.csv"):
        if g["series_id"] in ours and g["session_valid"] == "True":
            for i in "12":
                won = g[f"team{i}_id"] == g["winner_team_id"]
                matches[g[f"team{i}_id"]][g["series_id"]][won] += 1
                maps[g[f"team{i}_id"]][g["map"].lower()][won] += 1
    return matches, maps


def check_results(db) -> list:
    wrong = []
    matches, maps = sheet()
    pages = {t["id"]: t for t in record.opponents(db)}
    if set(pages) != set(matches) - {US}:
        wrong.append(("teams listed", set(pages) ^ (set(matches) - {US})))
    for team, played in matches.items():
        want = {"played": len(played), "won": sum(c[True] > c[False] for c in played.values()), "lost": sum(c[True] < c[False] for c in played.values()),
                "maps_won": sum(c[True] for c in played.values()), "maps": sum(c.total() for c in played.values())}
        page = record.opponent(db, team)
        by_map = {m["map"]: (m["won"], m["played"]) for m in page["maps"]}
        for name, got, right in (
            ("record", page["record"], want), ("card", pages.get(team, page)["record"], want),
            ("maps", by_map, {m: (c[True], c.total()) for m, c in maps[team].items()}),
            ("history", {m["id"]: (m["maps_won"], m["maps_lost"]) for m in page["matches"]}, {s: (c[True], c[False]) for s, c in played.items()}),
        ):
            if got != right:
                wrong.append((team, name, got, right))
    home = record.dashboard(db)
    got = {"matches": (home["record"]["won"], home["record"]["played"]), "maps": (home["record"]["maps_won"], home["record"]["maps"]),
           **{s: (home["sides"][s]["rounds"], home["sides"][s]["of"]) for s in ("attack", "defense")},
           "lotus": next((m["won"], m["played"]) for m in home["maps"] if m["map"] == "lotus")}
    if got != OWNER:
        wrong.append(("dashboard", got, OWNER))
    print(f"{'ok  ' if not wrong else 'WRONG'} results of {len(matches)} teams equal meta/games.csv, and the dashboard equals the owner's totals")
    return wrong


def check_match(db, series: str, feed: dict) -> list:
    """Every round on one match page, and both teams' economy timelines on every map."""
    wrong, page = [], record.match(db, series)
    winners = {(g, n): (who, planted) for g, n, who, _, planted, *_ in feed["rounds"]}
    teams = {(g, n, t): (side, worth) for g, n, t, side, worth, *_ in feed["teams"]}
    lineup, guns = defaultdict(set), defaultdict(set)
    for g, n, team, player, _, agent, items in feed["players"]:
        lineup[g, team].add(player)
        for gun in {"operator", "odin"} & set(items.split()):
            guns[g, n, team, gun].add(player)
    game_of = dict(db.execute("SELECT map, game_id FROM games WHERE series_id = ?", [series]).fetchall())
    checked = 0
    for game in page["games"]:
        gid = game_of[game["map"]]
        numbers = sorted(n for g, n in winners if g == gid)
        for r in game["rounds"]:
            attack = next(t for (g, n, t), (side, _) in teams.items() if (g, n) == (gid, r["round"]) and side == "attacker")
            if (r["winner"], r["planted"], r["attack"]) != (*winners[gid, r["round"]], attack):
                wrong.append((series, game["map"], r))
        if [r["round"] for r in game["rounds"]] != numbers:
            wrong.append((series, game["map"], "rounds listed"))
        for team, side in game["teams"].items():
            for word, raw_side in (("attack", "attacker"), ("defense", "defender")):
                mine = [n for n in numbers if teams[gid, n, team][0] == raw_side]
                if (side[word]["rounds"], side[word]["of"]) != (sum(winners[gid, n][0] == team for n in mine), len(mine)):
                    wrong.append((series, game["map"], team, word, side[word]))
            if {p["id"] for p in side["players"]} != lineup[gid, team]:
                wrong.append((series, game["map"], team, "players"))
            [other] = set(game["teams"]) - {team}
            for gun in ("operator", "odin"):
                for r in timeline(db, series, game["map"], team, gun, Filters())["rounds"]:
                    n = r["round"]
                    got = r["side"], r["ours"]["total"], r["theirs"]["total"], r["won"], {x["id"] for x in r["holders"]}, {x["id"] for x in r["their_holders"]}
                    raw_side, worth = teams[gid, n, team]
                    right = {"attacker": "attack", "defender": "defense"}[raw_side], worth, teams[gid, n, other][1], winners[gid, n][0] == team, guns[gid, n, team, gun], guns[gid, n, other, gun]
                    checked += 1
                    if got != right or r["ours"]["each"] != round(worth / 5):
                        wrong.append((series, game["map"], team, gun, n, got, right))
    print(f"{'ok  ' if not wrong else 'WRONG'} match {series}: {len(page['games'])} maps, {checked} timeline rounds equal the raw feed")
    return wrong


def main() -> None:
    db = open_store(DERIVED / "matches.duckdb")
    tells.prepare(db, load_zones(db, DERIVED / "zones.json"))
    wrong = check_results(db)
    series = sys.argv[1:] or SERIES
    with ProcessPoolExecutor(4) as pool:
        for sid, feed in zip(series, pool.map(raw, series), strict=True):
            wrong += check_match(db, sid, feed)
    for line in wrong[:10]:
        print("    ", line)
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
