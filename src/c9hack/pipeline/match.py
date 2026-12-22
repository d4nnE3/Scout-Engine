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
from math import inf
from pathlib import Path

ROUND_START = "game-started-round"
LIVE_START = "round-ended-freezetime"
ROUND_WON = "team-won-round"
CAST = "player-used-ability"
PLANT = "player-completed-plantBomb"
GAME_START = "series-started-game"
SESSION_START = "grid-started-feed"
TRACKED = {ROUND_START, LIVE_START, ROUND_WON, CAST, PLANT, GAME_START}
# Event types as they appear in the raw text, with their undo forms ("player-!used-ability").
NEEDED_TEXT = tuple(
    f'"{form}"' for kind in sorted(TRACKED) for form in (kind, kind.replace("-", "-!", 1))
) + (f'"{SESSION_START}"',)

GROUND_CM = 150
NEAR_FRAME_MS = 500  # the supplement's own limit for a usable movement sample


@dataclass(frozen=True)
class Player:
    id: str
    name: str
    team_id: str
    agent: str
    items: frozenset[str]  # held when the round went live; the feed has no purchase event
    x: float | None
    y: float | None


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
    planted_at: tuple[float, float] | None = None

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
    position_from: str  # interpolated, nearest frame, or grid


@dataclass
class Match:
    series_id: str
    rounds: list[Round] = field(default_factory=list)
    casts: list[Cast] = field(default_factory=list)
    undone: Counter[str] = field(default_factory=Counter)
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
    with zstd.open(path, "rb") as f:
        for line in f:
            if not words or any(word in line for word in words):
                yield json.loads(line)


def _current_game(event: dict) -> dict:
    games = (event.get("seriesState") or {}).get("games") or []
    return games[-1] if games else {}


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
        return {"position": event["actor"]["state"]["game"].get("position")}
    if kind == CAST:
        actor = event["actor"]["state"]
        return {
            "id": event["id"],
            "player": event["actor"]["id"],
            "ability": event["target"]["id"],
            "position": (actor.get("game") or {}).get("position"),
        }
    return {}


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


def replay(envelopes: Iterable[dict], match: Match, with_ground: bool = False) -> list[_Record]:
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
    """Best known caster position. `interpolated` is only trusted when quality is ok."""
    if supplement:
        if supplement["quality"] == "ok":
            p = supplement["interpolated"]["position"]
            return p["x"], p["y"], "interpolated"
        frames = [f for f in (supplement["frame_before"], supplement["frame_after"]) if f]
        nearest = min(frames, key=lambda f: abs(f["offset_ms"]), default=None)
        if nearest and abs(nearest["offset_ms"]) <= NEAR_FRAME_MS:
            return nearest["position"]["x"], nearest["position"]["y"], "nearest frame"
    if grid:
        return grid["x"], grid["y"], "grid"
    return None, None, "none"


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
    series_id: str, envelopes: Iterable[dict], supplements: dict[str, dict], with_ground: bool = False
) -> Match:
    match = Match(series_id)
    for group in _split_rounds(replay(envelopes, match, with_ground)):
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


def near_map(
    cells: set[tuple[int, int]], bounds: tuple[float, float, float, float]
) -> set[tuple[int, int]]:
    """Drop stray positions, which would shrink the drawing.

    The feed's bounds are not exact: on Summit, real play goes 0.2 map widths past them. Strays sit at
    least 3.6 widths away (131 matches measured), so we allow one full width.
    """
    x0, y0, x1, y1 = (v / GROUND_CM for v in bounds)
    w, h = x1 - x0, y1 - y0
    return {(x, y) for x, y in cells if x0 - w <= x <= x1 + w and y0 - h <= y <= y1 + h}


def _clip_ground(match: Match) -> None:
    for r in {r.game_id: r for r in match.rounds}.values():
        match.ground[r.game_id] = near_map(match.ground[r.game_id], r.bounds)


def read_match(data: Path, series_id: str, with_ground: bool = False) -> Match:
    extra = data / "val-ability-supplements" / f"{series_id}.jsonl.zst"
    supplements = (
        {c["grid_event_id"]: c for c in stream(extra) if c["in_grid"]} if extra.is_file() else {}
    )
    # Drawing the ground uses positions from every event, so it needs every line.
    needed = () if with_ground else NEEDED_TEXT
    feed = stream(data / "val" / f"events_{series_id}_grid.jsonl.zst", needed)
    return build(series_id, feed, supplements, with_ground)
