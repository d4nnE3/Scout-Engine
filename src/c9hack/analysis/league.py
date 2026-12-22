"""How many tells across the whole league held up? Reported whatever the answer is."""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

from c9hack.analysis.tells import ENOUGH_ROUNDS, PARTS, Habit, Split, Tell, find, prep, split, verdict

SHOWN_TO_COACH = "The lists a coach sees"


@dataclass
class Record:
    """Verdicts for one kind of habit."""

    all: Counter = field(default_factory=Counter)
    weak: int = 0  # held up, but on very few later rounds
    others: Counter = field(default_factory=Counter)  # the same habit checked on teams it is not about


def on_other_teams(db: duckdb.DuckDBPyConnection, tells: list[Tell]) -> Counter:
    """Apply each tested tell's check to every other team's rounds from the same later period.

    If tells were only luck, or only what everyone does now, other teams would pass as often.
    """
    if not tells:
        return Counter()
    s = tells[0].split
    later = PARTS.replace("AND began < $cut THEN 'base'", "AND began >= $cut THEN 'base'")
    assert later != PARTS
    values = {"team": s.team, "side": s.side, "map": s.map, "cut": s.cut, "late": list(s.late)}
    could: dict[tuple, dict[str, int]] = defaultdict(dict)
    for kind, needs, team, n in db.execute(
        later + "SELECT kind, needs, team_id, count(DISTINCT turn) FROM could JOIN part USING (turn) "
        "WHERE part = 'base' GROUP BY ALL",
        values,
    ).fetchall():
        could[kind, needs][team] = n
    did = {
        tuple(key): n
        for *key, n in db.execute(
            later + "SELECT kind, needs, action, zone, win, team_id, count(DISTINCT turn) FROM did "
            "JOIN part USING (turn) WHERE part = 'base' GROUP BY ALL",
            values,
        ).fetchall()
    }
    out: Counter = Counter()
    for t in tells:
        h: Habit = t.habit
        for team, n in could[h.kind, h.needs].items():
            if n >= ENOUGH_ROUNDS:
                k = did.get((h.kind, h.needs, h.action, h.zone, h.window, team), 0)
                out[verdict(t.rounds, t.eligible, t.base_rounds, t.base_eligible, k, n)] += 1
    return out


def league(db: duckdb.DuckDBPyConnection) -> dict[str, Record]:
    """Every team and side, on every map and across maps."""
    records: dict[str, Record] = defaultdict(Record)
    scopes = db.execute(
        "SELECT DISTINCT team_id, side, map FROM turns UNION SELECT DISTINCT team_id, side, NULL FROM turns ORDER BY ALL"
    ).fetchall()
    for team, side, map_name in scopes:
        found = find(db, split(db, team, side, map_name))
        for kind in {t.habit.kind for t in found}:
            mine = [t for t in found if t.habit.kind == kind]
            _add(db, records[kind], mine)
        if map_name:
            _add(db, records[SHOWN_TO_COACH], prep(db, team, side, map_name))
    return dict(records)


def _add(db: duckdb.DuckDBPyConnection, record: Record, tells: list[Tell]) -> None:
    record.all.update(t.verdict for t in tells)
    record.weak += sum(t.weak for t in tells)
    by_split: dict[Split, list[Tell]] = defaultdict(list)
    for t in tells:
        if t.verdict in ("held up", "faded"):
            by_split[t.split].append(t)
    for group in by_split.values():
        record.others.update(on_other_teams(db, group))


def save(db: duckdb.DuckDBPyConnection, folder: Path) -> str:
    """Work out the league result, keep it for the app, and return it as a table."""
    records = league(db)
    table = to_markdown(records)
    (folder / "held-up.md").write_text(table, encoding="utf-8")
    seen = records.get(SHOWN_TO_COACH, Record()).all
    kept = {"held_up": seen["held up"], "tested": seen["held up"] + seen["faded"], "listed": seen.total()}
    (folder / "held-up.json").write_text(json.dumps(kept), encoding="utf-8")
    return table


def share(counts: Counter) -> str:
    tested = counts["held up"] + counts["faded"]
    return f"{counts['held up']}/{tested} ({counts['held up'] / tested:.0%})" if tested else "0/0"


def to_markdown(records: dict[str, Record]) -> str:
    lines = [
        "| Kind of tell | Found | Held up, of those tested | Same check, other teams | Held up on 1-2 rounds | "
        "Not tested yet | Thin evidence |",
        "|---|---|---|---|---|---|---|",
    ]
    total = Record()
    for kind, r in sorted(records.items()):
        if kind != SHOWN_TO_COACH:
            total.all += r.all
            total.others += r.others
            total.weak += r.weak
            lines.append(_row(kind.capitalize(), r))
    lines.append(_row("**All**", total))
    if SHOWN_TO_COACH in records:
        lines.append(_row(SHOWN_TO_COACH, records[SHOWN_TO_COACH]))
    return "\n".join(lines) + "\n"


def _row(name: str, r: Record) -> str:
    cells = (name, r.all.total(), share(r.all), share(r.others), r.weak, r.all["not tested yet"], r.all["thin evidence"])
    return "| " + " | ".join(map(str, cells)) + " |"
