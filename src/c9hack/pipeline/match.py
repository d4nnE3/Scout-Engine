"""Stream one match feed into rounds and casts.

The feed can take events back. An undo such as `player-!used-ability` carries the same
`correlationId`, actor and target as the event it cancels, so we replay in order and remove
exactly that event. Rounds and casts are only built from what is left.
"""

import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from compression import zstd
from dataclasses import dataclass, field
from datetime import datetime
from math import hypot, inf
from pathlib import Path

ROUND_START = "game-started-round"
LIVE_START = "round-ended-freezetime"
ROUND_WON = "team-won-round"
CAST = "player-used-ability"
PLANT = "player-completed-plantBomb"
TEAM_PLANT = "team-completed-plantBomb"  # sent instead when GRID does not know who planted, or where
GAME_START = "series-started-game"
ROUND_ENDED = "game-ended-round"
KILL = "player-killed-player"
OTHER_DEATHS = {"player-selfkilled-player": "self", "player-teamkilled-player": "team"}  # never counted as kills
DEATHS = {KILL, *OTHER_DEATHS}
HIT = "player-damaged-player"
SESSION_START = "grid-started-feed"
TRACKED = {ROUND_START, LIVE_START, ROUND_WON, CAST, PLANT, TEAM_PLANT, GAME_START, ROUND_ENDED} | DEATHS
SEEN = "seen"  # our own record: where every player was at one event
# Event types as they appear in the raw text, with their undo forms ("player-!used-ability").
NEEDED_TEXT = tuple(
    f'"{form}"' for kind in sorted(TRACKED) for form in (kind, kind.replace("-", "-!", 1))
) + (f'"{SESSION_START}"',)

GROUND_CM = 150
NEAR_FRAME_MS = 500  # the supplement's own limit for a usable movement sample
JUMP_CM_PER_S = 1500  # faster than any player runs, so a teleport or dash happened between the samples
FOLLOWED_WEAPONS = ("operator", "odin")
PARTS = ((20, "0-20s"), (40, "20-40s"), (inf, "40s+"))  # seconds into the live round. "setup" comes before them
PRIMARIES = {
    "ares", "bucky", "bulldog", "guardian", "judge", "marshal", "odin", "operator", "outlaw", "phantom",
    "spectre", "stinger", "vandal",
}
# A living Operator holder's loadout value falls this much in one step only when the gun goes. At 640
# plants it fell for all 38 who had lost it and none of the 602 who had not. Broken armor costs less.
OPERATOR_GONE = 1500


class DamagedFile(Exception):
    """A data file that cannot be unpacked or parsed. The message names it."""


@dataclass(frozen=True)
class Player:
    id: str
    name: str
    team_id: str
    agent: str
    items: frozenset[str]  # held when the round went live; the feed has no purchase event
    x: float | None
    y: float | None


@dataclass(frozen=True)
class Hold:
    """A player who had a weapon at round start, and where they were seen while they still had it.

    No event says a gun changed hands (pickup and drop events only cover the spike), so we stop at the
    first sign: the loadout value drops (Operator), they hit someone with another primary weapon, or a
    full snapshot at a plant or round end shows it gone. The last two come late, so for those we go back
    to the last event that proves they still had it.
    """

    player_id: str
    team_id: str
    weapon: str
    until: float  # seconds since the round went live
    ended: str  # died, round won, or weapon gone
    seen: tuple[tuple[float, float, float], ...]  # seconds, x, y


@dataclass(frozen=True)
class Kill:
    """One player killing an opponent, with where both were in the event itself."""

    event_id: str
    seconds: float
    phase: str  # live, or after (the round was already won)
    killer_id: str
    victim_id: str
    weapon: str | None  # None when GRID does not name one
    first: bool  # the first kill of the round that still stands
    killer_at: tuple[float, float] | None
    victim_at: tuple[float, float] | None


