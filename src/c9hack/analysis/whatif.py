"""The What If page: read a board from the address, find similar rounds, and say what happened in them.

An event is shown as a rate only when the board beat the normal rate for it in our test. Otherwise the page shows the normal rate and says so.
"""

from collections.abc import Callable
from dataclasses import dataclass

from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.board import BUYS, EVENTS, OTHER, PARTS, SITES, Count, Piece, Rounds, Similar, events, likeliest, likely, next_casts, pull, similar
from c9hack.analysis.tells import ENOUGH_ROUNDS
from c9hack.analysis.wording import WHEN, day, nice

FIVE = 5  # agents a side
MOST = 24  # pieces on a board
CODES = {"a": "agent", "s": "seen", "c": "cast", "o": "operator", "h": "hold", "b": "buy"}
UNTESTED = 40.0  # how strongly to pull when this league was never tested. Nothing is shown as a prediction then.


class BadBoard(ValueError):
    """The board in the address cannot be read."""


def read(text: str, zones: set[int], kits: dict[str, list[str]]) -> list[Piece]:
    """Pieces from the address: side, kind, agent (or buy level), ability, zone, then where to draw it, which only the page uses.

    "t:c:viper:toxic-screen:12:3400:-1200;o:s:sova::3:900:50;t:b:Full buy"
    """
    out: list[Piece] = []
    for part in filter(None, text.split(";")):
        side, kind, what, ability, zone, *_ = [*part.split(":"), "", "", "", "", ""]
        kind = CODES.get(kind, "")
        if side not in ("t", "o") or not kind:
            raise BadBoard(part)
        if kind == "buy":
            if what not in BUYS:
                raise BadBoard(part)
            piece = Piece(side == "t", kind, buy=what)
        else:
            placed, anyone = kind in ("seen", "cast", "hold") and (kind, zone) != ("cast", "0"), kind == "hold" or (kind == "operator" and not what)
            if (what if kind == "hold" else what not in kits and not anyone) or (kind == "cast" and ability not in kits[what]) or (placed and (not zone.isdecimal() or int(zone) not in zones)):
                raise BadBoard(part)
            piece = Piece(side == "t", kind, what, ability if kind == "cast" else "", int(zone) if placed else 0)  # zone 0: cast from anywhere
        if piece not in out:
            out.append(piece)
    sensible(out)
    return out


def sensible(pieces: list[Piece]) -> None:
    """A board that could be one round: five agents a side, each in one place, and one buy level a team."""
    for theirs in (True, False):
        mine = [p for p in pieces if p.theirs == theirs]
        seen = [p.agent for p in mine if p.kind == "seen"]
        if len({p.agent for p in mine if p.agent}) > FIVE or len(set(seen)) < len(seen) or sum(p.kind == "buy" for p in mine) > 1:
            raise BadBoard(f"A side can have {FIVE} agents, each in one place, and one buy level")
    if len(pieces) > MOST:
        raise BadBoard("There are too many pieces on the board")


def in_words(pieces: list[Piece], steps: tuple[int, ...], place: Callable[[int], str]) -> dict[str, list[str]]:
    """What was matched and what was left out, in the words the page uses."""
    matched, ignored = [], []
    ends = {"seen": 2, "operator": 2, "agent": 1, "cast": 3}  # the step at which a piece no longer asks for its agent
    kept = {(p.theirs, p.agent) for p, step in zip(pieces, steps, strict=True) if p.agent and step < ends[p.kind]}
    closer = {(p.theirs, p.agent) for p, step in zip(pieces, steps, strict=True) if p.agent and step < ends[p.kind] - 1}  # matched by more than being played
    for p, step in zip(pieces, steps, strict=True):
        who = "their" if p.theirs else "our"
        thing, where = f"{who} {nice(p.agent)}" if p.agent else who, place(p.zone) if p.zone else ""
        if p.kind == "hold" or (p.kind == "operator" and not p.agent):
            gun = [f"{who} Operator seen at {where}", f"{who} side having an Operator"][p.kind == "operator" :]
            matched += gun[step : step + 1]
            ignored += [f"where {who} Operator was seen", f"{who} Operator"][p.kind == "operator" :][step - 1 : step] if step else []
            continue
        if p.kind == "buy":
            (ignored if step else matched).append(f"{who} buy level: {p.buy.lower()}")
            continue
        ability = f"{thing} {nice(p.ability)}" if p.ability else ""
        said = {"seen": [f"{thing} seen at {where}"], "cast": [f"{ability} from {where}", f"{ability}, from anywhere"],
                "operator": [f"{thing} with an Operator"], "agent": []}[p.kind]
        left_out = {"seen": [f"where {thing} was seen"], "cast": [f"where {ability} came from", ability], "operator": [f"{thing}'s Operator"], "agent": []}[p.kind]
        full = [*said, f"{thing} being played"]
        if step < len(full) and not (step == len(said) and (p.theirs, p.agent) in closer):
            matched.append(full[step])
        if step > len(left_out):  # the agent was dropped too, unless another piece still asks for it
            ignored += left_out[-1:] if (p.theirs, p.agent) in kept else [thing]
        elif step > (p.kind == "cast" and not p.zone):
            ignored.append(left_out[step - 1])
    return {"matched": list(dict.fromkeys(matched)), "ignored": list(dict.fromkeys(ignored))}


