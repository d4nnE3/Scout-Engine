"""Command line: `c9hack study`, `build`, `update`, `app`, `demo`, `tells`, `league`, `match` and `map`."""

import argparse
import re
import sys
import time
from collections import Counter
from pathlib import Path

import duckdb

from c9hack.analysis import league as whole_league
from c9hack.analysis import places, tells
from c9hack.analysis.board_test import saved
from c9hack.analysis.screen import evidence_rounds
from c9hack.analysis.spot_map import SIDE_WORD, render
from c9hack.analysis.wording import count, evidence, notes, subject
from c9hack.analysis.zones import Zones, load_zones
from c9hack.config import DERIVED, REPO_ROOT, DataMissing, data_dir
from c9hack.pipeline.imports import Refused, refresh
from c9hack.pipeline.leagues import BY_ID, DEFAULT, LEAGUES, League
from c9hack.pipeline.match import read_match
from c9hack.pipeline.sheets import read_sheet, valid_games
from c9hack.pipeline.store import build_store, open_store, report
from c9hack.pipeline.study import run_study, to_markdown
from c9hack.pipeline.update import CannotUpdate, look, size, take
from c9hack.server import Answers, drawing, serve


def safe_name(*parts: str) -> str:
    """File name from IDs. Some IDs hold a slash (kay/o), so keep only plain characters."""
    return "-".join(re.sub(r"[^a-z0-9]+", "_", p.lower()).strip("_") for p in parts)


def study(_: argparse.Namespace) -> None:
    findings = run_study(data_dir())
    out = REPO_ROOT / "docs" / "DATA_STUDY.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(to_markdown(findings), encoding="utf-8")
    for f in findings:
        print(f"{'ok     ' if f.matches else 'DIFFERS'} {f.label}: {f.found} (expected {f.expected})")
    print(f"Wrote {out}")


class InUse(Exception):
    """Another program has a league's database open, most often this app itself. Nothing is wrong with the file."""

    def __init__(self, league: League):
        super().__init__(f"{league.name} is open in another program, most likely SCOUT ENGINE itself. Stop the app (Ctrl+C where it runs), then run this again.")


def build(args: argparse.Namespace) -> None:
    """The default league, one other, or all of them. Each goes in its own database."""
    everything = getattr(args, "all", False)
    for league in LEAGUES if everything else [BY_ID[getattr(args, "league", DEFAULT.id)]]:
        try:
            read_league(data_dir(), league)
        except InUse as problem:
            if not everything:
                sys.exit(str(problem))
            print(f"Skipped {league.name}: the app has it open, so it has been read already. To look for changes in it, stop the app and run this again.", flush=True)


def read_league(data: Path, league: League) -> list[str]:
    began = time.perf_counter()
    folder = league.folder(DERIVED)
    path = folder / "matches.duckdb"
    listed = sum(league.has(s["event"]) for s in read_sheet(data, "val/series.csv"))
    print(f"{league.name}: checking {listed} matches for changes…" if path.is_file() else f"{league.name}: reading {listed} matches. This can take a minute or two…", flush=True)
    try:
        read = build_store(data, path, league)
        text = report(path, league)
    except duckdb.IOException as problem:
        if re.search(r"lock on file|being used by another process", str(problem)):
            raise InUse(league) from problem
        sys.exit(
            f"Could not open {path}\nClose any other program using it, such as PyCharm's database view. "
            f"If that does not help, delete the file and build again.\nDetails: {problem}"
        )
    out = folder / "build-report.md"
    out.write_text(text, encoding="utf-8")
    print(text.splitlines()[2])  # the rest is in the file
    if read or not (folder / "held-up.json").is_file():
        whole_league.save(_open_tells(league)[0], folder)
    for each in LEAGUES:  # a season that another league can add to its board changes that league's test too
        if (each.folder(DERIVED) / "matches.duckdb").is_file() and (each is league or each.wider == league.id) and (read or "risk" not in saved(each.folder(DERIVED))):
            Answers(DERIVED, each).test_board()
    try:
        if mine := refresh(DERIVED, league):
            print(f"Added {count(mine, 'match', 'matches')} you imported to its copy again.")
    except (Refused, duckdb.Error) as problem:  # an import must never stop the league itself from being read
        print(f"Your imported matches could not be added again: {problem}")
    print(f"Read {len(read)} new or changed matches in {time.perf_counter() - began:.0f} seconds. What was left out, and why: {out}", flush=True)
    return read


