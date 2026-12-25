"""Recount the coaching report's own totals, and check its advice and AI notes, for every team, map and side.

The totals are counted here with plain loops, not the report's query. The habits in it are Prep's, which check_tells.py checks.
Run: uv run python scripts/check_report.py [league]
"""

import re
import sys
import tomllib
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import duckdb

from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.library import FOLDER, OUR_NAMES
from c9hack.analysis.report import check as rules
from c9hack.analysis.report import write
from c9hack.config import DERIVED
from c9hack.pipeline.leagues import BY_ID
from c9hack.server import Answers, Problem

PARTS = 6
SIDE = {"attacker": "attack", "defender": "defense"}


def recount(db: duckdb.DuckDBPyConnection) -> tuple[dict, dict]:
    """(map, side) -> team -> rounds, wins, rounds with a kill, first kills, rounds with an Operator. Then Operators in each team's newest matches."""
    maps = dict(db.execute("SELECT game_id, map FROM games").fetchall())
    when = {g: (at, s) for g, s, at in db.execute("SELECT game_id, series_id, scheduled_start FROM games JOIN matches USING (series_id)").fetchall()}
    by_match: dict = defaultdict(lambda: defaultdict(Counter))
    winner = {(g, r): w for g, r, w in db.execute("SELECT game_id, round, winner FROM rounds").fetchall()}
    first: dict = {}
    # When two kills share a time, the feed's order decides. check_kills.py proves that flag against the feed, so it is used for ties only.
    for game, number, seconds, flag, killer in db.execute("SELECT game_id, round, seconds, first, killer_team FROM kills").fetchall():
        first[game, number] = min(first.get((game, number), (1e9, True, "")), (seconds, not flag, killer))
    held = {(g, r, t) for g, r, t, w in db.execute("SELECT game_id, round, team_id, weapon FROM holds").fetchall() if w == "operator"}
    out: dict = defaultdict(lambda: defaultdict(Counter))
    for game, number, team, side in db.execute("SELECT game_id, round, team_id, side FROM round_teams").fetchall():
        count, key = out[maps[game], SIDE[side]][team], (game, number)
        count.update(rounds=1, won=winner[key] == team, fought=key in first, first=key in first and first[key][2] == team, operator=(*key, team) in held)
        by_match[team, maps[game], SIDE[side]][when[game]].update(rounds=1, operator=(*key, team) in held)
    newest = {}
    for choice, matches in by_match.items():  # the newest match, and older ones until there are 10 rounds
        lately = Counter()
        for at in sorted(matches, reverse=True):
            if lately["rounds"] < 10:
                lately.update(matches[at])
        if 10 <= lately["rounds"] < sum(m["rounds"] for m in matches.values()):
            newest[choice] = lately["operator"], lately["rounds"]
    return out, newest


def notes_wrong(habits: list[dict], shown: list[dict], side: str, book: dict) -> list:
    """An AI note must be written for the side the team is on and for that part of the round, and a habit that faded gets none."""
    out = []
    for t in habits:
        if (t["note"] is None) != (t["verdict"] == "faded"):
            out.append(("a note is missing, or given for a faded habit", t["claim"]))
        if t["note"]:
            action = next(a for a in book["ability"] if a.replace("-", "").replace("/", "") == re.sub(r"[ /-]", "", t["action"].lower()))
            rule = next(r for r in book["when"] if r["watch"] == t["note"]["watch"])
            fits = side in rule["side"] and t["window"] in rule.get("window", [t["window"]]) and (action in rule.get("action", ()) or GROUP_OF.get(action) in rule.get("group", ()))
            if not fits or t["note"]["about"] != book["ability"][action] or t["note"]["practise"] != rule["practise"]:
                out.append(("a note for another side, time or ability", t["claim"], t["note"]))
    held = {(t["note"]["about"], t["note"]["watch"]) for t in [t for t in habits if t["verdict"] == "held up"][:3]}
    same = len(shown) == len(held) and {(n["about"], n["watch"]) for n in shown} == held
    return out + ([] if same else [("the report shows other notes than Prep, or one twice", held)])


