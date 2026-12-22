"""Find a team's repeated habits in its earlier matches, then check them in its newest ones.

Words used here:
- turn: one team in one round, with the side it had in that round
- habit: something that either happened in a turn or did not, however many times
- could: the turns where the habit was possible (the agent was played, or an Operator was held)
- early / late / base: the team's earlier turns, its newest turns, and other teams' turns before the newest began

Only early and base decide what is a tell and how it ranks. Late is only used to check it.
Every threshold is a fixed choice, explained in docs/METHODOLOGY.md.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from math import sqrt

import duckdb

from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.zones import CELL_CM, Zones

MIN_TIMES = 5
ENOUGH_ROUNDS = 10
BASE_ROUNDS, BASE_TEAMS = 20, 2
KEEPS = (7, 10)  # held up means at least 7/10 of the earlier rate
SHOWN = 5
WEAK_TIMES = 2

SETUP = """
CREATE TEMP TABLE turns AS
SELECT row_number() OVER (ORDER BY m.scheduled_start, series_id, g.number, round, team_id) AS turn,
       series_id, game_id, round, team_id, side, map, patch, m.scheduled_start AS began, winner = team_id AS won,
       CASE WHEN loadout < 5000 THEN 'under 5k' WHEN loadout < 10000 THEN '5k to 10k'
            WHEN loadout < 20000 THEN '10k to 20k' ELSE 'over 20k' END AS band
FROM round_teams JOIN rounds USING (series_id, game_id, round) JOIN games g USING (series_id, game_id)
JOIN matches m USING (series_id);

CREATE TEMP TABLE used AS
SELECT turn, player_id, agent, ability, seconds, x, y, coalesce(zone, 0) AS zone,
       CASE WHEN phase = 'setup' THEN 'setup' WHEN seconds < 20 THEN '0-20s' WHEN seconds < 40 THEN '20-40s'
            ELSE '40s+' END AS win
FROM casts JOIN turns USING (series_id, game_id, round, team_id) JOIN utility USING (ability)
LEFT JOIN places p ON p.map = turns.map AND p.cx = floor(x / CELL) AND p.cy = floor(y / CELL)
WHERE phase <> 'after';

CREATE TEMP TABLE held AS
SELECT turn, h.player_id, weapon, seconds, x, y, coalesce(zone, 0) AS zone,
       CASE WHEN seconds < 20 THEN '0-20s' WHEN seconds < 40 THEN '20-40s' ELSE '40s+' END AS win
FROM hold_positions s JOIN holds h USING (series_id, game_id, round, player_id, weapon)
JOIN turns USING (series_id, game_id, round, team_id)
LEFT JOIN places p ON p.map = turns.map AND p.cx = floor(x / CELL) AND p.cy = floor(y / CELL);

CREATE TEMP TABLE played AS
SELECT turn, player_id, agent, items FROM round_players JOIN turns USING (series_id, game_id, round, team_id);

-- One row per habit per turn. There is no "any smoke" habit on purpose: it mostly says which agent was picked.
-- `needs` names what made it possible, and matches a row in `could`.
CREATE TEMP TABLE did AS
SELECT DISTINCT 'map' AS kind, agent AS needs, ability AS action, zone, win, '' AS who, turn FROM used WHERE zone > 0
UNION ALL
SELECT DISTINCT 'map', 'operator ' || win, 'operator', zone, win, '', turn FROM held
WHERE weapon = 'operator' AND zone > 0
UNION ALL
SELECT DISTINCT 'team', band, weapon, 0, 'start', '', turn FROM played JOIN turns USING (turn), unnest(items) i(weapon)
WHERE weapon IN ('operator', 'odin')
UNION ALL
SELECT DISTINCT 'player', agent, ability, 0, win, player_id, turn FROM used
UNION ALL
SELECT DISTINCT 'player', agent, weapon, 0, 'start', player_id, turn FROM played, unnest(items) i(weapon)
WHERE weapon IN ('operator', 'odin');

