"""Command line: `c9hack study`, `c9hack match` and `c9hack map`."""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from c9hack.analysis.spot_map import SIDE_WORD, render
from c9hack.config import DERIVED, REPO_ROOT, DataMissing, data_dir
from c9hack.pipeline.match import read_match
from c9hack.pipeline.sheets import read_sheet, valid_games
from c9hack.pipeline.study import run_study, to_markdown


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
