"""Score buy levels again with plain lists, and work out the other leagues' vote for NA 2026 again.

Buy levels are the one thing NA 2026 may show because of other leagues: docs/METHODOLOGY.md says why. This shares no counting code with the app.
It checks who wins, in every league and part of the round. Run after `c9hack build --all`: uv run python scripts/check_buys.py
"""

import json
import sys
from collections import defaultdict

import duckdb
from check_build import folder_of

from c9hack.analysis.board_test import BUYS_BY_VOTE
from c9hack.pipeline.leagues import LEAGUES

FLIP = {"attacker": "defender", "defender": "attacker"}
STARTS = {"setup": 0, "0-20s": 0, "20-40s": 20, "40s+": 40}
STRENGTHS = (0, 5, 10, 20, 40, 80, 160, 320)
SEEN_BEFORE = "gc-na-2026"


def read(league: str) -> tuple[dict[str, list[dict]], object, object]:
    """Every round by map, with each side's team and buy level, and the two dates that split the matches."""
    db = duckdb.connect(str(folder_of(league) / "matches.duckdb"), read_only=True)
    rounds, games, maps = {}, defaultdict(list), defaultdict(list)
    for series, game, n, winner, ended, name, at in db.execute(
        "SELECT series_id, game_id, round, winner, ended, map, scheduled_start FROM rounds JOIN games USING (series_id, game_id) JOIN matches USING (series_id)").fetchall():
        rounds[game, n] = {"series": series, "n": n, "winner": winner, "ended": ended, "map": name, "at": at, "sides": {}}
        games[game].append(rounds[game, n])
        maps[name].append(rounds[game, n])
    for game, n, team, side, loadout in db.execute("SELECT game_id, round, team_id, side, loadout FROM round_teams").fetchall():
        rounds[game, n]["sides"][side] = team, loadout / 5
    for played in games.values():
        played.sort(key=lambda r: r["n"])
        began = played[0]["sides"]["attacker"][0]
        half = next((r for r in played if r["sides"]["attacker"][0] != began), None)
        for r in played:
            pistol = r is played[0] or r is half
            r["buys"] = {side: "pistol" if pistol else "full" if each >= 3900 else "half" if each >= 2600 else "eco" if each >= 1500 else "save" for side, (_, each) in r["sides"].items()}
    days = sorted({r["series"]: r["at"] for r in rounds.values()}.values())
    return maps, days[len(days) * 6 // 10], days[len(days) * 8 // 10]


def guesses(maps: dict, cut: object, end: object = None) -> dict[str, list[tuple]]:
    """For each scored board: wins and rounds like it, the normal rate, and whether we won."""
    out = defaultdict(list)
    for played in maps.values():
        older, known = [r for r in played if r["at"] < cut], {}

        def like(side: str, team: str, part: str, theirs: str | None, ours: str | None, older: list = older) -> tuple:
            won = lambda r: r["winner"] == r["sides"][FLIP[side]][0]  # noqa: E731
            pool = [r for r in older if not STARTS[part] or r["ended"] > STARTS[part]]
            for a, b in dict.fromkeys([(theirs, ours), (theirs, None), (None, None)]):  # our buy was placed last, so it goes first
                league = [r for r in pool if a in (None, r["buys"][side]) and b in (None, r["buys"][FLIP[side]])]
                own = [r for r in league if r["sides"][side][0] == team]
                some = own if len(own) >= 20 else league
                if len(some) >= 20:
                    break
            return sum(map(won, some)), len(some), sum(map(won, pool)), len(pool)

        for r in played:
            if r["at"] < cut or (end and r["at"] >= end):
                continue
            for side, us in FLIP.items():
                theirs, ours = r["buys"][side], r["buys"][us]
                for part, start in STARTS.items():
                    if start and r["ended"] <= start:
                        continue
                    for board in ((theirs, None), (None, ours), (theirs, ours)):
                        key = side, r["sides"][side][0], part, *board
                        if key not in known:
                            known[key] = like(*key)
                        k, n, all_k, all_n = known[key]
                        if all_n:
                            out[part].append((k, n, all_k / all_n, r["winner"] == r["sides"][us][0]))
    return out


def brier(rows: list[tuple], strength: int) -> float:
    pulled = [((k + strength * normal) / (n + strength) if n + strength else normal, won) for k, n, normal, won in rows]
    return sum((p - won) ** 2 for p, won in pulled) / len(rows)


def main() -> None:
    wrong, passed, worse, checked = [], defaultdict(set), set(), 0
    for league in (x.id for x in LEAGUES):
        file = folder_of(league) / "board-test.json"
        if not file.is_file():
            sys.exit(f"{league} has not been read, so the vote cannot be counted. Run: uv run c9hack build --all")
        found = json.loads(file.read_text())["buys"]
        maps, tune, test = read(league)
        chosen = [row for rows in guesses(maps, tune, test).values() for row in rows]
        strength = min(STRENGTHS, key=lambda m: (brier(chosen, m), -m))
        for part, rows in guesses(maps, test).items():
            app = found["events"]["win"][part]
            got, want = (app["board"], app["normal"], app["boards"], found["strength"]["win"]), (round(brier(rows, strength), 4), round(brier(rows, 10**12), 4), len(rows), strength)
            checked += 1
            if got != want:
                wrong.append((league, part, "app", got, "recount", want))
        for event, parts in found["events"].items():
            for part, x in parts.items():
                if league != SEEN_BEFORE:
                    passed[event, part] |= {league} if x["helped"] else set()
                    worse |= {(event, part)} if x["low"] > 0 else set()
    vote = {(e, p) for (e, p), leagues in passed.items() if len(leagues) >= 4 and (e, p) not in worse}
    said = {(e, p) for e, parts in BUYS_BY_VOTE[SEEN_BEFORE].items() for p in parts}
    print(f"{'WRONG' if wrong else 'ok   '} {checked} scores for who wins, counted again from the databases")
    print(f"{'ok   ' if vote == said else 'WRONG'} the vote for {SEEN_BEFORE}: {', '.join(f'{e} {p} ({len(passed[e, p])} of 7)' for e, p in sorted(vote))}")
    for line in wrong[:6]:
        print("    ", line)
    sys.exit(bool(wrong) or vote != said)


if __name__ == "__main__":
    main()