def check(league: str, part: int) -> tuple[list, int, int]:
    app = Answers(league=BY_ID[league])
    db, wrong, noted, checked = app.ready(), [], 0, 0
    book = tomllib.loads((FOLDER / "notes.toml").read_text(encoding="utf-8"))
    counts, newest = recount(db)
    named = {n for (n,) in db.execute("SELECT DISTINCT player FROM round_players UNION SELECT DISTINCT name FROM teams").fetchall()}
    said = " ".join([*book["ability"].values(), *(r[k] for r in book["when"] for k in ("watch", "practise"))])
    # A player may be called "angle", or Viper like the agent. Finding a word like that proves nothing.
    wrong += [("a team or player is named in an AI note", n) for n in named if not (n.islower() and n.isalpha()) and n not in ("Viper", "Fire") and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", said)]
    ours = {t for (t,) in db.execute("SELECT DISTINCT team_id FROM teams WHERE name IN (?, ?)", list(OUR_NAMES)).fetchall()}
    choices = sorted((team, map_name, side) for (map_name, side), teams in counts.items() for team in teams)
    for team, map_name, side in choices[part::PARTS]:
        where = (team, map_name, side)
        try:
            asked = {"team": team, "map": map_name, "side": side}
            prep, facts, names = app.brief(asked)
            wrong += [(*where, *w) for w in notes_wrong(prep["tells"], app.report(asked)["notes"], side, book)]
            noted += sum(t["note"] is not None for t in prep["tells"])
        except Problem as problem:
            wrong.append((*where, str(problem)))
            continue
        mine, rest = counts[map_name, side][team], sum((c for t, c in counts[map_name, side].items() if t != team), Counter())
        want = {(kind, part): (c[kind], c[whole]) for part, c in (("earlier", mine), ("others", rest))
                for kind, whole in (("won", "rounds"), ("first", "fought"), ("operator", "rounds")) if c[whole]}
        want |= {("operator", "later"): newest[where]} if where in newest else {}
        got = {(f["kind"], f["part"]): (f["n"], f["of"]) for f in facts if f.get("kind") in ("won", "first", "operator")}
        if got != want:
            wrong.append((*where, "totals", got, want))
        us = team in ours
        if bad := rules(write(facts, side, us), facts, names):
            wrong.append((*where, "our own report breaks a rule", bad))
        # Advice must not hide what the evidence says: a habit we doubt is no plan, and one that moved did not stop.
        by_id, habits = {f["id"]: f for f in facts}, {(f["habit"], f["part"]): f for f in facts if f["habit"]}
        for b in write(facts, side, us)["recommendation"]:
            rests = [by_id[e] for e in b["evidence"] if by_id[e]["habit"]]
            if b["label"].startswith(("Expect an Op", "Hide the Op")) and where in newest and newest[where][0] * rest["rounds"] <= rest["operator"] * newest[where][1]:
                wrong.append((*where, "a plan for an Operator they no longer hold more than others", b))
            if b["label"].startswith(("Plan for", "Vary")) and any(not f["dependable"] for f in rests):
                wrong.append((*where, "a plan for a habit we doubt or rarely saw", b))
            if any(f["doubt"] and f["doubt"][1:8] not in b["text"] for f in rests if f["verdict"] != "faded" and "less than most" not in b["text"]):
                wrong.append((*where, "a doubt left out", b))
            if any(f"{word} {f['place']} in" in b["text"] and f.get("now") == f["place"] for f in rests for word in ("from", "at")):
                wrong.append((*where, "moved to the same place", b))
            if any(f["verdict"] == "faded" and (f["habit"], "moved") in habits and habits[f["habit"], "moved"] not in rests for f in rests):
                wrong.append((*where, "a habit that moved is called gone", b))
        checked += 1
    return wrong, checked, noted


def main() -> None:
    league = sys.argv[1] if len(sys.argv) > 1 else "gc-na-2026"
    if not (BY_ID[league].folder(DERIVED) / "matches.duckdb").is_file():
        sys.exit(f"{league} has not been read. Run: uv run c9hack build --league {league}")
    with ProcessPoolExecutor(PARTS) as pool:
        found = list(pool.map(check, [league] * PARTS, range(PARTS)))
    wrong = [line for part, _, _ in found for line in part]
    print(f"{'ok  ' if not wrong else 'WRONG'} {sum(n for _, n, _ in found)} reports: totals recounted, our own words pass every rule, and {sum(n for *_, n in found)} AI notes fit their side, time and ability")
    for line in wrong[:10]:
        print("    ", line)
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