@dataclass
class Round:
    session: int
    game_id: str
    game_number: int
    map: str
    bounds: tuple[float, float, float, float]  # min x, min y, max x, max y
    number: int
    live_at: datetime
    sides: dict[str, str]  # team id -> side in THIS round
    team_names: dict[str, str]
    loadouts: dict[str, int]
    players: dict[str, Player]
    winner: str | None = None
    win_type: str | None = None
    start_spots: dict[str, list[tuple[float, float]]] = field(default_factory=dict)  # by side
    ended: float = 0.0  # seconds from going live to the win
    planted: bool = False
    planted_at: tuple[float, float] | None = None  # None with planted=True: GRID gave no position
    holds: list[Hold] = field(default_factory=list)  # only filled when asked for
    # Squares (GROUND_CM wide) each living player was seen in, by part of the round. "setup" is where they stood as it went live.
    seen: set[tuple[str, str, int, int]] = field(default_factory=set)
    kills: list[Kill] = field(default_factory=list)
    other_deaths: list[tuple[str, str]] = field(default_factory=list)  # who died, and "self" or "team"

    def holders(self, team_id: str, weapon: str) -> list[Player]:
        """Players on this team who had the weapon at round start."""
        return [p for p in self.players.values() if p.team_id == team_id and weapon in p.items]


@dataclass(frozen=True)
class Cast:
    event_id: str
    game_id: str
    map: str
    round: int
    team_id: str
    side: str
    player_id: str
    player: str
    agent: str
    ability: str
    seconds: float  # since the round went live; negative means setup time
    phase: str  # setup, live, or after (the round was already won)
    x: float | None
    y: float | None
    position_from: str  # interpolated, before a jump, nearest frame, or grid


@dataclass
class Match:
    series_id: str
    rounds: list[Round] = field(default_factory=list)
    casts: list[Cast] = field(default_factory=list)
    undone: Counter[str] = field(default_factory=Counter)
    replayed: list[str] = field(default_factory=list)  # rounds won, then taken back and played again
    warnings: list[str] = field(default_factory=list)
    no_winner: list[Round] = field(default_factory=list)  # went live, never won: not counted
    # game id -> squares (GROUND_CM wide) where any player was seen; only filled when asked for
    ground: dict[str, set[tuple[int, int]]] = field(default_factory=lambda: defaultdict(set))


@dataclass
class _Record:
    type: str
    at: datetime
    session: int
    game_id: str | None
    event: dict


def stream(path: Path, mentioning: tuple[str, ...] = ()) -> Iterator[dict]:
    """Read a file line by line. With `mentioning`, lines holding none of those words are skipped
    unparsed, which is most of the work in a feed."""
    words = [w.encode() for w in mentioning]  # searching bytes avoids decoding skipped lines
    try:
        with zstd.open(path, "rb") as f:
            for line in f:
                if not words or any(word in line for word in words):
                    yield json.loads(line)
    except (zstd.ZstdError, EOFError, ValueError) as problem:
        raise DamagedFile(f"{path.parent.name}/{path.name}: {problem}") from problem


def _current_game(event: dict) -> dict:
    games = (event.get("seriesState") or {}).get("games") or []
    return games[-1] if games else {}


def _players(event: dict) -> Iterator[dict]:
    for team in _current_game(event).get("teams", []):
        yield from team.get("players", [])


def _holding(event: dict) -> dict[str, set[str]] | None:
    """Items per player, or None when this event does not carry a full snapshot."""
    if not event.get("includesFullState"):
        return None
    return {p["id"]: {i["id"] for i in p["inventory"]["items"]} for p in _players(event)}


def _seen(event: dict) -> dict:
    """Where every player was, what their loadout was worth, and who hit someone with what."""
    guns = set()
    if event["type"] == HIT:
        dealt = event["actor"].get("stateDelta", {}).get("round", {}).get("damageDealtSources", [])
        guns = {source["source"]["name"] for source in dealt}
    players = list(_players(event))
    return {
        "where": {p["id"]: (p["position"]["x"], p["position"]["y"]) for p in players if p.get("position")},
        "worth": {p["id"]: p["loadoutValue"] for p in players if "loadoutValue" in p},
        "hit": (event["actor"]["id"], guns),
        "died": event["target"]["id"] if event["type"] in DEATHS else None,
    }


