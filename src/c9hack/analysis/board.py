"""What If: past rounds that look like the board, and what happened in them.

A piece on the board is a condition on a round: an agent seen in a zone, an ability cast from a zone, an Operator, or a buy level. We look for
rounds that meet every condition, and drop conditions in a fixed order when too few do. Every rule here was fixed before we saw
how well it works. docs/METHODOLOGY.md explains it, and `board_test.py` tests it on matches it has not seen.

Rounds are kept as bits of one whole number per condition, so finding the rounds that meet several is one step each.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime

import duckdb

from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.economy import LEVELS, PLAYERS, level
from c9hack.analysis.kills import pistols
from c9hack.analysis.tells import ENOUGH_ROUNDS, wilson_low
from c9hack.analysis.wording import nice
from c9hack.config import OUR_TEAMS

PARTS = ("setup", "0-20s", "20-40s", "40s+")
BEGINS = {"setup": 0, "0-20s": 0, "20-40s": 20, "40s+": 40}  # a round that was over by then cannot match
NEXT = dict(zip(PARTS, PARTS[1:], strict=False))  # nothing comes after the last part
STOP_AT = 20  # similar rounds before we stop loosening
LIKELIEST = 5  # casts shown
SEEN_OFTEN = 5  # rounds a cast needs across the league before it can be listed
KINDS = ("agent", "seen", "cast", "operator", "hold", "buy")  # "hold": anyone with an Operator seen in a zone
BUYS = (*(name for _, name in LEVELS), "Save", "Pistol round")
EVENTS = ("win", "plant", "site", "kill", "casts")
OTHER = {"attacker": "defender", "defender": "attacker"}
SITES = ("A", "B", "C")


@dataclass(frozen=True)
class Piece:
    theirs: bool
    kind: str
    agent: str = ""
    ability: str = ""
    zone: int = 0  # for a cast, 0 means from anywhere
    buy: str = ""


@dataclass
class Rounds:
    """Every round on one map. `has[side, what...]` marks the rounds where that was true of the team on that side."""

    keys: list[tuple[str, str, int]] = field(default_factory=list)  # match, game, round number
    began: list[datetime] = field(default_factory=list)
    teams: list[dict[str, str]] = field(default_factory=list)  # the team on each side
    has: dict[tuple, int] = field(default_factory=lambda: defaultdict(int))
    planted: int = 0
    site: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    reached: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    match: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    casts: dict[tuple[str, str], list[tuple[str, str, int]]] = field(default_factory=dict)  # side, part -> casts seen often enough

    @property
    def all(self) -> int:
        return (1 << len(self.keys)) - 1

    def before(self, cut: datetime) -> int:
        return sum(1 << i for i, at in enumerate(self.began) if at < cut)

    def matches(self, some: int) -> int:
        return sum(1 for rounds in self.match.values() if rounds & some)


def load(db: duckdb.DuckDBPyConnection, map_name: str, area: Callable[[float, float], str | None] | None, into: Rounds | None = None) -> Rounds:
    """Read one map. `area` gives the site (A, B or C) of a spot. `into` adds these rounds after the ones already there."""
    out = into or Rounds()
    where, pistol, spot = {}, pistols(db), {"map": map_name}
    for series, game, number, at, winner, planted, x, y, ended in db.execute(
        "SELECT series_id, game_id, round, m.scheduled_start, winner, planted, plant_x, plant_y, ended FROM rounds "
        "JOIN games g USING (series_id, game_id) JOIN matches m USING (series_id) WHERE g.map = $map "
        "ORDER BY m.scheduled_start, series_id, g.number, round", spot).fetchall():
        bit = 1 << len(out.keys)
        where[game, number] = bit, winner
        out.keys.append((series, game, number))
        out.began.append(at)
        out.teams.append({})
        out.match[series] |= bit
        for part, start in BEGINS.items():
            out.reached[part] |= bit if ended > start or not start else 0
        out.planted |= bit if planted else 0
        if planted and x is not None and area and (at_site := area(x, y)) in SITES:
            out.site[at_site] |= bit
    turn: dict[int, tuple[int, str]] = {}  # tells.py's id for one team in one round -> its bit and side
    for number, game, round_number, team, side, loadout in db.execute(
        "SELECT turn, game_id, round, team_id, t.side, loadout FROM turns t JOIN round_teams USING (series_id, game_id, round, team_id) WHERE map = $map",
        spot).fetchall():
        bit, winner = where[game, round_number]
        turn[number] = bit, side
        out.teams[bit.bit_length() - 1][side] = team
        out.has[side, "team", team] |= bit
        out.has[side, "won"] |= bit if winner == team else 0
        out.has[side, "buy", level(loadout / PLAYERS, (game, round_number) in pistol)] |= bit
    here = "JOIN turns USING (turn) WHERE map = $map"
    for number, agent, gun in db.execute(f"SELECT turn, agent, list_contains(items, 'operator') FROM played {here}", spot).fetchall():
        bit, side = turn[number]
        out.has[side, "played", agent] |= bit
        for who in (agent, "") if gun else ():
            out.has[side, "operator", who] |= bit
    for number, agent, ability, part, zone in db.execute(f"SELECT DISTINCT turn, agent, ability, win, zone FROM used {here}", spot).fetchall():
        bit, side = turn[number]
        out.has[side, "did", agent, ability, part] |= bit
        if zone:
            out.has[side, "cast", agent, ability, part, zone] |= bit
    for number, part, zone in db.execute(f"SELECT DISTINCT turn, win, zone FROM held {here} AND weapon = 'operator' AND zone > 0", spot).fetchall():
        bit, side = turn[number]
        out.has[side, "held", part, zone] |= bit
    for number, agent, part, zone in db.execute(
        "SELECT DISTINCT turn, agent, s.win, zone FROM seen s JOIN played p ON p.player_id = s.player_id JOIN turns t USING (turn) "
        "JOIN places z ON (z.map, z.cx, z.cy) = (t.map, s.cx, s.cy) WHERE t.map = $map AND (t.game_id, t.round) = (s.game_id, s.round)", spot).fetchall():
        bit, side = turn[number]
        out.has[side, "seen", agent, part, zone] |= bit
    kills = defaultdict(list)
    for number, seconds, first, killer, victim in db.execute(
        "SELECT turn, seconds, first, a.agent, b.agent FROM kills k JOIN turns t ON (t.game_id, t.round, t.team_id) = (k.game_id, k.round, k.killer_team) "
        "LEFT JOIN round_players a ON (a.game_id, a.round, a.player_id) = (k.game_id, k.round, k.killer_id) "
        "LEFT JOIN round_players b ON (b.game_id, b.round, b.player_id) = (k.game_id, k.round, k.victim_id) "
        "WHERE t.map = $map AND phase = 'live' ORDER BY k.seconds, NOT first, k.rowid", spot).fetchall():
        bit, side = turn[number]
        kills[bit].append((seconds, side, killer, victim))
    for bit, found in kills.items():
        for part, start in BEGINS.items():
            if kill := next((kill for kill in found if not start or kill[0] >= start), None):
                _, side, killer, victim = kill
                out.has[side, "kill", part] |= bit
                out.has[side, "fought", killer, part] |= bit  # the first fight from here on: who got that kill, and who died
                out.has[OTHER[side], "fought", victim, part] |= bit
    out.casts = defaultdict(list)
    for (side, what, *rest), rounds in sorted((k, v) for k, v in out.has.items() if k[1] == "cast"):
        agent, ability, part, zone = rest
        if rounds.bit_count() >= SEEN_OFTEN and ability in GROUP_OF:
            out.casts[side, part].append((agent, ability, zone))
    return out


# ---- which rounds are like the board

@dataclass(frozen=True)
class Similar:
    rounds: int  # as bits
    scope: str  # "opponent" or "league"
    steps: tuple[int, ...]  # for each piece, how far it was loosened: 0 is exactly as placed
    exact: tuple[int, int]  # rounds that meet the board as placed: this opponent, whole league


def needs(piece: Piece, part: str) -> list[tuple | None]:
    """What a piece asks of its side, strictest first. None asks for nothing."""
    played = ("played", piece.agent)
    if piece.kind == "seen":
        return [("seen", piece.agent, part, piece.zone), played, None]
    if piece.kind == "cast":
        return [("cast", piece.agent, piece.ability, part, piece.zone), ("did", piece.agent, piece.ability, part), played, None]
    if piece.kind == "hold":
        return [("held", part, piece.zone), ("operator", ""), None]
    if piece.kind == "operator":
        return [("operator", piece.agent), *([played] if piece.agent else []), None]  # no agent: anyone on the team
    return [played, None] if piece.kind == "agent" else [("buy", piece.buy), None]


def strictest(piece: Piece, part: str) -> tuple:
    """Exactly what was placed. A cast from anywhere asks only that it was cast."""
    return needs(piece, part)[int(piece.kind == "cast" and not piece.zone)]


def loosened(pieces: list[Piece]) -> Iterable[tuple[int, ...]]:
    """The fixed order: where agents were seen, buy levels, Operators, where abilities came from, the abilities, then the agents.

    One piece at a time, the one placed last first.
    """
    steps, ends = [int(p.kind == "cast" and not p.zone) for p in pieces], [len(needs(p, PARTS[0])) - 1 for p in pieces]
    yield tuple(steps)
    for loosens in ({"seen": 1, "hold": 1}, {"buy": 1}, {"operator": 1, "hold": 2}, {"cast": 1}, {"cast": 2}, dict.fromkeys(KINDS, 9)):
        for i in reversed(range(len(pieces))):
            to = min(loosens.get(pieces[i].kind, 0), ends[i])
            if to > steps[i]:
                steps[i] = to
                yield tuple(steps)


def similar(r: Rounds, side: str, team: str, pieces: list[Piece], part: str, within: int | None = None) -> Similar:
    """Rounds like the board. `side` and `team` are the opponent's. `within` keeps newer rounds out of a test."""
    league = r.reached[part] & (r.all if within is None else within)
    pools = {"opponent": league & r.has.get((side, "team", team), 0), "league": league}
    exact = None
    asks = [(side if p.theirs else OTHER[side], needs(p, part)) for p in pieces]
    for steps in loosened(pieces):
        meets = league
        for (whose, ask), step in zip(asks, steps, strict=True):
            if ask[step]:
                meets &= r.has.get((whose, *ask[step]), 0)
        found = {scope: pool & meets for scope, pool in pools.items()}
        exact = exact or tuple(x.bit_count() for x in found.values())
        for scope, rounds in found.items():
            if rounds.bit_count() >= STOP_AT:
                return Similar(rounds, scope, steps, exact)
    return Similar(found["league"], "league", steps, exact)


