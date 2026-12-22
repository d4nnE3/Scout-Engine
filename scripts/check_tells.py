"""Work out every tell in the league again from the raw feeds, and compare with `c9hack.analysis`.

Uses the raw reader from check_build.py and plain Python, none of the project's queries. It shares two things with
the project: the zone shapes and the list of abilities that count. Also redraws the demo's zones without later matches.
Run after `c9hack build`: uv run python scripts/check_tells.py
"""

import csv
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from math import sqrt

import duckdb
from check_build import raw

from c9hack.analysis import tells
from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.league import SHOWN_TO_COACH, league, share
from c9hack.analysis.zones import Zones, load_zones, make, squares
from c9hack.config import DERIVED, data_dir
from c9hack.pipeline.store import TABLES, open_store

DEMO = ("52324", "haven", "2972883")
GUNS = {"operator", "odin"}


def sheet(name: str) -> list[dict]:
    with open(data_dir() / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def window(seconds: float) -> str:
    return "0-20s" if seconds < 20 else "20-40s" if seconds < 40 else "40s+"


def read_turns(used: set[str], zones: Zones) -> list[dict]:
    """One entry per team per round: which habits happened, and which could have."""
    starts = {r["series_id"]: r["scheduled_start"] for r in sheet("val/series.csv")}
    games = {r["game_id"]: (r["series_id"], r["map"].lower()) for r in sheet("meta/games.csv")
             if r["series_id"] in used and r["session_valid"] == "True"}
    turns = {}
    with ProcessPoolExecutor() as pool:
        for part in pool.map(raw, sorted(used)):
            for g, n, team, side, worth, *_ in part["teams"]:
                series, map_name = games[g]
                band = ("under 5k" if worth < 5000 else "5k to 10k" if worth < 10000
                        else "10k to 20k" if worth < 20000 else "over 20k")
                turns[g, n, team] = {"team": team, "side": side, "map": map_name, "series": series, "band": band,
                                     "start": starts[series], "did": set(), "could": {("team", band, "")}}
            team_of = {}
            for g, n, team, who, _, agent, items in part["players"]:
                t = turns[g, n, team]
                team_of[g, n, who] = team
                t["could"] |= {("map", agent, ""), ("player", agent, who)}
                for gun in GUNS & set(items.split()):
                    t["did"] |= {("team", t["band"], gun, 0, "start", ""), ("player", agent, gun, 0, "start", who)}
            for _, g, n, team, who, _, agent, ability, seconds, phase, x, y, _ in part["casts"]:
                if phase == "after" or ability not in GROUP_OF:
                    continue
                t, when = turns[g, n, team], "setup" if phase == "setup" else window(seconds)
                t["did"].add(("player", agent, ability, 0, when, who))
                if zone := zones[t["map"]].get((int(x // 150), int(y // 150))):
                    t["did"].add(("map", agent, ability, zone, when, ""))
            for g, n, who, gun, seconds, x, y in part["positions"]:
                if gun == "operator":
                    t, when = turns[g, n, team_of[g, n, who]], window(seconds)
                    t["could"].add(("map", f"operator {when}", ""))
                    if zone := zones[t["map"]].get((int(x // 150), int(y // 150))):
                        t["did"].add(("map", f"operator {when}", "operator", zone, when, ""))
    return list(turns.values())


def low_end(k: int, n: int) -> float:
    """Wilson interval, written as the smaller root of its quadratic."""
    z2 = 1.96**2
    a, b, c = n + z2, -(2 * k + z2), k * k / n
    return (-b - sqrt(b * b - 4 * a * c)) / (2 * a)


def result(early: tuple, base: tuple, late: tuple) -> str:
    if early[1] < 10:
        return "thin evidence"
    if late[1] < 10:
        return "not tested yet"
    now = Fraction(*late)
    return "held up" if now > Fraction(*base) and now >= Fraction(7, 10) * Fraction(*early) else "faded"


def expected(turns: list[dict], team: str, side: str, map_name: str | None, check: str | None = None) -> tuple:
    """The tells there should be with counts and verdicts, the same check on other teams, and the cut-off date."""
    here = [t for t in turns if t["side"] == side and map_name in (None, t["map"])]
    sizes = Counter((t["start"], t["series"]) for t in here if t["team"] == team)
    late, rounds = set(), 0
    for match in [m for m in sizes if m[1] == check] if check else sorted(sizes, reverse=True):
        late.add(match)
        rounds += sizes[match]
        if rounds >= 10:
            break
    cut = min(late)[0]
    did, could, teams, others_did, others_could = Counter(), Counter(), defaultdict(set), Counter(), Counter()
    matches = defaultdict(set)
    for t in here:
        ours, before = t["team"] == team, t["start"] < cut
        part = ("early" if before else "late" if (t["start"], t["series"]) in late else None) if ours else (
            "base" if before else "since")
        for group, seen, seen_since in ((t["did"], did, others_did), (t["could"], could, others_could)):
            for key in group:
                if (key[0] == "map") != (map_name is not None) or part is None:
                    continue
                if not ours:
                    key = (*key[:-1], "")
                if part == "since":
                    seen_since[t["team"], key] += 1
                else:
                    seen[part, key] += 1
                    if part == "early":
                        matches[key].add(t["series"])
                    if part == "base":
                        teams[key].add(t["team"])
    out, others = {}, Counter()
    for (part, key), k in did.items():
        needs, anyone = (key[0], key[1], key[-1]), (key[0], key[1], "")
        if part != "early" or k < 5 or could["base", anyone] < 20 or len(teams[anyone]) < 2:
            continue
        early = (k, could["early", needs])
        base = (did["base", (*key[:-1], "")], could["base", anyone])
        if low_end(*early) <= base[0] / base[1]:
            continue
        verdict = result(early, base, (did["late", key], could["late", needs]))
        out[key] = (*early, *base, did["late", key], could["late", needs], len(matches[key]), verdict)
        if verdict in ("held up", "faded"):
            for (other, what), n in others_could.items():
                if what == anyone and n >= 10:
                    others[result(early, base, (others_did[other, (*key[:-1], "")], n))] += 1
    return out, others, cut


def expected_list(turns: list[dict], team: str, side: str, map_name: str, check: str | None = None) -> list[tuple]:
    """The five a coach should see: strongest first, each ability once, and only agents a player uses here."""
    here, _, cut = expected(turns, team, side, map_name, check)
    anywhere, _, _ = expected(turns, team, side, None, check)
    known = {(k[2], k[1]) for t in turns if (t["team"], t["map"]) == (team, map_name) and
             t["start"] < cut for k in t["could"] if k[0] == "player"}
    rows = [(low_end(*c[:2]) - c[2] / c[3], c[0], key, c) for key, c in {**here, **anywhere}.items()
            if key[0] != "player" or not known or (key[-1], key[1]) in known]
    rows.sort(key=lambda r: (-round(r[0], 9), -r[1], str(tells.Habit(*r[2]))))
    out = {}
    for _, _, key, counts in rows:
        out.setdefault(key[2], (key, counts))
    return list(out.values())[:5]


def share_turns(turns: list[dict]) -> None:
    """Give each worker process the turns once, instead of with every question."""
    global TURNS
    TURNS = turns


def list_for(choice: tuple) -> list[tuple]:
    return expected_list(TURNS, *choice)


def as_plain(t: tells.Tell) -> tuple[tuple, tuple]:
    h = t.habit
    return (h.kind, h.needs, h.action, h.zone, h.window, h.who), (
        t.rounds, t.eligible, t.base_rounds, t.base_eligible, t.late_rounds, t.late_eligible, t.matches, t.verdict)


def without_later_zones(side: str) -> list[tells.Tell]:
    """The demo list if zones had been drawn before the checked match was played."""
    team, map_name, match = DEMO
    with duckdb.connect() as db:
        db.execute(f"ATTACH '{DERIVED / 'matches.duckdb'}' AS full_db (READ_ONLY)")
        for name in TABLES:
            db.execute(f"CREATE TABLE {name} AS SELECT * FROM full_db.{name}")
        cut = db.execute("SELECT scheduled_start FROM matches WHERE series_id = ?", [match]).fetchone()[0]
        tells.prepare(db, {m: make(*parts) for m, parts in squares(db, cut).items()})
        return tells.prep(db, team, side, map_name, match)


def main() -> None:
    db = open_store(DERIVED / "matches.duckdb")
    zones = load_zones(db, DERIVED / "zones.json")
    tells.prepare(db, zones)
    turns = read_turns({s for (s,) in db.execute("SELECT series_id FROM matches WHERE used").fetchall()}, zones)
    scopes = {(t["team"], t["side"], m) for t in turns for m in (t["map"], None)}
    wrong, verdicts, others = [], defaultdict(Counter), Counter()
    for team, side, map_name in sorted(scopes, key=str):
        ours = dict(as_plain(t) for t in tells.find(db, tells.split(db, team, side, map_name)))
        theirs, checked, _ = expected(turns, team, side, map_name)
        if ours != theirs:
            wrong.append((team, side, map_name, len(ours), len(theirs)))
        others += checked
        for key, counts in theirs.items():
            verdicts[key[0]][counts[-1]] += 1
    found = sum(c.total() for c in verdicts.values())
    print(f"{'BAD ' if wrong else 'ok  '} {found} tells in {len(scopes)} team, side and map choices, from the raw feeds")
    print(*wrong[:5], sep="\n", end="\n" if wrong else "")
    records = {k: r for k, r in league(db).items() if k != SHOWN_TO_COACH}
    same = {k: +r.all for k, r in records.items()} == dict(verdicts) and sum(
        (r.others for r in records.values()), Counter()) == others
    print(f"{'ok  ' if same else 'BAD '} league table: verdicts by kind, and the same check on other teams")
    played = {(t["team"], t["side"], t["map"], t["series"]) for t in turns}
    choices = sorted(played) + sorted({(*p[:3], None) for p in played})
    lists, wrong_lists = Counter(), []
    with ProcessPoolExecutor(initializer=share_turns, initargs=(turns,)) as pool:
        for choice, should in zip(choices, pool.map(list_for, choices, chunksize=20), strict=True):
            shown = [as_plain(t) for t in tells.prep(db, *choice)]
            if shown != should:
                wrong_lists.append(choice)
            if choice[3] is None:
                lists.update(counts[-1] for _, counts in shown)
    print(f"{'BAD ' if wrong_lists else 'ok  '} {len(choices)} coach's lists, now and as they were before each match")
    print(*wrong_lists[:5], sep="\n", end="\n" if wrong_lists else "")
    print(f"     held up in today's lists: {share(lists)}")
    for side in ("defender", "attacker"):
        now = tells.prep(db, DEMO[0], side, DEMO[1], DEMO[2])
        redrawn = without_later_zones(side)
        kept = [(t.habit.action, t.habit.window, t.verdict) for t in now] == [
            (t.habit.action, t.habit.window, t.verdict) for t in redrawn]
        same &= kept
        print(f"{'ok  ' if kept else 'BAD '} demo {side}: same habits and verdicts with zones drawn without later matches")
        for a, b in zip(now, redrawn):
            print(f"       {a.habit.action} {a.habit.window}: {a.rounds}/{a.eligible}, redrawn {b.rounds}/{b.eligible}")
    sys.exit(bool(wrong or wrong_lists) or not same)


if __name__ == "__main__":
    main()