def _slim(event: dict) -> dict:
    """Keep only what we use, so a 250 MB feed does not sit in memory."""
    kind = event["type"]
    if kind == LIVE_START:
        return {"round": event["actor"]["state"], "game": _current_game(event)}
    if kind == ROUND_WON:
        return {"team": event["actor"]["id"], "how": event["actor"]["state"]["round"]["winType"]}
    if kind == ROUND_START:
        return {
            "starts": {
                t["side"]: [(p["position"]["x"], p["position"]["y"]) for p in t["players"] if p.get("position")]
                for t in _current_game(event).get("teams", [])
            }
        }
    if kind == PLANT:
        return {
            "position": event["actor"]["state"]["game"].get("position"),
            "holding": _holding(event),
        }
    if kind == ROUND_ENDED:
        return {"holding": _holding(event)}
    if kind in DEATHS:
        used = event["actor"].get("stateDelta", {}).get("round", {}).get("weaponKills") or {}
        return {"player": event["target"]["id"], "killer": event["actor"]["id"], "id": event["id"], "weapon": next(iter(used), None),
                "killer_at": _stood(event["actor"]), "victim_at": _stood(event["target"])}
    if kind == CAST:
        actor = event["actor"]["state"]
        return {
            "id": event["id"],
            "player": event["actor"]["id"],
            "ability": event["target"]["id"],
            "position": (actor.get("game") or {}).get("position"),
        }
    return {}


def _stood(person: dict) -> tuple[float, float] | None:
    spot = ((person.get("state") or {}).get("game") or {}).get("position")
    return (spot["x"], spot["y"]) if spot else None


def _positions(node: object) -> Iterator[tuple[float, float]]:
    """Every player position anywhere inside an event."""
    if isinstance(node, dict):
        spot = node.get("position")
        if isinstance(spot, dict) and "x" in spot:
            yield spot["x"], spot["y"]
        for value in node.values():
            yield from _positions(value)
    elif isinstance(node, list):
        for value in node:
            yield from _positions(value)