def yes(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:  # nobody is there to answer
        return False


def update(args: argparse.Namespace) -> None:
    """Get newer match data, but only after asking, and read what is new in every league already read."""
    data = data_dir()
    try:
        if not (args.yes or yes("Ask GitHub whether the organizers have newer match data?")):
            sys.exit("Nothing was checked or downloaded.")
        files = look(data)
        if files:
            feeds = sum(name.startswith("val/") and name.endswith(".zst") for name in files)
            print(f"New or changed: {count(feeds, 'match feed', 'match feeds')} and {len(files) - feeds} other files, about {size(data, files) / 1e6:.0f} MB judging by the ones you have.")
            if not (args.yes or yes(f"Download them into {data}?")):
                sys.exit("Nothing was downloaded.")
            take(data)
        else:
            print("The organizers have nothing newer.")
    except CannotUpdate as problem:
        sys.exit(str(problem))
    said = []
    for league in LEAGUES:
        path = league.folder(DERIVED) / "matches.duckdb"
        if league is DEFAULT or path.is_file():
            before = held(path)[0]
            try:
                read_league(data, league)
            except InUse as problem:
                sys.exit(str(problem))
            now, newest = held(path)
            said.append(f"{league.name}: {len(now - before)} matches added, {len(now)} in all. Newest match: {newest}.")
    print("\n" + "\n".join(said))


def held(path: Path) -> tuple[set[str], str]:
    """The matches a database uses, and the date of the newest."""
    if not path.is_file():
        return set(), "none"
    with open_store(path) as db:
        rows = db.execute("SELECT series_id, scheduled_start FROM matches WHERE used ORDER BY 2").fetchall()
    return {series for series, _ in rows}, f"{rows[-1][1]:%B} {rows[-1][1].day}, {rows[-1][1].year}" if rows else "none"


def run_demo(args: argparse.Namespace) -> None:
    """Every habit is compared with all other teams, so the demo needs every match, not only its own."""
    build(args)
    serve(args.port, not args.no_open, not args.browser)


def run_app(args: argparse.Namespace) -> None:
    serve(args.port, not args.no_open, not args.browser)


def _open_tells(league: League = DEFAULT) -> tuple[duckdb.DuckDBPyConnection, Zones]:
    folder = league.folder(DERIVED)
    path = folder / "matches.duckdb"
    if not path.is_file():
        sys.exit(f"No matches have been read yet. Run this first: uv run c9hack build{'' if league is DEFAULT else f' --league {league.id}'}")
    db = open_store(path)
    zones = load_zones(db, folder / "zones.json")
    tells.prepare(db, zones)
    return db, zones


def show_tells(args: argparse.Namespace) -> None:
    db, zones = _open_tells(BY_ID[args.league])
    side = next(raw for raw, word in SIDE_WORD.items() if word == args.side)
    map_name = args.map.lower()
    plan = tells.split(db, args.team, side, map_name, args.check)
    if plan is None:
        sys.exit(_no_rounds(db, args.team, map_name, args.check))
    early = db.execute(
        "SELECT count(DISTINCT series_id) FROM turns WHERE (team_id, side, map) = (?, ?, ?) AND began < ?",
        [args.team, side, map_name, plan.cut],
    ).fetchone()[0]
    print(f"{map_name.capitalize()} {args.side}. On this map: {count(early, 'earlier match', 'earlier matches')} to find "
          f"habits in, {len(plan.late)} from {plan.cut:%b %d, %Y} to check them.")
    if early:
        print("Habits marked 'on any map' use this team's matches on every map, so their dates can differ.")
    else:
        print("These are habits from its other maps. They may use agents a player does not pick here.")
    found = tells.prep(db, args.team, side, map_name, args.check)
    maps, owner = drawing(db, zones)
    names, typed = maps["names"].get(map_name, {}), maps["typed"].get(map_name, {})
    for n, tell in enumerate(found, 1):
        zone = tell.habit.zone
        spots = [s for r in evidence_rounds(db, tell) if r["did"] and r["part"] == "earlier" for s in r["spots"]] if zone else []
        names |= {zone: typed.get(zone) or places.of_spots(owner.get(map_name, {}), spots) or names.get(zone, f"zone {zone}")}
        print(f"\n{n}. {places.named(subject(db, tell), names)}\n   {evidence(tell)}: {tell.verdict}\n   {'; '.join(notes(db, tell))}")
    if not found:
        print("No habit stands out from what other teams do." if early else "None found, or too few earlier matches.")


def _no_rounds(db: duckdb.DuckDBPyConnection, team: str, map_name: str, check: str | None) -> str:
    """Why a choice has no rounds, with choices that do."""
    maps = [m for (m,) in db.execute("SELECT DISTINCT map FROM games ORDER BY 1").fetchall()]
    if map_name not in maps:
        return f"No matches on a map called {map_name}. Choose from: {', '.join(maps)}"
    played = db.execute(
        "SELECT DISTINCT series_id, title, began FROM turns JOIN matches USING (series_id) "
        "WHERE team_id = ? AND map = ? ORDER BY began",
        [team, map_name],
    ).fetchall()
    if played:
        lines = [f"  {s} {title} ({began:%b %d, %Y})" for s, title, began in played]
        return f"Match {check} is not one this team played on {map_name}. Choose from:\n" + "\n".join(lines)
    teams = db.execute(
        "SELECT DISTINCT team_id, name FROM teams JOIN games USING (series_id, game_id) WHERE map = ? ORDER BY 2",
        [map_name],
    ).fetchall()
    return f"Team {team} has not played {map_name}. Teams that have:\n" + "\n".join(f"  {t} {n}" for t, n in teams)


def show_league(args: argparse.Namespace) -> None:
    league = BY_ID[args.league]
    print(whole_league.save(_open_tells(league)[0], league.folder(DERIVED)))


def _valid_match(data: Path, series_id: str):
    rows = [g for g in read_sheet(data, "meta/games.csv") if g["series_id"] == series_id]
    if not rows:
        raise SystemExit(f"No maps listed for series {series_id} in meta/games.csv")
    if len(valid_games(rows)) != len(rows):
        raise SystemExit(f"GRID marked series {series_id} invalid, so it is not used")
    return read_match(data, series_id, with_ground=True)


def show_match(args: argparse.Namespace) -> None:
    match = _valid_match(data_dir(), args.series)
    for game_id in dict.fromkeys(r.game_id for r in match.rounds):
        rounds = [r for r in match.rounds if r.game_id == game_id]
        wins = Counter(r.winner for r in rounds)
        score = ", ".join(f"{name} [{t}] {wins[t]}" for t, name in rounds[0].team_names.items())
        casts = Counter(c.phase for c in match.casts if c.game_id == game_id)
        print(f"{rounds[0].map}: {score}. {len(rounds)} rounds, {casts.total()} casts "
              f"({casts['setup']} setup, {casts['live']} live, {casts['after']} after the round was won)")
    print(f"Cast positions: {dict(Counter(c.position_from for c in match.casts))}")
    print(f"Events taken back by the feed: {match.undone.total()}")
    for warning in match.warnings:
        print(f"Warning: {warning}")


def draw_map(args: argparse.Namespace) -> None:
    match = _valid_match(data_dir(), args.series)
    event = next(s["event"] for s in read_sheet(data_dir(), "val/series.csv") if s["series_id"] == args.series)
    low_rate = event.startswith("VCT Americas") and event.endswith("2025")
    side = next(raw for raw, word in SIDE_WORD.items() if word == args.side)
    try:
        page = render(match, args.map, args.team, side, low_rate)
    except ValueError as problem:
        choices = {f"--map {r.map} --team {t} ({n})" for r in match.rounds for t, n in r.team_names.items()}
        raise SystemExit(f"{problem}. This match has:\n  " + "\n  ".join(sorted(choices))) from None
    out = DERIVED / "maps" / f"{safe_name(args.series, args.map, args.team, args.side)}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"Wrote {out}\nOpen it in a browser. It holds match data, so keep it on this computer.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="c9hack")
    commands = parser.add_subparsers(required=True)
    commands.add_parser("study", help="check the data sheets, write docs/DATA_STUDY.md").set_defaults(run=study)
    reading = commands.add_parser("build", help=f"read every {DEFAULT.name} match, or another league, rereading only what changed")
    which = reading.add_mutually_exclusive_group()
    which.add_argument("--league", choices=BY_ID, default=DEFAULT.id, help="read this league instead")
    which.add_argument("--all", action="store_true", help="read every league and season the app can show")
    reading.set_defaults(run=build)
    newer = commands.add_parser("update", help="get newer match data from the organizers, after asking, and read what is new")
    newer.add_argument("--yes", action="store_true", help="do not ask first")
    newer.set_defaults(run=update)
    for name, run, words in (("app", run_app, "open the app"),
                             ("demo", run_demo, "read the matches, then open the app at FlyQuest Red on Haven")):
        app = commands.add_parser(name, help=words)
        app.add_argument("--port", type=int, default=8765)
        app.add_argument("--no-open", action="store_true", help="do not open a window")
        app.add_argument("--browser", action="store_true", help="open it in your normal browser, not in a window of its own")
        app.set_defaults(run=run)
    show = commands.add_parser("tells", help="one team's habits on a map and side, and whether they held up")
    show.add_argument("--team", required=True, help="GRID team id, such as 52324 for FlyQuest Red")
    show.add_argument("--map", required=True)
    show.add_argument("--side", required=True, choices=sorted(SIDE_WORD.values()))
    show.add_argument("--check", metavar="SERIES", help="use only matches before this one, then check against it")
    show.add_argument("--league", choices=BY_ID, default=DEFAULT.id)
    show.set_defaults(run=show_tells)
    whole = commands.add_parser("league", help="how many tells held up, across every team")
    whole.add_argument("--league", choices=BY_ID, default=DEFAULT.id)
    whole.set_defaults(run=show_league)
    one = commands.add_parser("match", help="read one match and print its totals")
    one.add_argument("series")
    one.set_defaults(run=show_match)
    plot = commands.add_parser("map", help="draw one team's repeated cast spots")
    plot.add_argument("series")
    plot.add_argument("--map", required=True)
    plot.add_argument("--team", required=True, help="GRID team id; `c9hack match` lists them")
    plot.add_argument("--side", required=True, choices=sorted(SIDE_WORD.values()))
    plot.set_defaults(run=draw_map)
    args = parser.parse_args()
    try:
        args.run(args)
    except DataMissing as problem:
        sys.exit(str(problem))
