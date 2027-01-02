"""Suggested placements for the What If board: where our side could stand, and what it could use, against what is on the board.

The app counts first: spots where each agent was seen in past rounds, and how many of those rounds that side won. The AI may only pick from that
list and say what each agent does there. So a suggestion always names a real spot with its count, whoever picked it.

The coach's slider only changes the order the spots are taken in, toward fewer first fights or more. Plan B keeps the agents and moves them, counted in
rounds where the opponent did not do what is on the board.
"""

import json
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.board import OTHER, Piece, Rounds, needs, strictest
from c9hack.analysis.report import TOKEN, claims
from c9hack.analysis.tells import ENOUGH_ROUNDS, wilson_low
from c9hack.analysis.whatif import FIVE
from c9hack.analysis.wording import nice

AGENTS, SPOTS, CASTS = 10, 4, 4  # how many of each the AI may choose from: agents, then spots and casts for each of them
MOST_CASTS = FIVE  # one for each agent
LONGEST = 110  # characters in what one agent does
RISKS = (-2, -1, 0, 1, 2)  # the slider's stops, from safe to risky. 0 is the order without it
May = Callable[[set[str], str], bool]  # whether an agent can join a team. `roster.may_join` says no to one the coach's five cannot play
NARROWED = 2  # spots an agent keeps for the AI to choose from when the slider is off its middle


def anyone(team: set[str], agent: str) -> bool:
    return True


@dataclass(frozen=True)
class Spot:
    """One thing our side did in past rounds, and how those rounds went."""

    kind: str  # "seen" or "cast"
    agent: str
    ability: str
    zone: int
    won: int
    of: int
    wider: bool = False  # counted in less similar rounds than the rest, because too few of the closest ones had it
    fights: int = 0  # for a place: rounds in which this agent got, or was, the first kill from this part of the round on
    stays: bool = False  # in plan B: there was nowhere else to go


def played(r: Rounds, side: str, pool: int) -> Counter:
    return Counter({key[2]: n for key, rounds in r.has.items() if key[:2] == (side, "played") and (n := (rounds & pool).bit_count())})


def free(pieces: list[Piece]) -> tuple[set[str], set[str], int]:
    """Our agents on the board, those of them that already stand somewhere, and how many more could join."""
    ours = [p for p in pieces if not p.theirs and p.agent]
    team = {p.agent for p in ours}
    return team, {p.agent for p in ours if p.kind == "seen"}, FIVE - len(team)


def spots(r: Rounds, side: str, part: str, pool: int, pieces: list[Piece], may: May = anyone) -> list[Spot]:
    """What our side could do, most used first. `side` is the opponent's. Anything seen in fewer than 10 of these rounds is left out, and so is anything
    that won less often than our side normally does: every round on this map and side that got this far."""
    ours, (team, placed, seats) = OTHER[side], free(pieces)
    won, common = r.has.get((ours, "won"), 0), played(r, ours, pool)
    agents = [*sorted(team), *([a for a, _ in sorted(common.items(), key=lambda kv: (-kv[1], kv[0])) if a not in team and may(team, a)][:AGENTS] if seats else [])]
    every = r.reached[part]
    usual, all_of = (every & won).bit_count(), every.bit_count()
    there = {(p.agent, p.ability) for p in pieces if not p.theirs and p.kind == "cast"}
    found: dict[tuple[str, str], list[Spot]] = {}
    for key, rounds in r.has.items():
        whose, what, *rest = key
        if whose != ours or what not in ("seen", "cast"):
            continue
        agent, ability, when, zone = rest if what == "cast" else (rest[0], "", *rest[1:])
        n = (rounds & pool).bit_count()
        if when != part or agent not in agents or n < ENOUGH_ROUNDS or (what == "seen" and agent in placed) or (ability and (ability not in GROUP_OF or (agent, ability) in there)):
            continue
        if (good := (rounds & pool & won).bit_count()) * all_of >= usual * n:
            fights = (rounds & pool & r.has.get((ours, "fought", agent, part), 0)).bit_count() if what == "seen" else 0
            found.setdefault((what, agent), []).append(Spot(what, agent, ability, zone, good, n, fights=fights))
    return [s for what, most in (("seen", SPOTS), ("cast", CASTS)) for agent in agents
            for s in sorted(found.get((what, agent), []), key=lambda s: (-s.of, s.zone, s.ability))[:most]]