def _note_ground(event: dict, match: Match) -> None:
    game = _current_game(event)
    if "id" in game:
        match.ground[game["id"]].update(
            (int(x // GROUND_CM), int(y // GROUND_CM)) for x, y in _positions(game.get("teams"))
        )


def replay(
    envelopes: Iterable[dict], match: Match, with_ground: bool = False, with_holds: bool = False
) -> list[_Record]:
    """Apply events in order, honouring undos, and return the ones that still stand."""
    kept: list[_Record | None] = []
    open_by_key: dict[tuple, list[int]] = defaultdict(list)
    session = 0
    for envelope in envelopes:
        at = datetime.fromisoformat(envelope["occurredAt"])
        for event in envelope["events"]:
            kind = event["type"]
            if kind == SESSION_START:
                session += 1
            if with_ground:
                _note_ground(event, match)
            if with_holds:
                seen = _seen(event)
                if seen["where"]:
                    kept.append(_Record(SEEN, at, session, _current_game(event).get("id"), seen))
            original = kind.replace("-!", "-", 1)
            if original not in TRACKED:
                continue
            key = (session, envelope["correlationId"], original, event["actor"]["id"], event["target"]["id"])
            if kind == original:
                game_id = event["target"]["id"] if kind == GAME_START else _current_game(event).get("id")
                open_by_key[key].append(len(kept))
                kept.append(_Record(kind, at, session, game_id, _slim(event)))
                continue
            match.undone[original] += 1
            if original == ROUND_WON:
                match.replayed.append(event["target"]["id"].replace("-", " "))
            if open_by_key[key]:
                kept[open_by_key[key].pop()] = None
            elif original != GAME_START:
                match.warnings.append(f"undo without a matching event: {kind}")
            if original == GAME_START:  # the whole map was abandoned
                abandoned = event["target"]["id"]
                kept = [r if r and r.game_id != abandoned else None for r in kept]
    return [r for r in kept if r]


def _build_round(record: _Record) -> Round:
    game, rnd = record.event["game"], record.event["round"]
    low, high = game["map"]["bounds"]["min"], game["map"]["bounds"]["max"]
    players = {}
    for team in game["teams"]:
        for p in team["players"]:
            if p.get("participationStatus") != "active":
                continue  # a substitute on the bench
            position = p.get("position") or {}
            players[p["id"]] = Player(
                id=p["id"],
                name=p["name"],
                team_id=team["id"],
                agent=p["character"]["id"],
                items=frozenset(i["id"] for i in p["inventory"]["items"]),
                x=position.get("x"),
                y=position.get("y"),
            )
    return Round(
        session=record.session,
        game_id=game["id"],
        game_number=game["sequenceNumber"],
        map=game["map"]["name"],
        bounds=(low["x"], low["y"], high["x"], high["y"]),
        number=rnd["sequenceNumber"],
        live_at=record.at,
        sides={t["id"]: t["side"] for t in game["teams"]},
        team_names={t["id"]: t["name"] for t in game["teams"]},
        loadouts={t["id"]: t["loadoutValue"] for t in game["teams"]},
        players=players,
    )


def cast_position(supplement: dict | None, grid: dict | None) -> tuple[float | None, float | None, str]:
    """Best known position of the caster as they cast.

    `interpolated` is only trusted when quality is ok and the player did not jump between the two samples.
    Chamber's Rendezvous fires as he teleports, and the midpoint is a place he never stood.
    """
    if supplement:
        if supplement["quality"] == "ok":
            before, after = supplement.get("frame_before"), supplement.get("frame_after")
            if before and after:
                a, b = before["position"], after["position"]
                seconds = (after["offset_ms"] - before["offset_ms"]) / 1000
                if hypot(b["x"] - a["x"], b["y"] - a["y"]) > JUMP_CM_PER_S * seconds:
                    return a["x"], a["y"], "before a jump"
            p = supplement["interpolated"]["position"]
            return p["x"], p["y"], "interpolated"
        frames = [f for f in (supplement["frame_before"], supplement["frame_after"]) if f]
        nearest = min(frames, key=lambda f: abs(f["offset_ms"]), default=None)
        if nearest and abs(nearest["offset_ms"]) <= NEAR_FRAME_MS:
            return nearest["position"]["x"], nearest["position"]["y"], "nearest frame"
    if grid:
        return grid["x"], grid["y"], "grid"
    return None, None, "none"


def _follow(group: list[_Record], live: int, won: int, rnd: Round) -> list[Hold]:
    return [
        _follow_one(group, live, won, rnd, player, weapon)
        for player in rnd.players.values()
        for weapon in FOLLOWED_WEAPONS
        if weapon in player.items
    ]


def _follow_one(
    group: list[_Record], live: int, won: int, rnd: Round, player: Player, weapon: str
) -> Hold:
    """Follow one round-start holder until they die, the round is won, or the weapon is gone.

    `live` and `won` are positions in `group`. Order decides, not clock time, because events can share one.
    """
    first = max(live - 1, 0)  # an event's positions sit just before it
    end, ended = won, "round won"
    proof = last_seen = live  # proof: the last event that shows they had the weapon
    worth = None
    for i, r in enumerate(group[first:], first):
        gone_since = None
        if r.type in DEATHS and r.event["player"] == player.id:
            if i < won:
                end, ended = i, "died"
            break
        if r.type == SEEN and r.at >= rnd.live_at and player.id in r.event["where"]:
            # Dying empties the loadout too; the death itself is the next record.
            now = worth if r.event["died"] == player.id else r.event["worth"].get(player.id, worth)
            if weapon == "operator" and worth is not None and worth - now >= OPERATOR_GONE:
                gone_since = last_seen
            worth, last_seen = now, i
            who, guns = r.event["hit"]
            if who == player.id and weapon in guns:
                proof = i
            elif who == player.id and guns & PRIMARIES:
                gone_since = proof if gone_since is None else gone_since
        if i > live and r.type in (PLANT, ROUND_ENDED) and r.event["holding"] is not None:
            if weapon in r.event["holding"].get(player.id, ()):
                proof = i
            else:
                gone_since = proof
        if gone_since is not None:
            if gone_since < won and not (r.type == SEEN and i > won):  # a swap after the win is not ours
                end, ended = gone_since, "weapon gone"
            break
        if i > live and r.type == ROUND_ENDED:
            break
    seen = [
        ((r.at - rnd.live_at).total_seconds(), *r.event["where"][player.id])
        for r in group[first : end + 1]
        if r.type == SEEN and r.at >= rnd.live_at and player.id in r.event["where"]
    ]
    on = tuple(dict.fromkeys(s for s in seen if on_map(s[1], s[2], rnd.bounds)))
    return Hold(player.id, player.team_id, weapon, (group[end].at - rnd.live_at).total_seconds(), ended, on)


def _squares(group: list[_Record], live: int, won: int, rnd: Round) -> set[tuple[str, str, int, int]]:
    """Where each player was at any event while alive, up to the one that won the round. No event nearby means no square, not that nobody was there."""
    out = {(p.id, "setup", p.x, p.y) for p in rnd.players.values() if p.x is not None}
    gone: set[str] = set()
    for r in group[max(live - 1, 0) : won]:
        if r.type in DEATHS:
            gone.add(r.event["player"])
        if r.type != SEEN or r.at < rnd.live_at:
            continue
        seconds = (r.at - rnd.live_at).total_seconds()
        part = next(name for end, name in PARTS if seconds < end)
        out |= {(who, part, x, y) for who, (x, y) in r.event["where"].items() if who in rnd.players and who not in gone and who != r.event["died"]}
    return {(who, part, int(x // GROUND_CM), int(y // GROUND_CM)) for who, part, x, y in out if on_map(x, y, rnd.bounds)}


def _add_deaths(group: list[_Record], won: int, rnd: Round, match: Match) -> None:
    """Kills and other deaths in one round, in the order they happened."""
    for i, record in enumerate(group):
        if record.type not in DEATHS:
            continue
        e = record.event
        killer, victim = rnd.players.get(e["killer"]), rnd.players.get(e["player"])
        if killer is None or victim is None:
            match.warnings.append(f"a kill by or of a player not in round {rnd.number}: {e['killer']} and {e['player']}")
        elif record.type != KILL or killer.team_id == victim.team_id:
            rnd.other_deaths.append((victim.id, OTHER_DEATHS.get(record.type, "team")))
        else:
            spots = [at if at and on_map(*at, rnd.bounds) else None for at in (e["killer_at"], e["victim_at"])]
            rnd.kills.append(Kill(e["id"], (record.at - rnd.live_at).total_seconds(), "after" if i > won else "live",
                                  killer.id, victim.id, e["weapon"], not rnd.kills, *spots))


def _split_rounds(records: list[_Record]) -> Iterator[list[_Record]]:
    """Group records from one round start to the next."""
    group: list[_Record] = []
    for record in records:
        if record.type in (ROUND_START, GAME_START):
            if group:
                yield group
            group = []
        if record.type != GAME_START:
            group.append(record)
    if group:
        yield group


def build(
    series_id: str,
    envelopes: Iterable[dict],
    supplements: dict[str, dict],
    with_ground: bool = False,
    with_holds: bool = False,
) -> Match:
    match = Match(series_id)
    for group in _split_rounds(replay(envelopes, match, with_ground, with_holds)):
        live = next((r for r in group if r.type == LIVE_START), None)
        casts = [r for r in group if r.type == CAST]
        if live is None:
            if casts:
                match.warnings.append(f"{len(casts)} casts in a round that never went live")
            continue
        rnd = _build_round(live)
        rnd.start_spots = next((r.event["starts"] for r in group if r.type == ROUND_START), {})
        won_at = inf
        for i, record in enumerate(group):
            if record.type == ROUND_WON:
                rnd.winner, rnd.win_type, won_at = record.event["team"], record.event["how"], i
            if i > won_at:
                continue  # a plant after the round was won decides nothing, so it is not counted
            if record.type in (PLANT, TEAM_PLANT):
                rnd.planted = True
            if record.type == PLANT and record.event["position"]:
                rnd.planted_at = record.event["position"]["x"], record.event["position"]["y"]
        if rnd.winner is None:
            match.no_winner.append(rnd)
            match.warnings.append(
                f"{rnd.map} round {rnd.number} had no winner and is not counted ({len(casts)} casts in it)"
            )
            continue
        match.rounds.append(rnd)
        live_index = group.index(live)
        rnd.ended = (group[won_at].at - rnd.live_at).total_seconds()
        if with_holds:
            rnd.holds = _follow(group, live_index, won_at, rnd)
            rnd.seen = _squares(group, live_index, won_at, rnd)
        _add_deaths(group, won_at, rnd, match)
        for i, record in enumerate(group):
            if record.type != CAST:
                continue
            c = record.event
            player = rnd.players.get(c["player"])
            if player is None:
                match.warnings.append(f"cast by a player not in round {rnd.number}: {c['player']}")
                continue
            x, y, source = cast_position(supplements.get(c["id"]), c["position"])
            match.casts.append(
                Cast(
                    event_id=c["id"],
                    game_id=rnd.game_id,
                    map=rnd.map,
                    round=rnd.number,
                    team_id=player.team_id,
                    side=rnd.sides[player.team_id],
                    player_id=player.id,
                    player=player.name,
                    agent=player.agent,
                    ability=c["ability"],
                    seconds=(record.at - rnd.live_at).total_seconds(),
                    phase="setup" if i < live_index else "after" if i > won_at else "live",
                    x=x,
                    y=y,
                    position_from=source,
                )
            )
    _clip_ground(match)
    return match


def on_map(x: float, y: float, bounds: tuple[float, float, float, float]) -> bool:
    """False for stray positions far outside the map.

    The feed's bounds are not exact: on Summit, real play goes 0.2 map widths past them. Strays sit at
    least 3.6 widths away (131 matches measured), so we allow one full width.
    """
    x0, y0, x1, y1 = bounds
    w, h = x1 - x0, y1 - y0
    return x0 - w <= x <= x1 + w and y0 - h <= y <= y1 + h


def near_map(
    cells: set[tuple[int, int]], bounds: tuple[float, float, float, float]
) -> set[tuple[int, int]]:
    """Drop stray positions, which would shrink the drawing."""
    in_cells = tuple(v / GROUND_CM for v in bounds)
    return {(x, y) for x, y in cells if on_map(x, y, in_cells)}


def _clip_ground(match: Match) -> None:
    for r in {r.game_id: r for r in match.rounds}.values():
        match.ground[r.game_id] = near_map(match.ground[r.game_id], r.bounds)


def read_match(
    data: Path, series_id: str, with_ground: bool = False, with_holds: bool = False
) -> Match:
    extra = data / "val-ability-supplements" / f"{series_id}.jsonl.zst"
    supplements = (
        {c["grid_event_id"]: c for c in stream(extra) if c["in_grid"]} if extra.is_file() else {}
    )
    # The ground and weapon holders use positions from every event, so they need every line.
    needed = () if with_ground or with_holds else NEEDED_TEXT
    feed = stream(data / "val" / f"events_{series_id}_grid.jsonl.zst", needed)
    return build(series_id, feed, supplements, with_ground, with_holds)
