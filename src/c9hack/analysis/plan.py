"""The AI's plan for a What If board. It starts from our counts, may look a few more up, and may only point at them.

It gets four lookups that only read and only return counts, with no team or player names, dates or coordinates. It cannot reach the
database or any file. What it writes must pass the same checks as the coaching report (`report.py`), so it can never give a number of its own.
"""

import json
import re
from collections.abc import Callable, Iterable
from types import SimpleNamespace

from c9hack.analysis import places, report
from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.board import BEGINS, BUYS, OTHER, PARTS, Piece, Rounds
from c9hack.analysis.library import counter
from c9hack.analysis.report import OPPONENT, fact
from c9hack.analysis.wording import WHEN, nice
from c9hack.analysis.whatif import FIVE, BadBoard, sensible

MODES = {"ours": "Our plan", "theirs": "Counter their setup"}
ITEMS = {"plan": "recommendation", "why": "insight", "next": "insight", "risk": "insight", "alternative": "recommendation"}  # each with the rules it must follow
NOTES = 2, 3  # short notes on the numbers
LOOKUPS = 6
SECONDS = 150  # for the whole plan, lookups and a second try included
HELD = {"held up": "held up", "faded": "faded"}
KINDS = {"agent": "played", "seen": "seen at a place", "cast": "ability cast from a place", "operator": "has an Operator", "buy": "team buy level"}