# ---- what happened in them

def pull(k: int, n: int, normal: float, strength: float) -> float:
    """The rate in similar rounds, pulled toward the normal rate as if we had seen `strength` normal rounds as well."""
    return (k + strength * normal) / (n + strength) if n + strength else normal


def likely(k: int, n: int, normal: float, strength: float) -> tuple[float, float]:
    """The 95% Wilson range of the pulled rate."""
    k, n = k + strength * normal, n + strength
    return wilson_low(k, n), 1 - wilson_low(n - k, n)


@dataclass(frozen=True)
class Count:
    """How often one thing happened in similar rounds, and in all rounds that could have had it."""

    k: int
    n: int
    normal_k: int
    normal_n: int
    rounds: int  # the similar rounds that could have had it, as bits
    normal_rounds: int = 0  # all rounds that could have

    @property
    def normal(self) -> float:
        return self.normal_k / self.normal_n if self.normal_n else 0.0


def count(what: int, could: int, some: int, normal: int) -> Count:
    return Count((some & could & what).bit_count(), (some & could).bit_count(), (normal & could & what).bit_count(), (normal & could).bit_count(), some & could, normal & could)


def events(r: Rounds, side: str, part: str, some: int, within: int | None = None) -> dict[str, Count | dict]:
    """Counts for every event but the casts. `side` is the opponent's; "win" and "kill" are ours."""
    ours, normal = OTHER[side], r.reached[part] & (r.all if within is None else within)
    kills = {s: r.has.get((s, "kill", part), 0) for s in (side, ours)}
    placed = 0
    for rounds in r.site.values():
        placed |= rounds
    return {
        "win": count(r.has.get((ours, "won"), 0), r.all, some, normal),
        "plant": count(r.planted, r.all, some, normal),
        "site": {s: count(r.site[s], placed, some, normal) for s in SITES if r.site.get(s)},
        "kill": count(kills[ours], kills[ours] | kills[side], some, normal),
    }