def usual_team(r: Rounds, side: str, pool: int, team: set[str], may: May = anyone) -> list[str]:
    """The five agents our side played together most, of those that include the ones already chosen and may all be played."""
    ours = OTHER[side]
    has = {key[2]: rounds & pool for key, rounds in r.has.items() if key[:2] == (ours, "played")}
    fives = Counter(five for i in range(pool.bit_length()) if pool >> i & 1 and team <= (five := frozenset(a for a, rounds in has.items() if rounds >> i & 1)))
    return next((sorted(five) for five, _ in sorted(fives.items(), key=lambda kv: (-kv[1], sorted(kv[0]))) if all_may(team, five, may)), sorted(team))


def all_may(team: set[str], five: Iterable[str], may: May) -> bool:
    """Whether the rest of a five can join one after another. The order makes no difference."""
    team = set(team)
    for agent in sorted(set(five) - team):
        if not may(team, agent):
            return False
        team.add(agent)
    return True


def closest(r: Rounds, side: str, team: str, part: str, pieces: list[Piece]) -> list[int]:
    """Rounds by how much they share with the board, as bits, the most alike first. Each entry holds the ones before it, and the last holds every round.

    A round gets a point for this opponent and one for each different thing a piece asks for: the agent is played, the ability is cast, it is in that place.
    `similar` in board.py drops the pieces too few rounds share. Here every piece counts, so a full board still says something.
    """
    asks = {(side, "team", team)} | {(side if p.theirs else OTHER[side], *ask) for p in pieces for ask in needs(p, part) if ask}
    shared = [r.reached[part]]  # shared[n]: rounds with at least n points
    for ask in asks:
        rounds = r.has.get(ask, 0)
        shared = [every | (fewer & rounds) for every, fewer in zip([*shared, 0], [0, *shared], strict=True)]
    return [rounds for i, rounds in enumerate(shared) if rounds and rounds not in shared[i + 1:]][::-1]


def options(r: Rounds, side: str, team: str, part: str, pieces: list[Piece], may: May = anyone) -> tuple[list[Spot], list[str], list[int]]:
    """What can be suggested, the usual five, and the rounds both come from: the fewest and most alike in which all of those five have somewhere to stand.

    The wider sets of rounds come after those.
    """
    (chosen, placed, _), pools = free(pieces), closest(r, side, team, part, pieces)
    for i, pool in enumerate(pools):
        found, five = spots(r, side, part, pool, pieces, may), usual_team(r, side, pool, chosen, may)
        if len(five) == FIVE and set(five) <= placed | {s.agent for s in found if s.kind == "seen"}:
            break
    return found, five, pools[i:]


def order(risk: int) -> Callable[[Spot], tuple]:
    """Best first: the low end of the 95% Wilson interval for rounds won. Each stop of the slider adds or takes away half the share of first fights."""
    return lambda s: (-(wilson_low(s.won, s.of) + risk / 2 * s.fights / s.of), s.agent, s.zone, s.ability)


def narrowed(found: list[Spot], risk: int) -> list[Spot]:
    """What the AI may choose from. Off the middle, each agent keeps only the spots that rank highest there, so the slider counts whoever picks."""
    if not risk:
        return found
    seats = Counter()
    keep = {s for s in sorted((s for s in found if s.kind == "seen"), key=order(risk)) if seats.update([s.agent]) or seats[s.agent] <= NARROWED}
    return [s for s in found if s.kind != "seen" or s in keep]


def by_count(r: Rounds, side: str, part: str, pools: list[int], found: list[Spot], pieces: list[Piece], five: list[str], risk: int = 0, may: May = anyone) -> list[tuple[Spot, str]]:
    """The version without AI: the usual five, each where that side did best, then one ability for each. `order` says what best is.

    Two agents share a zone only when one has nowhere else, and another agent joins only when one of the five has no spot at all.
    An ability must have been cast in 10 rounds in which the agent also stood in its zone. When the closest rounds have none, wider ones are tried in turn.
    """
    team, placed, _ = free(pieces)
    stands = {p.agent: p.zone for p in pieces if not p.theirs and p.kind == "seen"}
    rank = order(risk)
    out, best = [], sorted(found, key=rank)
    for fits in (lambda s: s.agent in five and s.zone not in stands.values(), lambda s: s.agent in five, lambda s: s.zone not in stands.values()):
        for s in best:
            if s.kind == "seen" and s.agent not in placed and len(team | {s.agent}) <= FIVE and (s.agent in team or may(team, s.agent)) and fits(s):
                team, placed = team | {s.agent}, placed | {s.agent}
                stands[s.agent] = s.zone
                out.append((s, ""))
    busy = {p.agent for p in pieces if not p.theirs and p.kind == "cast"}
    for i, pool in enumerate(pools):
        if busy >= set(stands):
            break
        for s in sorted(spots(r, side, part, pool, pieces, may) if i else found, key=rank):
            if s.kind == "cast" and s.agent in stands and s.agent not in busy and together(r, side, part, pool, s, stands[s.agent]) >= ENOUGH_ROUNDS:
                busy.add(s.agent)
                out.append((replace(s, wider=i > 0), ""))
    return out