@dataclass(frozen=True)
class Tested:
    """What our test found for this league: how strongly to pull, and where the board beat the normal rate."""

    found: dict | None  # boards of agents and abilities
    buys: dict | None = None  # boards of buy levels, never tried with last season added

    def of(self, pieces: list[Piece]) -> "Tested":
        """The test that tried boards of this shape. When none did, it holds nothing and no rate of the board's own may be shown."""
        if pieces and all(p.kind == "buy" for p in pieces):
            return Tested(self.buys)
        return Tested(self.found if self.covers(pieces) else None)

    def strength(self, event: str) -> float:
        return self.found["strength"][event] if self.found else UNTESTED

    @staticmethod
    def covers(pieces: list[Piece]) -> bool:
        """Whether our test of agents and abilities tried boards of this shape. These are the shapes `board_test.boards` makes, so change both together:
        one ability of theirs, alone or with one of their agents; or one or two of their pieces and one of our agents. All in a place."""
        if not all(p.kind in ("seen", "cast") and p.zone for p in pieces):
            return False
        theirs, ours = ([p.kind for p in pieces if p.theirs == who] for who in (True, False))
        return sorted(theirs) in (["cast"], ["cast", "seen"]) if not ours else ours == ["seen"] and len(theirs) in (1, 2)

    def tried(self, event: str) -> bool:
        return bool(self.found and event in self.found["strength"])

    def helped(self, event: str, part: str) -> bool:
        return bool(self.found and self.found["events"].get(event, {}).get(part, {}).get("helped"))

    def where(self) -> dict[str, list[str]]:
        return {event: [part for part in PARTS if self.helped(event, part)] for event in EVENTS}

    def summary(self) -> dict | None:
        """For the page: which events the board helped with, in which parts, and on how many matches."""
        if not self.found:
            return None
        rows = self.found["events"]
        return {"from": self.found["test_from"], "matches": max((x["matches"] for parts in rows.values() for x in parts.values()), default=0),
                "helped": self.where(), "scores": rows,
                "buys": self.buys and {"helped": Tested(self.buys).where(), "by_vote": self.buys["by_vote"]}}


def shown(c: Count, event: str, part: str, tested: Tested, matches: Callable[[int], int]) -> dict:
    """One rate with everything a coach needs to judge it. `rate` is the board's own only when `uses` says so.

    `tested` is the test that tried boards like this one. Where none did, we cannot say if the board helps.
    """
    out = {"k": c.k, "n": c.n, "matches": matches(c.rounds), "normal": {"k": c.normal_k, "n": c.normal_n}}
    if c.normal_n:
        low, high = likely(c.normal_k, c.normal_n, 0, 0)
        out["normal"] |= {"rate": percent(c.normal), "low": percent(low), "high": percent(high), "matches": matches(c.normal_rounds)}
    if c.n < ENOUGH_ROUNDS or not c.normal_n:
        return out | {"uses": "too few"}
    if not tested.tried(event):
        return out | {"uses": "untested"}
    if not tested.helped(event, part):
        return out | {"uses": "normal"}
    m = tested.strength(event)
    low, high = likely(c.k, c.n, c.normal, m)
    return out | {"uses": "board", "rate": percent(pull(c.k, c.n, c.normal, m)), "low": percent(low), "high": percent(high)}


def percent(share: float) -> int:
    return round(100 * share)


def answer(r: Rounds, side: str, team: str, pieces: list[Piece], part: str, tested: Tested, place: Callable[[int], str]) -> tuple[dict, Similar]:
    """Everything counted for one board. `side` is the opponent's."""
    some = similar(r, side, team, pieces, part)
    found = events(r, side, part, some.rounds)
    casts = likeliest(next_casts(r, side, part, some.rounds), tested.strength("casts"))

    test = tested.of(pieces)

    def one(c: Count, event: str) -> dict:
        return shown(c, event, part, test, r.matches)

    return {
        "part": part, "when": WHEN[part], "scope": some.scope, "rounds": some.rounds.bit_count(), "matches": r.matches(some.rounds),
        "exact": {"opponent": some.exact[0], "league": some.exact[1]}, **in_words(pieces, some.steps, place),
        "events": {"win": one(found["win"], "win"), "plant": one(found["plant"], "plant"), "kill": one(found["kill"], "kill"),
                   "site": [{"site": s, **one(found["site"][s], "site")} for s in SITES if s in found["site"]],
                   "casts": [{"agent": nice(a), "ability": nice(b), "zone": z, "place": place(z), **one(c, "casts")} for (a, b, z), c in casts]},
        "next": WHEN[PARTS[PARTS.index(part) + 1]] if part != PARTS[-1] else None, "tested": tested.summary(), "covered": bool(test.found), "by_vote": bool(test.found and test.found.get("by_vote")),
    }, some


def examples(r: Rounds, some: int, side: str, names: dict[tuple[str, str], str], count: int = 8) -> list[dict]:
    """The newest similar rounds, so a coach can watch them. `side` is the opponent's."""
    out = []
    for i in sorted((i for i in range(some.bit_length()) if some >> i & 1), key=lambda i: (r.began[i], i), reverse=True)[:count]:
        series, game, number = r.keys[i]
        teams = r.teams[i]
        out.append({"match": series, "date": day(r.began[i]), "round": number, "them": names.get((series, teams[side]), "?"), "us": names.get((series, teams[OTHER[side]]), "?"),
                    "won": not r.has[side, "won"] >> i & 1, "planted": bool(r.planted >> i & 1)})
    return out


def kits_in_words(kits: dict[str, list[str]]) -> dict[str, dict]:
    return {agent: {"name": nice(agent), "abilities": [{"id": a, "name": nice(a), "group": GROUP_OF[a]} for a in abilities]} for agent, abilities in kits.items()}
