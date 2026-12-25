"""Say a tell in plain words, with a count beside every claim."""

from datetime import datetime

import duckdb

from c9hack.analysis.tells import Tell, newest_match, player_has_left, rounds_of

SIDE = {"attacker": "attack", "defender": "defense"}
WHEN = {
    "setup": "before the round starts",
    "0-20s": "in the first 20 seconds",
    "20-40s": "20 to 40 seconds in",
    "40s+": "after 40 seconds",
    "start": "at round start",
}
NAMES = {"kay/o": "KAY/O", "frag-ment": "FRAG/ment", "flash-drive": "FLASH/drive", "zero-point": "ZERO/point"}
COMMON, RARE = 0.7, 0.15  # only for notes: they never change what is found, its order or its verdict


def day(at: datetime) -> str:
    return f"{at:%b} {at.day}, {at.year}"


def nice(raw_id: str) -> str:
    return NAMES.get(raw_id) or raw_id.replace("-", " ").capitalize()


def player_name(db: duckdb.DuckDBPyConnection, player_id: str) -> str:
    """The name used most recently, because some players change it."""
    return db.execute(
        "SELECT max_by(player, scheduled_start) FROM round_players JOIN matches USING (series_id) WHERE player_id = ?",
        [player_id],
    ).fetchone()[0]


def subject(db: duckdb.DuckDBPyConnection, tell: Tell) -> str:
    """What happened, where and when. Never where something landed: the data does not say."""
    h = tell.habit
    when = WHEN[h.window]
    weapon = h.action in ("operator", "odin")
    if h.kind == "team":
        return f"{nice(h.action)} held {when}, with a team loadout {h.needs}, on any map"
    if h.kind == "player":
        what = f"{nice(h.action)} held" if weapon else f"{nice(h.action)} cast"
        return f"{player_name(db, h.who)} on {nice(h.needs)}: {what} {when}, on any map"
    if weapon:
        return f"Operator holder seen in zone {h.zone} {when}"
    return f"{nice(h.needs)} {nice(h.action)} cast from zone {h.zone} {when}"


def basis(tell: Tell) -> str:
    """What the second number counts. A habit is only counted in rounds where it was possible."""
    h = tell.habit
    if h.kind == "team":
        return f"rounds with a team loadout {h.needs}"
    if h.kind == "map" and h.action == "operator":
        return "rounds with an Operator seen then"
    return f"rounds {'on' if h.kind == 'player' else 'with'} {nice(h.needs)}"


def count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def evidence(tell: Tell) -> str:
    """Each tell has its own dates, because map habits and any-map habits are checked on different matches."""
    late, day = len(tell.split.late), f"{tell.split.cut:%b %d}"
    checked = f"in the {day} match" if late == 1 else f"in {late} matches since {day}"
    return (
        f"{tell.rounds}/{tell.eligible} rounds in {count(tell.matches, 'earlier match', 'earlier matches')}; other teams "
        f"{tell.base_rounds}/{tell.base_eligible}; {checked} {tell.late_rounds}/{tell.late_eligible}"
    )


def notes(db: duckdb.DuckDBPyConnection, tell: Tell) -> list[str]:
    """Patches, then reasons to be careful with this tell."""
    patches = sorted({r[4] for r in rounds_of(db, tell, "early")}, key=lambda p: [int(n) for n in p.split(".")])
    out = [f"patch {patches[0]}" if len(patches) == 1 else f"patches {patches[0]} to {patches[-1]}"]
    if tell.weak:
        out.append(f"only {count(tell.late_rounds, 'newer round', 'newer rounds')}, so this could be chance")
    if tell.matches == 1:
        out.append("seen in one match only")
    if tell.base_rounds >= COMMON * tell.base_eligible:
        out.append("most teams do this too")
    if tell.rounds <= RARE * tell.eligible:
        out.append("does not happen often")
    if player_has_left(db, tell):
        out.append(f"whoever did this was not in the team's newest match ({newest_match(db, tell.split.team)[1]:%b %d})")
    return out