def next_casts(r: Rounds, side: str, part: str, some: int, within: int | None = None) -> dict[tuple[str, str, int], Count]:
    """What the opponent casts in the next part of the round and from where, of the rounds that got there with that agent."""
    after = NEXT.get(part)
    if not after:
        return {}
    normal = r.reached[part] & (r.all if within is None else within)
    found = {(agent, ability, zone): count(r.has[side, "cast", agent, ability, after, zone], r.reached[after] & r.has[side, "played", agent], some, normal)
            for agent, ability, zone in r.casts.get((side, after), [])}
    return {key: c for key, c in found.items() if c.normal_k >= SEEN_OFTEN}  # judged again here, so a test never picks casts with newer rounds


def likeliest(casts: dict[tuple, Count], strength: float) -> list[tuple[tuple, Count]]:
    """The five most likely, of those with enough rounds to say."""
    enough = [(key, c) for key, c in casts.items() if c.n >= ENOUGH_ROUNDS]
    return sorted(enough, key=lambda kc: (-pull(kc[1].k, kc[1].n, kc[1].normal, strength), kc[0]))[:LIKELIEST]


# ---- what a coach can put on the board

def kits(db: duckdb.DuckDBPyConnection) -> dict[str, list[str]]:
    """Every agent anyone played, and the utility seen from each. The groups keep the order coaches asked for."""
    out = {agent: [] for (agent,) in db.execute("SELECT DISTINCT agent FROM played ORDER BY 1").fetchall()}
    order = list(GROUP_OF)
    for agent, ability in sorted(db.execute("SELECT DISTINCT agent, ability FROM used").fetchall(), key=lambda row: order.index(row[1])):
        out[agent].append(ability)
    return out


def agents(db: duckdb.DuckDBPyConnection, map_name: str, team: str, side: str) -> dict[str, list[dict]]:
    """Agents for each side of the board, the most played on this map first: the opponent's own, then everyone else's."""
    rows = db.execute(
        "SELECT agent, count(DISTINCT turn) FILTER (team_id = $team AND side = $side), count(DISTINCT turn) FILTER (list_contains($us, team_id) AND side <> $side), "
        "count(DISTINCT turn) FROM played JOIN turns USING (turn) WHERE map = $map GROUP BY 1", {"map": map_name, "team": team, "side": side, "us": list(OUR_TEAMS)}).fetchall()
    return {who: [{"id": agent, "name": nice(agent), "rounds": found[i]} for agent, *found in sorted(rows, key=lambda r: (-r[i + 1], -r[3], r[0]))]
            for i, who in enumerate(("theirs", "ours"))}