def together(r: Rounds, side: str, part: str, pool: int, cast: Spot, zone: int) -> int:
    """Rounds in which the agent both made this cast and was seen in this zone, so nobody is told to cast from across the map."""
    ours = OTHER[side]
    return (pool & r.has.get((ours, "cast", cast.agent, cast.ability, part, cast.zone), 0) & r.has.get((ours, "seen", cast.agent, part, zone), 0)).bit_count()


# ---- plan B: the same agents somewhere else, for when the opponent does something else

def otherwise(r: Rounds, part: str, side: str, pieces: list[Piece]) -> int:
    """Rounds, as bits, in which the opponent played the agents on the board but did nothing the coach placed for them. All rounds when nothing was placed."""
    rounds = r.reached[part]
    for p in (p for p in pieces if p.theirs):
        if p.agent:
            rounds &= r.has.get((side, "played", p.agent), 0)
        if p.kind != "agent":
            rounds &= ~r.has.get((side, *strictest(p, part)), 0)
    return rounds


def plan_b(r: Rounds, side: str, team: str, part: str, pieces: list[Piece], plan_a: list[Spot], risk: int = 0, may: May = anyone) -> list[tuple[Spot, str]]:
    """Plan A's agents, each in another place, because agents are fixed for the whole map. Empty when nobody could stand anywhere else.

    It uses the most alike of the other rounds in which each of them has another counted place. One without any stays, and the rest avoid its place.
    """
    was = {s.agent: s for s in plan_a if s.kind == "seen"}
    left, kept = otherwise(r, part, side, pieces), [p for p in pieces if not p.theirs or p.kind == "agent"]
    pools = list(dict.fromkeys(some for pool in closest(r, side, team, part, kept) if (some := pool & left)))
    for i, pool in enumerate(pools):
        found = [s for s in spots(r, side, part, pool, pieces, may) if s.agent in was and (s.kind != "seen" or s.zone != was[s.agent].zone)]
        if {s.agent for s in found if s.kind == "seen"} == set(was):
            break
    moves = {s.agent for s in found if s.kind == "seen"} if pools else set()
    if not moves:
        return []
    stays = [replace(s, stays=True) for agent, s in was.items() if agent not in moves]
    around = [*pieces, *(Piece(False, "seen", s.agent, zone=s.zone) for s in stays)]
    return [*by_count(r, side, part, pools[i:], found, around, sorted(was), risk, may), *((s, "") for s in stays)]  # who moves comes first


def switch_when(pieces: list[Piece], place: Callable[[int], str]) -> str:
    """When to change to plan B, in one line: when what the coach placed for the opponent does not happen."""
    theirs = [p for p in pieces if p.theirs and p.kind != "agent"]
    if len(theirs) != 1:
        return "Switch if they do none of what you placed." if theirs else "Switch if they read Plan A."
    p, who = theirs[0], nice(theirs[0].agent) if theirs[0].agent else ""
    if p.kind == "cast":
        return f"Switch if {who}'s {nice(p.ability)} does not come from {place(p.zone)}." if p.zone else f"Switch if {who} does not use {nice(p.ability)}."
    return {"seen": f"Switch if {who} is not at {place(p.zone) if p.zone else ''}.", "hold": f"Switch if no Operator is at {place(p.zone) if p.zone else ''}.",
            "operator": f"Switch if {who or 'nobody'} has {'no' if who else 'an'} Operator.", "buy": f"Switch if it is not their {p.buy.lower()}."}[p.kind]


# ---- the version with AI

SYSTEM = f"""You help a professional VALORANT coach set up a round. You get the situation, and a numbered list of options for the coach's own side. \
Each option is a place where that agent stood, or cast something from, in past rounds, with how many of those rounds that side won.

Pick a setup that works together against what the opponent does:
- Pick from the options by ID only. One "stands at" option for each agent, and at most {MOST_CASTS} "casts" options, only for agents who are on the board or whom you place.
- Fill the open seats, or as many as the options allow, with a sensible mix of roles. "usual_five" is a team that is really played here.
- Cover each other: spread out, but keep every agent close enough for a teammate to trade.
- "job" says what that agent does there in one short order, such as "Flash over the wall, then swing with Jett." Be concrete. Under {LONGEST - 20} characters.

Rules, which are checked by a program:
- Never write a number, a percentage or a count in "job". The app shows the counts.
- The data says where an ability was cast from, not where it went. Never write "landed", "bought", "caused" or "guarantees".
- A higher count of wins does not prove the spot is why they won. Use it as a hint and judge the setup as a whole."""

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["picks"],
    "properties": {"picks": {"type": "array", "minItems": 1, "maxItems": FIVE + MOST_CASTS, "items": {
        "type": "object", "additionalProperties": False, "required": ["id", "job"], "properties": {"id": {"type": "string"}, "job": {"type": "string"}}}}},
}