class Desk:
    """The counts one plan may use, and the lookups that add to them. `answer` counts a board and `habits` lists the opponent's."""

    def __init__(self, rounds: Rounds, side: str, team: str, names: dict[int, str], kits: dict[str, list[str]],
                 answer: Callable[[list[Piece], str], dict], habits: Callable[[str], list[dict]], listed: Iterable[str] = ()):
        self.rounds, self.side, self.team, self.names, self.kits = rounds, side, team, names, kits
        self.answer, self.habits_in = answer, habits
        self.places = " / ".join([*names.values(), *listed])  # every place on this map, also those no zone is named for
        self.facts: list[dict] = []
        self.players: dict[str, str] = {}
        self.careful: list[str] = []
        self.unproven: dict[str, str] = {}  # count from a board that did not beat the normal rate -> the normal rate to give with it
        self.agent_ids = {nice(a).lower(): a for a in kits}
        self.ability_ids = {nice(x).lower(): x for abilities in kits.values() for x in abilities}
        self.zone_ids = {name.lower(): zone for zone, name in names.items()}

    # ---- counts, each with an ID

    def add(self, new: dict) -> dict:
        """A count seen before keeps its ID."""
        same = next((f for f in self.facts if {k: v for k, v in f.items() if k != "id"} == new), None)
        if not same:
            self.facts.append(same := {"id": f"e{len(self.facts) + 1}", **new})
        return same

    def shown(self, f: dict) -> dict:
        return {"id": f["id"], "what": ", ".join(filter(None, [f["about"], f.get("where"), f.get("when")])) + f" ({f['says']})",
                "shown_as": f"{f['n']}/{f['of']} {f['basis']}"} | ({"result": HELD.get(f["verdict"], "not tested yet")} if f["verdict"] else {})

    def counted(self, pieces: list[Piece], part: str, says: str) -> dict:
        """A board as the AI sees it: what matched, and each event beside its normal rate."""
        found, out = self.answer(pieces, part), []
        whose = f"{OPPONENT}'s rounds" if found["scope"] == "opponent" else "the whole league's rounds"
        name, says = says, says + ("" if found["scope"] == "opponent" else ", whole league")
        # A site is counted out of plants, and a cast out of rounds with that agent, so each says so.
        rows = [("Our side wins the round", found["events"]["win"], None, "rounds"), ("Spike planted", found["events"]["plant"], None, "rounds"),
                (f"Our side gets the {'first' if BEGINS[part] == 0 else 'next'} kill", found["events"]["kill"], None if not BEGINS[part] else f"counted after {BEGINS[part]} seconds", "rounds")]
        rows += [(f"Spike planted at {s['site']}", s, None, "plants") for s in found["events"]["site"]]
        rows += [(f"{OPPONENT} casts {c['agent']} {c['ability']} from {c['place']}", c, WHEN[PARTS[PARTS.index(part) + 1]], f"rounds with {c['agent']}")
                 for c in found["events"]["casts"]]
        for about, c, when, basis in rows:
            usual = self.add(fact(about, "normal on this map and side", c["normal"]["k"], c["normal"]["n"], basis, when=when))
            if c["n"] == 0:
                continue
            seen = self.add(fact(about, says, c["k"], c["n"], "plants in similar rounds" if basis == "plants" else f"similar {basis}", when=when, scope=found["scope"]))
            trust = {"board": "our test found that boards like this help predict it", "too few": "too few rounds to say",
                     "untested": "our test did not try boards like this, so nobody knows if it helps. Give the normal rate too"}.get(
                c["uses"], "too few of our other leagues showed that buy levels help predict it, so go by the normal rate" if found.get("by_vote")
                else "our test found that the board does not help predict it, so go by the normal rate")
            if c["uses"] != "board":
                self.unproven[seen["id"]] = usual["id"]
            out.append({**self.shown(seen), "normal": self.shown(usual), "trust": trust})
        return {"part": WHEN[part], "whose_rounds": whose, "plants": "counted over the whole round, so late in a round the spike may already be down", "matched": found["matched"], "left_out_to_find_enough_rounds": found["ignored"],
                "rounds_that_match_everything": self.exact(found, name, part), "events": out}

    def exact(self, found: dict, says: str, part: str) -> list[dict]:
        whole = {"opponent": self.rounds.has.get((self.side, "team", self.team), 0) & self.rounds.reached[part], "league": self.rounds.reached[part]}
        return [self.shown(self.add(fact(f"Everything on the board, {'by ' + OPPONENT if scope == 'opponent' else 'whole league'}", says,
                                         found["exact"][scope], whole[scope].bit_count(), "rounds", when=WHEN[part])))
                for scope in ("opponent", "league") if whole[scope]]

    # ---- the lookups

    def use(self, name: str, asked: dict) -> str:
        """Run one lookup. A LookupError goes back to the AI in words, so it can ask again."""
        if name not in LOOKUP or not isinstance(asked, dict):
            raise LookupError("There is no such lookup.")
        try:
            return json.dumps(getattr(self, name)(**asked), ensure_ascii=False)
        except TypeError as error:
            raise LookupError("The lookup did not get the fields it needs.") from error

    def similar_rounds(self, part: str, pieces: list[dict]) -> dict:
        part, read = self._part(part), [self._piece(p) for p in pieces]
        try:
            sensible(read)
        except BadBoard as wrong:
            raise LookupError(str(wrong)) from wrong
        return self.counted(read, part, "on a board the AI tried" + self._tried(read))

    def opponent_habits(self, part: str) -> dict:
        habits = self.habits_in(self._part(part))
        out = [self.shown(self.add(f)) for tell in habits for f in report.of_habit(tell, self.players, lambda zone: self.names.get(zone, f"Zone {zone}"))]
        self.careful = list(dict.fromkeys(f"{f['name']}: {f['doubt']}" for f in self.facts if f["habit"] and f["doubt"]))
        counters = {f["name"]: f["counter"] for f in self.facts if f["habit"] and f["counter"]}
        return {"part": WHEN[self._part(part)], "habits": out, "careful": self.careful, "our_counters": [f"{k}: {v}" for k, v in counters.items()]}

    def counters(self, agent: str, ability: str, part: str) -> dict:
        action = "operator" if ability.lower() == "operator" else self._known(self.ability_ids, ability, "ability")
        habit = SimpleNamespace(action=action, window=self._part(part), kind="map")
        words = {"ability": nice(action), "zone": "there", "player": agent, "when": WHEN[self._part(part)]}
        return {"our_counter": counter(habit, {"attacker": "attack", "defender": "defense"}[self.side], words), "note": "Our own idea, not from the data. It has no evidence ID."}

    def buy_levels(self) -> dict:
        has, theirs = self.rounds.has, self.rounds.has.get((self.side, "team", self.team), 0)
        out = []
        for buy in BUYS:
            with_it = theirs & has.get((self.side, "buy", buy), 0)
            if theirs and with_it:
                out.append(self.shown(self.add(fact(f"{OPPONENT} on {_a(buy)}", "of their rounds on this map and side", with_it.bit_count(), theirs.bit_count(), "rounds"))))
                out.append(self.shown(self.add(fact(f"Our side wins when {OPPONENT} is on {_a(buy)}", "their rounds on this map and side", (with_it & has[OTHER[self.side], "won"]).bit_count(), with_it.bit_count(), "rounds"))))
        return {"buy_levels": out}

    def _part(self, part: str) -> str:
        return next((p for p in PARTS if WHEN[p] == part), None) or self._none("part of the round", part, [WHEN[p] for p in PARTS])

    def _piece(self, p: dict) -> Piece:
        kind, theirs = p["kind"], p["side"] == "theirs"
        if kind == "buy":
            return Piece(theirs, kind, buy=p["buy"] if p["buy"] in BUYS else self._none("buy level", p["buy"], BUYS))
        if kind not in KINDS:
            self._none("kind", kind, KINDS)
        agent = self._known(self.agent_ids, p["agent"], "agent")
        ability = self._known({nice(a).lower(): a for a in self.kits[agent]}, p["ability"], f"{nice(agent)} ability") if kind == "cast" else ""
        zone = self._known(self.zone_ids, p["place"], "place") if kind == "seen" or (kind == "cast" and p["place"]) else 0
        return Piece(theirs, kind, agent, ability, zone)

    def _known(self, ids: dict[str, object], word: str, what: str) -> object:
        return ids[word.lower()] if word.lower() in ids else self._none(what, word, ids)

    @staticmethod
    def _none(what: str, word: str, known: object) -> None:
        raise LookupError(f"There is no {what} called {word!r}. Use one of: {', '.join(known)}.")

    def _tried(self, pieces: list[Piece]) -> str:
        """Which board a count came from, for the coach to read under the plan."""
        return ": " + "; ".join(describe(p, self.names) for p in pieces) if pieces else " with nothing on it"