CREATE TEMP TABLE could AS
SELECT 'map' AS kind, agent AS needs, '' AS who, turn FROM played
UNION ALL
SELECT DISTINCT 'map', 'operator ' || win, '', turn FROM held WHERE weapon = 'operator'
UNION ALL
SELECT 'team', band, '', turn FROM turns
UNION ALL
SELECT 'player', agent, player_id, turn FROM played;
"""

PARTS = """
WITH part AS (
  SELECT turn, series_id, team_id,
         CASE WHEN team_id = $team AND began < $cut THEN 'early'
              WHEN team_id = $team AND list_contains($late, series_id) THEN 'late'
              WHEN team_id <> $team AND began < $cut THEN 'base' END AS part
  FROM turns WHERE side = $side AND ($map IS NULL OR map = $map)
)
"""
# A baseline pools everyone, so it drops the player's id.
WHO = "CASE WHEN part = 'base' THEN '' ELSE who END"


@dataclass(frozen=True)
class Habit:
    kind: str  # map, team or player
    needs: str
    action: str
    zone: int
    window: str
    who: str  # player id, for player habits


@dataclass(frozen=True)
class Split:
    """Which matches are used to find habits and which to check them."""

    team: str
    side: str
    map: str | None  # None pools every map, for team and player habits
    cut: datetime  # when the first later match began
    late: tuple[str, ...]


@dataclass(frozen=True)
class Tell:
    habit: Habit
    split: Split
    rounds: int
    eligible: int
    matches: int  # earlier matches where it happened
    base_rounds: int
    base_eligible: int
    base_teams: int
    late_rounds: int
    late_eligible: int

    @property
    def score(self) -> float:
        return wilson_low(self.rounds, self.eligible) - self.base_rounds / self.base_eligible

    @property
    def verdict(self) -> str:
        return verdict(
            self.rounds, self.eligible, self.base_rounds, self.base_eligible, self.late_rounds, self.late_eligible
        )

    @property
    def weak(self) -> bool:
        """Held up by the rule, but on so few rounds that it could easily be chance."""
        return self.verdict == "held up" and self.late_rounds <= WEAK_TIMES


def wilson_low(k: int, n: int, z: float = 1.96) -> float:
    """Low end of the 95% Wilson interval for k rounds out of n."""
    p = k / n
    return (p + z * z / (2 * n) - z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def verdict(k: int, n: int, base_k: int, base_n: int, late_k: int, late_n: int) -> str:
    if n < ENOUGH_ROUNDS:
        return "thin evidence"
    if late_n < ENOUGH_ROUNDS:
        return "not tested yet"
    part, whole = KEEPS  # whole numbers, so a rate exactly on the line is never lost to rounding
    kept = late_k * n * whole >= part * k * late_n
    return "held up" if kept and late_k * base_n > base_k * late_n else "faded"


def prepare(db: duckdb.DuckDBPyConnection, zones: Zones) -> None:
    """Turn stored rounds into habits. Uses temporary tables, so the database file is not changed."""
    db.execute("CREATE TEMP TABLE places (map TEXT, cx INTEGER, cy INTEGER, zone INTEGER)")
    rows = [(m, *cell, zone) for m, cells in zones.items() for cell, zone in cells.items()]
    _fill(db, "places", rows)
    db.execute("CREATE TEMP TABLE utility (ability TEXT)")
    _fill(db, "utility", [(ability,) for ability in GROUP_OF])
    db.execute(SETUP.replace("CELL", str(CELL_CM)))


def _fill(db: duckdb.DuckDBPyConnection, table: str, rows: list[tuple]) -> None:
    columns = [list(column) for column in zip(*rows, strict=True)]
    if columns:
        db.execute(f"INSERT INTO {table} SELECT {', '.join(['unnest(?)'] * len(columns))}", columns)


def split(
    db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str | None, check: str | None = None
) -> Split | None:
    """The newest match is for checking, plus the next newest until that side has enough rounds.

    `check` names one match instead, to ask what earlier matches would have told us before it.
    """
    played = db.execute(
        "SELECT series_id, began, count(*) FROM turns WHERE team_id = $team AND side = $side "
        "AND ($map IS NULL OR map = $map) GROUP BY 1, 2 ORDER BY 2 DESC, 1 DESC",
        {"team": team, "side": side, "map": map_name},
    ).fetchall()
    late, cut, rounds = [], None, 0
    for series, began, n in played:
        if check is not None and series != check:
            continue
        late.append(series)
        cut, rounds = began, rounds + n
        if check or rounds >= ENOUGH_ROUNDS:
            break
    return Split(team, side, map_name, cut, tuple(late)) if late else None


def find(db: duckdb.DuckDBPyConnection, s: Split) -> list[Tell]:
    """Every habit that counts as a tell, best first."""
    values = {"team": s.team, "side": s.side, "map": s.map, "cut": s.cut, "late": list(s.late)}
    kinds = "kind = 'map'" if s.map else "kind <> 'map'"
    could: dict[tuple, tuple[int, int]] = {}
    for kind, needs, who, part, n, teams in db.execute(
        PARTS + f"SELECT kind, needs, {WHO}, part, count(DISTINCT turn), count(DISTINCT team_id) "
        f"FROM could JOIN part USING (turn) WHERE part IS NOT NULL AND {kinds} GROUP BY ALL",
        values,
    ).fetchall():
        could[kind, needs, who, part] = n, teams
    did: dict[tuple, dict[str, tuple[int, int]]] = defaultdict(dict)
    for *key, part, n, matches in db.execute(
        PARTS + f"SELECT kind, needs, action, zone, win, {WHO}, part, count(DISTINCT turn), count(DISTINCT series_id) "
        f"FROM did JOIN part USING (turn) WHERE part IS NOT NULL AND {kinds} GROUP BY ALL",
        values,
    ).fetchall():
        did[tuple(key)][part] = n, matches
    tells = []
    for key, parts in did.items():
        habit = Habit(*key)
        rounds, matches = parts.get("early", (0, 0))
        base_eligible, base_teams = could.get((habit.kind, habit.needs, "", "base"), (0, 0))
        if rounds < MIN_TIMES or base_eligible < BASE_ROUNDS or base_teams < BASE_TEAMS:
            continue
        tell = Tell(
            habit=habit,
            split=s,
            rounds=rounds,
            eligible=could[habit.kind, habit.needs, habit.who, "early"][0],
            matches=matches,
            base_rounds=did.get((*key[:5], ""), {}).get("base", (0, 0))[0],
            base_eligible=base_eligible,
            base_teams=base_teams,
            late_rounds=parts.get("late", (0, 0))[0],
            late_eligible=could.get((habit.kind, habit.needs, habit.who, "late"), (0, 0))[0],
        )
        if tell.score > 0:
            tells.append(tell)
    return sorted(tells, key=lambda t: (-t.score, -t.rounds, str(t.habit)))


def best(tells: list[Tell], count: int = SHOWN) -> list[Tell]:
    """The strongest few, with each ability only once so one habit cannot fill the list."""
    chosen: dict[str, Tell] = {}
    for tell in sorted(tells, key=lambda t: (-t.score, -t.rounds, str(t.habit))):
        chosen.setdefault(tell.habit.action, tell)
    return list(chosen.values())[:count]


def prep(
    db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str, check: str | None = None
) -> list[Tell]:
    """What to show for one opponent, map and side: this map's tells with team and player tells.

    A player habit is left out if that player has not used that agent on this map in the earlier matches.
    With no earlier matches on the map we cannot tell, so all are kept.
    """
    found = []
    seen_here: set[tuple[str, str]] = set()
    for scope in (map_name, None):
        s = split(db, team, side, scope, check)
        found += find(db, s) if s else []
        if s and scope:
            seen_here = set(
                db.execute(
                    "SELECT DISTINCT player_id, agent FROM played JOIN turns USING (turn) "
                    "WHERE team_id = ? AND map = ? AND began < ?",
                    [team, scope, s.cut],
                ).fetchall()
            )
    fits = [t for t in found if t.habit.kind != "player" or not seen_here or (t.habit.who, t.habit.needs) in seen_here]
    return best(fits)


def rounds_of(db: duckdb.DuckDBPyConnection, tell: Tell, part: str) -> list[tuple[str, str, int, bool, str]]:
    """The rounds behind a count: match, map, round number, won or not, patch. `part` is early or late."""
    s, h = tell.split, tell.habit
    return db.execute(
        PARTS + "SELECT t.series_id, t.map, t.round, t.won, t.patch "
        "FROM did JOIN part p USING (turn) JOIN turns t USING (turn) "
        "WHERE part = $part AND (kind, needs, action, zone, win, who) = ($kind, $needs, $action, $zone, $win, $who) "
        "ORDER BY turn",
        {"team": s.team, "side": s.side, "map": s.map, "cut": s.cut, "late": list(s.late), "part": part,
         "kind": h.kind, "needs": h.needs, "action": h.action, "zone": h.zone, "win": h.window, "who": h.who},
    ).fetchall()


def newest_match(db: duckdb.DuckDBPyConnection, team: str) -> tuple[str, datetime]:
    """The team's newest match on any map or side, and when it began."""
    return db.execute(
        "SELECT series_id, began FROM turns WHERE team_id = ? ORDER BY began DESC, series_id DESC LIMIT 1", [team]
    ).fetchone()


def player_has_left(db: duckdb.DuckDBPyConnection, tell: Tell) -> bool:
    """True when nobody who did this in the earlier matches played in the team's newest match."""
    s, h = tell.split, tell.habit
    if h.kind == "team":
        return False
    before = {
        who
        for (who,) in db.execute(
            "SELECT DISTINCT player_id FROM (SELECT turn, player_id, agent, ability AS action, zone, win FROM used "
            "UNION ALL SELECT turn, player_id, 'operator ' || win, weapon, zone, win FROM held) JOIN turns USING (turn) "
            "WHERE team_id = $team AND side = $side AND map = $map AND began < $cut "
            "AND (agent, action, zone, win) = ($needs, $action, $zone, $win)",
            {"team": s.team, "side": s.side, "map": s.map, "cut": s.cut,
             "needs": h.needs, "action": h.action, "zone": h.zone, "win": h.window},
        ).fetchall()
    } if h.kind == "map" else {h.who}
    now = db.execute(
        "SELECT DISTINCT player_id FROM played JOIN turns USING (turn) WHERE team_id = ? AND series_id = ?",
        [s.team, newest_match(db, s.team)[0]],
    ).fetchall()
    return not before & {who for (who,) in now}