def message(found: list[Spot], pieces: list[Piece], five: list[str], map_name: str, side: str, when: str, habits: list[str], place: Callable[[int], str]) -> str:
    """Exactly what is sent: map, agent, ability and place names with counts. No team or player names, dates, coordinates or rounds. `side` is the opponent's."""
    def said(p: Piece) -> str:
        thing = " ".join(filter(None, [nice(p.agent) if p.agent else "", nice(p.ability) if p.ability else "", "Operator" if p.kind in ("operator", "hold") else "", p.buy]))
        return thing + (f" at {place(p.zone)}" if p.zone else "")

    team, _, seats = free(pieces)
    return json.dumps({
        "map": map_name.capitalize(), "part_of_the_round": when, "coach_side": "defense" if side == "attacker" else "attack",
        "opponent_on_the_board": [said(p) for p in pieces if p.theirs], "opponent_habits_now": habits,
        "coach_on_the_board": [said(p) for p in pieces if not p.theirs], "open_seats": seats, "usual_five": [nice(a) for a in five],
        "options": [{"id": f"p{n}", "agent": nice(s.agent), "does": f"casts {nice(s.ability)} from" if s.ability else "stands at", "place": place(s.zone), "rounds_won": f"{s.won}/{s.of}"}
                    for n, s in enumerate(found, 1)],
    }, ensure_ascii=False, indent=1)


def check(answer: object, found: list[Spot], pieces: list[Piece], place: Callable[[int], str]) -> list[str]:
    """What is wrong with the AI's picks. An empty list means they may be shown."""
    picks = answer.get("picks") if isinstance(answer, dict) else None
    if not isinstance(picks, list) or not picks or not all(isinstance(p, dict) and set(p) == {"id", "job"} and all(isinstance(v, str) for v in p.values()) for p in picks):
        return ['The answer needs a list called "picks", and each pick an "id" and a "job".']
    by_id = {f"p{n}": s for n, s in enumerate(found, 1)}
    if unknown := sorted({p["id"] for p in picks} - set(by_id)):
        return [f"There is no option called {', '.join(unknown)}."]
    wrong, (team, placed, _) = [], free(pieces)
    chosen = [by_id[p["id"]] for p in picks]
    stand, cast = ([s for s in chosen if s.kind == kind] for kind in ("seen", "cast"))
    if len({p["id"] for p in picks}) < len(picks) or len({s.agent for s in stand}) < len(stand):
        wrong.append("Give each agent one place, and use each option once.")
    if len(team | {s.agent for s in stand}) > FIVE:
        wrong.append(f"A side has {FIVE} agents.")
    if len(cast) > MOST_CASTS:
        wrong.append(f"Pick at most {MOST_CASTS} casts.")
    if lost := sorted({nice(s.agent) for s in cast} - {nice(a) for a in team | placed | {s.agent for s in stand}}):
        wrong.append(f"{', '.join(lost)} would cast something but is not placed.")
    if not stand and not placed:
        wrong.append("Place at least one agent.")
    for p in picks:
        words = p["job"]
        for name in sorted({place(s.zone) for s in found}, key=len, reverse=True):  # a place we have no name for is "Zone 12"
            words = words.replace(name, " ")
        wrong += [f"{p['id']}: {claim}" for claim in claims("recommendation", words)]
        if not p["job"].strip() or len(p["job"]) > LONGEST or TOKEN.search(p["job"]):
            wrong.append(f"{p['id']}: write one short order, under {LONGEST} characters, without IDs.")
    return wrong


def finish(picks: list[tuple[Spot, str]], place: Callable[[int], str], who: dict[str, str] | None = None) -> list[dict]:
    """The picks as the page draws them, agents first. `who` names the coach's player on each agent, when a five was chosen."""
    return [{"kind": "c" if s.ability else "s", "agent": s.agent, "ability": s.ability, "zone": s.zone, "name": " ".join(filter(None, [nice(s.agent), s.ability and nice(s.ability)])),
             "place": place(s.zone), "won": s.won, "of": s.of, "fights": None if s.ability else s.fights, "wider": s.wider, "stays": s.stays, "job": job.strip()} | ({"player": who.get(s.agent, "")} if who is not None else {}) for s, job in sorted(picks, key=lambda p: p[0].kind != "seen")]