def _a(buy: str) -> str:
    return f"a{'n' if buy[0] in 'AE' else ''} {buy.lower()}"


def describe(p: Piece, names: dict[int, str]) -> str:
    who = "their" if p.theirs else "our"
    if p.kind == "buy":
        return f"{who} {p.buy.lower()}"
    if p.kind == "hold":
        return f"{who} Operator seen at {names.get(p.zone, p.zone)}"
    thing = " ".join(filter(None, [who, nice(p.agent) if p.agent else "side", nice(p.ability) if p.ability else ""]))
    return thing + {"agent": " played", "seen": f" seen at {names.get(p.zone, p.zone)}", "operator": " with an Operator",
                    "cast": f" from {names.get(p.zone, p.zone)}" if p.zone else ""}[p.kind]


_TEXT = {"type": "string"}


def _tool(name: str, words: str, **properties: dict) -> dict:
    return {"name": name, "description": words, "strict": True,
            "input_schema": {"type": "object", "additionalProperties": False, "required": list(properties), "properties": properties}}


_WHEN = {"type": "string", "enum": [WHEN[p] for p in PARTS]}
LOOKUP = {t["name"]: t for t in (
    _tool("similar_rounds", "Count what happened in past rounds like another board on this map, against this opponent. Use it to compare a plan or an "
          f"alternative with the coach's board. Up to {FIVE} agents a side. Leave fields that do not apply empty.",
          part=_WHEN, pieces={"type": "array", "items": {
              "type": "object", "additionalProperties": False, "required": ["side", "kind", "agent", "ability", "place", "buy"],
              "properties": {"side": {"type": "string", "enum": ["theirs", "ours"]}, "kind": {"type": "string", "enum": list(KINDS)},
                             "agent": _TEXT, "ability": _TEXT, "place": _TEXT, "buy": {"type": "string", "enum": ["", *BUYS]}}}}),
    _tool("opponent_habits", "The opponent's habits in one part of the round, with how each did in their newest matches.", part=_WHEN),
    _tool("counters", "Our own counter to one ability, or to an Operator. An idea, not evidence.", agent=_TEXT, ability=_TEXT, part=_WHEN),
    _tool("buy_levels", "How often the opponent is on each buy level on this map and side, and how those rounds went for us."),
)}
_ITEM = {"type": "object", "additionalProperties": False, "required": ["label", "text", "evidence"],
         "properties": {"label": _TEXT, "text": _TEXT, "evidence": {"type": "array", "items": _TEXT}}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": [*ITEMS, "notes"],
          "properties": {**dict.fromkeys(ITEMS, _ITEM), "notes": {"type": "array", "items": _ITEM}}}

SYSTEM = f"""You help a professional VALORANT coach think through one situation. The coach set up a board: agents, abilities, an Operator and buy \
levels, in one part of a round, against one opponent. You get counts from past rounds like it. You can look up more, up to {LOOKUPS} times in all: another board, \
the opponent's habits, our counters and buy levels. Look up what could change your plan, then stop.

Write:
- plan: what our team should run from this board.
- why: why that fits what was counted.
- next: what {OPPONENT} is likely to do next.
- risk: what could go wrong with the plan.
- alternative: one other thing to try, and when to switch to it.
- notes: {NOTES[0]} or {NOTES[1]} short notes that explain the numbers on the board. Say which to trust and which are close to normal.
Each has a short label and one or two short sentences, and lists the evidence IDs it rests on.

Rules, which are checked by a program:
- Point to evidence by its ID in braces, such as {{e3}}. The app replaces it with the count in "shown_as", so write the sentence around that: \
"They cast it in {{e3}}." Put IDs in the text only, not in labels.
- Never write a number, a percentage or a count of your own, in digits or in words such as "half", "twice", "every round", "most rounds" or "always". \
In plan and alternative, "always" is fine for what our team should do. Times and names that appear in the evidence are fine as written.
- "trust" says whether our test found that boards help predict something. Where it did not, or did not try such boards, go by the normal rate: when you use such a count, also list its "normal" ID, \
and do not say the board changes it.
- These are rounds that looked alike, not proof. Never say a setup causes a win, a loss or a plant. Say "seen in" and "may".
- The data says where an ability was cast from, not where it went, and which weapon was held, not who paid for it. Do not write "landed", "bought", "caused" or "proves".
- "careful" names reasons to doubt a habit. Say the reason if you use that habit.
- If the evidence is thin, or much of the board was left out to find enough rounds, say so.
- Name only agents, abilities and places that appear in the evidence or on the board. "We" is the coach's team. "{OPPONENT}" or "they" is the other. "Our side" in the evidence is whoever \
played {OPPONENT} in those rounds, which was mostly other teams, so never say "we won"."""


def message(desk: Desk, pieces: list[Piece], part: str, mode: str, map_name: str) -> str:
    """Exactly what is sent first: the board and its counts, with map, agent, ability and place names. Nothing names a team or player."""
    return json.dumps({
        "the_coach_wants": "a plan built around our own pieces on the board" if mode == "ours" else "a way to beat the opponent's pieces on the board",
        "map": map_name.capitalize(), "our_side": {"attacker": "defense", "defender": "attack"}[desk.side], "part_of_the_round": WHEN[part],
        "board": [describe(p, desk.names) for p in pieces] or ["nothing placed yet"],
        "similar_rounds": desk.counted(pieces, part, "in rounds like the board"),
        "habits": desk.opponent_habits(WHEN[part]),
        "places_on_this_map": sorted(desk.names.values()),
    }, ensure_ascii=False, indent=1)


def check(found: object, desk: Desk) -> list[str]:
    """What is wrong with a plan. An empty list means it may be shown."""
    if not isinstance(found, dict) or set(found) != {*ITEMS, "notes"} or not isinstance(found["notes"], list):
        return [f"The answer needs exactly these parts: {', '.join(ITEMS)} and notes."]
    wrong = [] if NOTES[0] <= len(found["notes"]) <= NOTES[1] else [f"notes: write {NOTES[0]} or {NOTES[1]}."]
    elsewhere = {p["name"] for found in places.listed().values() for p in found if p["name"] not in desk.places}
    given = report.allowed([*desk.facts, *({"place": name} for name in desk.names.values())], desk.players)
    for where, rules, item in [*((k, rules, found[k]) for k, rules in ITEMS.items()), *((f"note {i}", "insight", n) for i, n in enumerate(found["notes"], 1))]:
        mistakes = report.check_bullet(where, rules, item, desk.facts, given)
        if isinstance(item, dict) and (away := sorted(name for name in elsewhere if re.search(rf"\b{re.escape(name)}\b", f"{item.get('label')} {item.get('text')}"))):
            mistakes = [*mistakes, f"{where}: {away[0]} is not a place on this map."]
        wrong += mistakes
        if not mistakes:
            used = {*item["evidence"], *report.TOKEN.findall(item["text"])}
            wrong += [f"{where}: {e} is about something our test could not predict, so also list its normal rate, {usual}."
                      for e in sorted(used) if (usual := desk.unproven.get(e)) and usual not in used]
    return wrong


def with_ai(desk: Desk, first: str, ask: Callable[[list[dict]], object]) -> tuple[dict | None, list[dict], list[str]]:
    """The plan if it passes the check within its tries, the whole conversation, and what was wrong with the last try."""
    messages, wrong = [{"role": "user", "content": first}], []
    for _ in range(report.TRIES):
        found = ask(messages)
        if not (wrong := check(found, desk)):
            return found, messages, []
        if messages[-1]["role"] == "assistant":  # an unreadable answer is not kept, so there is nothing to reply to
            messages.append({"role": "user", "content": "That answer was rejected. Write all of it again without these mistakes:\n- " + "\n- ".join(wrong)})
    return None, messages, wrong


def finish(found: dict, desk: Desk, team: str) -> dict:
    """The plan as the page shows it, with counts and real names filled in."""
    def item(b: dict) -> dict:
        return report.filled(b, desk.facts, desk.players, team)
    return {"items": [{"name": name, **item(found[name])} for name in ITEMS], "notes": [item(n) for n in found["notes"]]}


def as_sent(messages: list[dict]) -> list[str]:
    """The conversation in plain text, for the coach to read: what we sent, and what the AI looked up."""
    out = []
    for m in messages:
        if m["role"] == "user":
            out += [m["content"]] if isinstance(m["content"], str) else [r["content"] for r in m["content"]]
    return out
