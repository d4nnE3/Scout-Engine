"""The Coaching Report: a numbered list of counted evidence, and three short sections that may only point at it.

The app and the AI write in the same form. A sentence names evidence by its ID, such as {e3}, and never holds a number. `check`
says what is wrong with a report, and `finish` puts the counts and the real names in. So no number on the page can come from anywhere
but the evidence, whoever wrote the words.
"""

import json
import re
from collections import Counter
from collections.abc import Callable
from types import SimpleNamespace

import duckdb

from c9hack.analysis.kills import RAW
from c9hack.analysis.library import counter, in_words
from c9hack.analysis.screen import FIRST_RATE
from c9hack.analysis.tells import ENOUGH_ROUNDS, wilson_low

SECTIONS = ("evidence", "insight", "recommendation")
TRIES = 2  # for the AI, before the page falls back to our own report
MOST = 5  # bullets in a section
LONGEST = 340  # characters in a bullet, before the counts go in
OFTEN = 5, 1 / 4  # first deaths at one place, and their share of all, before we advise anything about it
RANK = {"held up": 0, None: 1, "faded": 2}  # anything else has not been tested, and comes last
OPPONENT = "Opponent"  # stands in for the team's name, as "Player 1" does for a player's

PLAN = re.compile(r"(?=\b(?:Safe|Risky): )")  # where a safe or a risky plan starts. Each has one or two sentences of its own
TOKEN = re.compile(r"\{(e\d+)\}")
NUMBER = (r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen"
          r"|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)")
COUNTED = r"(?:rounds?|times?|match(?:es)?|games?|maps?|kills?|deaths?)"
WHICH = r"(?:(?:more|other|new|newer|newest|latest|last|recent|early|earlier|straight|consecutive|different|separate|single|whole|pistol|gun|full|of the|of their|of our|their|our|the) )*"
# Counts written as words. Words can hide a count in more ways than any list, so this catches the usual ones.
SPELLED = re.compile(
    r"%|\bper ?cent\b|\b(?:thrice|dozens?|majority|coin[ -]?(?:flip|toss)|toss[ -]?up|tripled)\b|\bdoubled\b(?! up)|\b(?:double|triple) (?:the|that|what|their)\b"
    r"|(?<!first )(?<!second )(?<!each )\b(?:half|halves)\b(?![ -]?(?:buy|time))|\b(?:thirds|quarters|fifths|sixths|sevenths|eighths|ninths|tenths)\b"
    r"|\b(?:a|one) (?:third|quarter)\b(?=\s*(?:[.,;]|$)| (?:of|the|as)\b)"
    rf"|\b{NUMBER}(?:[ -]{NUMBER})*[ -](?:out of|in (?:every )?{NUMBER}|in a row|to[ -]{NUMBER}|of (?:a )?{NUMBER})\b"
    rf"|\b(?!one\b){NUMBER}(?:[ -]{NUMBER})* (?:{WHICH}{COUNTED}|of (?:the|their|our|those|every))\b", re.I)
# These are counts when they say what a team did. As advice ("always have a trade ready", "wait it out once") they are fine.
SWEEPING = re.compile(
    rf"\b(?:always|never|twice)\b|(?<!at )\bonce\b(?=\s*(?:[.,;]|$)| (?:in|per|every|or twice|before|lately|here)\b)|\bone {WHICH}{COUNTED}\b"
    rf"|\b(?:every|each|all|most|no|nearly all|almost all) {WHICH}(?:rounds?|times?|match(?:es)?|games?)\b|\bmost {WHICH}maps\b", re.I)
THEM = re.compile(rf"\b(?:they|{OPPONENT}|player \d+)\b|^\W*(?:(?:and|but|because|so|since|as) )?(?:it|this|that|these|their|the)\b(?!.*\b(?:should|must)\b)", re.I)
# Claims the data cannot support: where utility went, who paid for a weapon, and what caused a result.
UNFOUNDED = re.compile(
    r"\b(?:land(?:s|ed|ing)?|(?:drop|fall)(?:s|ped|ing)? on(?:to)?|fell on(?:to)?|bought|purchas\w+|paid|pa(?:y|ys|ying) for|buy(?:s|ing)? (?:(?:an?|the|their|that|another|one) )?(?:operator|odin|gun|weapon|rifle(?! round))s?"
    r"|guarantee[ds]?|never fails?|proves?|proven|certainly|(?:is|for) certain|will win|win (?:us|you)\b|wins (?:us|you|it|this)\b|caus(?:es|ed|ing)|(?:why|reason) they (?:win|won|lose|lost)|(?:wins?|won|lose|lost)\b[^.!?]{0,20}\bbecause|leads? to (?:wins?|losses))\b", re.I)
WEAPON = re.compile(r"\b(Operator|Odin)\b", re.I)


def claims(section: str, words: str) -> list[str]:
    """What a sentence says that only a count could say, or that no count here can show."""
    out = []
    if found := SPELLED.search(words) or re.search(r"\S*\d\S*", words):
        out.append(f"{found[0].strip()!r} is a number of its own. Use an evidence ID, or say it without a count.")
    elif any(c.isnumeric() for c in words):
        out.append("it writes a number of its own. Use an evidence ID, or say it without a count.")
    for found in SWEEPING.finditer(words):
        clause = re.split(r"[,.;:!?]", words[:found.start()])[-1] + re.split(r"[,.;:!?]", words[found.start():])[0]
        if section != "recommendation" or THEM.search(clause):
            out.append(f"{found[0]!r} is a count in words. Use an evidence ID, or leave it out.")
            break
    if found := UNFOUNDED.search(words):
        out.append(f"the evidence cannot support the word {found[0]!r}.")
    return out


def fact(about: str, says: str, n: int, of: int, basis: str, verdict: str | None = None, habit: int = 0, **more: object) -> dict:
    return {"about": about, "says": says, "n": n, "of": of, "basis": basis, "verdict": verdict, "habit": habit, **more}


def evidence(db: duckdb.DuckDBPyConnection, prep: dict, side: str, place_of: Callable[[float, float], str] | None,
             zone_name: Callable[[int], str]) -> tuple[list[dict], dict[str, str]]:
    """Every count the report may use, with IDs, and the real names behind the stand-ins."""
    names: dict[str, str] = {}
    facts: list[dict] = []
    for tell in prep["tells"]:
        facts += of_habit(tell, names, zone_name)
    facts += _rounds(db, prep["team"], prep["map"], side, place_of, [m["id"] for m in prep.get("matches", []) if m["part"] == "checked"])
    return [{"id": f"e{n}", **f} for n, f in enumerate(facts, 1)], names


def of_habit(tell: dict, names: dict[str, str], zone_name: Callable[[int], str]) -> list[dict]:
    who = ""
    if tell["player"]:
        who = next((s for s, real in names.items() if real == tell["player"]), f"Player {len(names) + 1}")
        names[who] = tell["player"]
    what = " ".join(filter(None, [tell["agent"], tell["action"]]))
    where = f"from {tell['place'] or zone_name(tell['zone'])}" if tell["zone"] else "on any map"
    if tell["group"] == "weapon":
        where = where.replace("from ", "seen at ")
    came = "It was seen at" if tell["group"] == "weapon" else "It came from"
    # "Moved" and doubts can hold dates and counts. The counts are evidence of their own, so the words go without.
    doubt = tell["doubt"] and re.sub(r"^Only \d+ newer rounds?", "Few newer rounds", re.sub(r" (on|since) [A-Z][a-z]{2} \d+", " lately", tell["doubt"]))
    about = f"{who}: {what}" if who else what
    shared = {"verdict": tell["verdict"], "habit": tell["number"], "name": about, "where": where, "came": came,
              "place": tell["zone"] and (tell["place"] or zone_name(tell["zone"])),
              "when": ", ".join(filter(None, [tell["when"], tell["needs"]])), "doubt": doubt, "counter": tell["verdict"] != "faded" and tell["counter"], "answer": tell.get("answer"),
              "dependable": tell["dependable"]}
    out = [fact(about, "in earlier matches", tell["earlier"]["rounds"], tell["earlier"]["of"], tell["basis"], part="earlier", **shared)]
    if tell["later"]["of"]:
        out.append(fact(about, "in the newest matches", tell["later"]["rounds"], tell["later"]["of"], tell["basis"], part="later", **shared))
    if tell["others"]["of"]:
        out.append(fact(about, "by other teams", tell["others"]["rounds"], tell["others"]["of"], tell["basis"].replace(" on ", " with "), part="others", **shared))
    for went in tell["moved"][:1]:
        now = went.get("place") or zone_name(went["zone"])
        if now == shared["place"]:  # two of our zones can share one name
            now = f"another part of {now}"
        out.append(fact(about, f"now from {now}, in the newest matches", went["rounds"], went["of"], tell["basis"], part="moved", now=now, **shared))
    return out


def _rounds(db: duckdb.DuckDBPyConnection, team: str, map_name: str, side: str, place_of: Callable | None, newest: list[str] = ()) -> list[dict]:
    """How this team's rounds on this map and side went, beside every other team's in the same league and season."""
    counts = {ours: numbers for ours, *numbers in db.execute(
        "WITH f AS (SELECT game_id, round, killer_team FROM kills WHERE first), "
        "h AS (SELECT DISTINCT game_id, round, team_id FROM holds WHERE weapon = 'operator') "
        "SELECT t.team_id = $team, count(*), count(*) FILTER (r.winner = t.team_id), count(f.round), "
        "count(*) FILTER (f.killer_team = t.team_id), count(h.round) "
        "FROM round_teams t JOIN games g USING (series_id, game_id) JOIN rounds r USING (series_id, game_id, round) "
        "LEFT JOIN f USING (game_id, round) LEFT JOIN h USING (game_id, round, team_id) "
        "WHERE g.map = $map AND t.side = $side GROUP BY 1", {"team": team, "map": map_name, "side": RAW[side]}).fetchall()}
    out = []
    for kind, about, part, whole, basis in (("won", "Rounds won", 1, 0, "rounds"), ("first", "First kills", 3, 2, ""),
                                            ("operator", "Operator at round start", 4, 0, "rounds")):
        for ours, says in ((True, "on this map and side"), (False, "by other teams on this map and side")):
            if (row := counts.get(ours)) and row[whole]:
                out.append(fact(about, says, row[part], row[whole], basis or ("rounds" if row[whole] == row[0] else "rounds with a kill"), part="earlier" if ours else "others", kind=kind))
        if kind == "operator":  # a team can stop using one, and then the total alone would mislead
            lately, of = db.execute(
                "SELECT count(h.round), count(*) FROM round_teams t JOIN games g USING (series_id, game_id) "
                "LEFT JOIN (SELECT DISTINCT game_id, round, team_id FROM holds WHERE weapon = 'operator') h USING (game_id, round, team_id) "
                "WHERE t.team_id = ? AND g.map = ? AND t.side = ? AND list_contains(?, t.series_id)", [team, map_name, RAW[side], list(newest)]).fetchone()
            if ENOUGH_ROUNDS <= of < counts[True][0]:
                out.append(fact(about, "in the newest matches", lately, of, "rounds", part="later", kind=kind))
    if place_of:
        died = Counter(place_of(x, y) for x, y in db.execute(
            "SELECT vx, vy FROM kills k JOIN round_teams t ON (t.game_id, t.round, t.team_id) = (k.game_id, k.round, k.victim_team) "
            "JOIN games g ON g.game_id = k.game_id WHERE k.first AND k.victim_team = ? AND g.map = ? AND t.side = ? AND vx IS NOT NULL",
            [team, map_name, RAW[side]]).fetchall())
        if died and (top := min(died.items(), key=lambda kv: (-kv[1], kv[0])))[1] >= OFTEN[0]:
            out.append(fact("First deaths", f"at {top[0]}", top[1], died.total(), "first deaths", part="earlier", kind="died", place=top[0]))
    return out


# ---- the version without AI

def compare(ours: dict, others: dict) -> int:
    """1 or -1 when this team is clearly above or below other teams, else 0. Clearly: the usual rate is outside the 95% Wilson interval."""
    if ours["of"] < ENOUGH_ROUNDS or others["of"] < ENOUGH_ROUNDS:
        return 0
    usual, n, of = others["n"] / others["of"], ours["n"], ours["of"]
    return 1 if wilson_low(n, of) > usual else -1 if 1 - wilson_low(of - n, of) < usual else 0


def write(facts: list[dict], side: str, us: bool, skipped: frozenset[int] = frozenset()) -> dict[str, list[dict]]:
    """The three sections from our own counts, the habits and counters.toml. The game plan leaves out the habits a coach skipped."""
    habits = [{f["part"]: f for f in facts if f["habit"] == n} for n in dict.fromkeys(f["habit"] for f in facts if f["habit"])]
    kinds = {k: {f["part"]: f for f in facts if f.get("kind") == k} for k in ("won", "first", "operator", "died")}
    held, faded = ([h for h in habits if h["earlier"]["verdict"] == v] for v in ("held up", "faded"))
    unsure = [h for h in habits if h not in held and h not in faded]
    held.sort(key=lambda h: not h["earlier"]["dependable"])
    versus = {k: compare(kinds[k]["earlier"], kinds[k]["others"]) if {"earlier", "others"} <= set(kinds[k]) else 0 for k in kinds}
    they, their = ("We", "our") if us else ("They", "their")
    return {
        "evidence": _what_happened(held, faded, unsure, kinds, versus),
        "insight": _what_it_could_mean(held, faded, unsure, kinds, versus, they, their),
        "recommendation": _what_to_try(held, faded, unsure, kinds, versus, side, us, skipped),
    }


def bullet(label: str, text: str, *rests_on: dict) -> dict:
    """Each {} in the text is filled with the next piece of evidence. Evidence with no {} is still named under the bullet."""
    out, left = text, list(rests_on)
    while "{}" in out:
        out = out.replace("{}", f"{{{left.pop(0)['id']}}}", 1)
    return {"label": label, "text": out, "evidence": [f["id"] for f in rests_on]}


def _counted(h: dict) -> dict:
    """One habit's own counts, earlier and newest."""
    e, later, moved = h["earlier"], h.get("later"), h.get("moved")
    start = f"{e['where'][0].upper()}{e['where'][1:]}, {e['when']}: {{}} in earlier matches"
    if e["verdict"] not in ("held up", "faded"):
        text, rest = (f"{start}, and {{}} since. That is too little to judge.", [later]) if later else (f"{start}. We have nothing newer to check it in.", [])
    elif moved:
        text, rest = f"{start}, then {{}} in the newest. There it also came from {moved['now']}: {{}}.", [later, moved]
    else:
        text, rest = f"{start}, then {{}} in the newest.", [later]
    return bullet(e["name"], text, e, *rest)


def _what_happened(held: list, faded: list, unsure: list, kinds: dict, versus: dict) -> list[dict]:
    out, totals = [_counted(h) for h in [*held, *faded, *unsure]], []
    # What stands out from other teams first, then the plain result, so a team with no habit still gets a report.
    for kind, label in sorted((("won", "Rounds won"), ("first", "First kills"), ("operator", "Operator")), key=lambda k: not versus[k[0]]):
        if {"earlier", "others"} <= set(kinds[kind]):
            verb = {"won": "Won", "first": "Got the first kill in", "operator": "Held one at round start in"}[kind]
            totals.append(bullet(label, f"{verb} {{}} here. Other teams on this map and side: {{}}.", kinds[kind]["earlier"], kinds[kind]["others"]))
        elif "earlier" in kinds[kind]:
            totals.append(bullet(label, "{} here. We have no other team to compare with.", kinds[kind]["earlier"]))
    if kinds["died"]:
        totals.append(bullet("First deaths", f"Most often at {kinds['died']['earlier']['place']}: {{}}.", kinds["died"]["earlier"]))
    room = max(MOST - len(totals), 3)
    fits = totals[:MOST - len(out[:room])]
    # The Dashboard shows first kills as the Report's number, so they always have a place here.
    if (first := next((b for b in totals if b["label"] == "First kills"), None)) and first not in fits:
        fits[-1] = first
    return [*out[:room], *fits]


def _what_it_could_mean(held: list, faded: list, unsure: list, kinds: dict, versus: dict, they: str, their: str) -> list[dict]:
    out = []
    for h in held[:2]:
        e, others = h["earlier"], h.get("others")
        out.append(bullet(e["name"], f"It kept happening, {{}} in the newest matches{' against {} for other teams' if others else ''}. {_reading(h, they, their)}",
                          h["later"], *([others] if others else [])))
    words = {
        1: f"{they} may plan around an Operator here: {{}}, against {{}} for other teams.",
        -1: f"{they} seem to use an Operator less than most here: {{}}, against {{}} for other teams.",
    }
    if versus["operator"]:  # rounds won and first kills stand under Evidence, beside other teams, and are not said again here
        gun = kinds["operator"]
        lately = [gun["later"]] if versus["operator"] > 0 and "later" in gun else []
        out.append(bullet("Operator", words[versus["operator"]] + (" In the newest matches: {}." if lately else ""), gun["earlier"], gun["others"], *lately))
    for h in faded[:1]:
        e, moved = h["earlier"], h.get("moved")
        text = f"{they} may {'have changed' if moved['n'] > h['later']['n'] else 'be mixing up'} where it comes from. {e['came']} {e['place']} in {{}} before and {{}} lately, and {e['came'].split()[-1]} {moved['now']} in {{}}." if moved else \
            f"{they} may have moved on from this: {{}} in earlier matches, then {{}} in the newest."
        out.append(bullet(e["name"], text, e, h["later"], *([moved] if moved else [])))
    if unsure:
        listed = [h["earlier"]["name"] for h in unsure[:3]]
        some = listed[0] if len(listed) == 1 else f"{', '.join(listed[:-1])} and {listed[-1]}"
        out.append(bullet("Too early to say", f"{some} stood out in earlier matches. The newest matches cannot confirm {'it' if len(listed) == 1 else 'them'} yet.",
                          *[h["earlier"] for h in unsure[:3]]))
    if not out and kinds["won"]:
        apart = versus["won"] or versus["first"]
        out.append(bullet("No habit stands out" if apart else "Nothing stands out", f"{they} may differ from other teams in results here, but we found no habit that explains it." if apart else
                          f"{they} look much like other teams on this map and side, or we have too few rounds to see a difference.", *kinds["won"].values(), *(kinds["first"].values() if versus["first"] else ())))
    return out[:MOST]


def _reading(h: dict, they: str, their: str) -> str:
    """What a habit that held up may mean: the reason to doubt it first, then how it compares with other teams."""
    e = h["earlier"]
    if e["doubt"]:
        return f"Be careful: {e['doubt'][0].lower()}{e['doubt'][1:]}."
    if "others" in h and compare(h["later"], h["others"]) <= 0:
        return f"The newest rounds alone do not set {'us' if they == 'We' else 'them'} apart."
    return f"It may be part of {their} usual plan here." if e["place"] else f"This counts {their} rounds on any map, so it may look different here."


def _advice(words: str, us: bool) -> str:
    """A counter's safe and risky plan. On our own page they are the other team's."""
    return f"What an opponent could do. {words}" if us else words


def _what_to_try(held: list, faded: list, unsure: list, kinds: dict, versus: dict, side: str, us: bool, skipped: frozenset[int] = frozenset()) -> list[dict]:
    out = []
    # An Operator habit speaks for the Operator, and so does skipping one: the totals must not bring it back.
    gun = any(h["earlier"]["name"].endswith("Operator") for h in [*held, *(h for h in [*faded, *unsure] if h["earlier"]["habit"] in skipped)])
    held, faded, unsure = ([h for h in some if h["earlier"]["habit"] not in skipped] for some in (held, faded, unsure))
    # A habit we doubt, or an Operator habit from other maps that is rare here, is something to look for and not yet a plan.
    rare = [h for h in [*held, *unsure] if h["earlier"]["name"].endswith("Operator") and versus["operator"] < 0]
    sound = [h for h in held if h["earlier"]["dependable"] and h not in rare]
    for h in sound[:3]:
        e = h["earlier"]
        out.append(bullet(f"{'Vary' if us else 'Plan for'} {e['name']}", _advice(e["counter"], us), h["later"], e))
    for h in [h for h in held if h not in sound][:max(3 - len(sound), 0)]:
        out.append(_look_first(h, kinds, h in rare, us))
    if versus["operator"] > 0 and not gun:
        advice = in_words(counter(SimpleNamespace(action="operator", window="start", kind="team"), side, {}))
        lately, usual = kinds["operator"].get("later"), kinds["operator"]["others"]
        if lately and lately["n"] * usual["of"] <= usual["n"] * lately["of"]:  # no longer above other teams, so not yet a plan
            out.append(bullet("Check our Operator plan" if us else "Watch for an Operator", f"{'We' if us else 'They'} held one in {{}} in the newest matches. " +
                              ("See if it still happens before you change it." if us else "Look for it in the first rounds before you plan around it."), lately, kinds["operator"]["earlier"], usual))
        else:
            out.append(bullet("Expect an Operator" if not us else "Hide the Operator plan", _advice(advice, us), *kinds["operator"].values()))
    f = kinds["died"].get("earlier")
    # Only when it is a real share of them, and never against a team that already wins more opening fights than most.
    if f and f["n"] >= OFTEN[1] * f["of"] and (us or versus["first"] <= 0):
        out.append(bullet("Protect the first player" if us else "Take an early fight", f"{f['place']} is where we most often lose our first player. Try another way to play that space." if us else
                          f"Look for an early fight near {f['place']}, where they most often lose their first player. Have a teammate ready to trade.", f))
    if faded:
        out.append(_less_often(faded[0], us))
    if unsure and len(out) < MOST:
        h = min(unsure, key=lambda h: (h in rare, bool(h["earlier"]["doubt"])))
        e = h["earlier"]
        out.append(_look_first(h, kinds, h in rare, us) if h in rare or e["doubt"] else
                   bullet(f"Watch for {e['name']}" if not us else f"Check {e['name']}", "Look for it in the first rounds, and only then change your plan." if not us else
                          "It may become a habit others can read. Look at it again after the next match.", e))
    if not out and kinds["won"]:
        out.append(bullet("Learn as you play", "We have no habit to plan for here. Use the first rounds to see where they set up." if not us else
                          "We have no habit here that an opponent could plan for. Keep mixing it up.", kinds["won"]["earlier"]))
    return out[:MOST]


def _look_first(h: dict, kinds: dict, rare: bool, us: bool) -> dict:
    """A habit with a reason to doubt it. The reason comes first, because a coach who misses it practises for the wrong thing."""
    e, rests = h["earlier"], [h.get("later"), h["earlier"]]
    if rare:
        why, rests = f"{'We' if us else 'They'} hold an Operator less than most on this map and side", [*rests, kinds["operator"]["earlier"], kinds["operator"]["others"]]
    elif not e["doubt"]:
        why = "It held up, but it was not common in the newest matches"
    else:
        why = e["doubt"].replace("their newest", "our newest") if us else e["doubt"]
    if us:
        then = "See if it still happens before you change it."
    elif not rare and not e["doubt"]:
        then = "Have an answer ready, but do not build the round around it."
    elif why.startswith("Most teams"):
        then = "Your usual answer to it may be enough."
    else:
        then = "Look for it in the first rounds before you plan around it."
    return bullet(f"{'Check' if us else 'Watch for'} {e['name']}", f"{why}. {then}", *filter(None, rests))


def _less_often(h: dict, us: bool) -> dict:
    """A faded habit. If the same ability now comes from somewhere else, that is the news, not that the old place is quiet."""
    e, later, moved = h["earlier"], h["later"], h.get("moved")
    if moved:
        same, came = moved["now"].startswith("another part of"), e["came"].split()[-1]
        if us:
            then = "An opponent could still read it, so keep changing the place."
        elif same:
            then = f"Check all of {e['place']}, not only the old spot."
        else:
            then = "Check both places before you commit." if later["n"] else f"Look for it at {moved['now']} first."
        label = "may have moved" if moved["n"] > later["n"] else "comes from more than one spot"
        old = "the old spot" if same else e["place"]
        return bullet(f"{e['name']} {label}", f"{e['came']} {moved['now']} in {{}} lately, and {came} {old} in {{}}. {then}", moved, later, e)
    place = f" {e['where']}" if e["place"] else ""
    still = later["n"] * FIRST_RATE[1] >= FIRST_RATE[0] * later["of"]  # less than before, but as common as a habit we would plan for
    if us:
        return bullet(f"{e['name']} is less readable now", f"It happens less often{place} now{', but often enough to read. Keep changing it' if still else '. Keep it that way'}.", later, e)
    if still:
        return bullet(f"{e['name']} is less common now", f"It happens less often{place} than before, but do not ignore it. Have an answer ready, and do not build the round around it.", later, e)
    return bullet(f"Less time on {e['name']}{place}", f"It happens less often{place} now, so spend the time on something else.", later, e)


# ---- the coach's own calls: {habit number: {"call": "plan", "skip" or "", "note": ...}}. The AI never sees them

def follow(said: dict, facts: list[dict], side: str, calls: dict[int, dict], by_ai: bool) -> dict:
    """The same report, with the habits the coach plans for first in the game plan and the skipped ones out of it.

    A game plan holds no counts of its own, so a planned habit the evidence had no room for is added there.
    """
    planned, skipped = [n for n in sorted(calls) if calls[n]["call"] == "plan"], frozenset(n for n in calls if calls[n]["call"] == "skip")
    habit = {f["id"]: f["habit"] for f in facts}

    def about(b: dict) -> set[int]:
        return {habit[e] for e in [*b["evidence"], *TOKEN.findall(b["text"])]} - {0}

    rest, lead, more = [b for b in said["recommendation"] if not about(b) & skipped], [], []
    for n in planned:
        parts = {f["part"]: f for f in facts if f["habit"] == n}
        more += [] if any(n in about(b) for b in said["evidence"]) else [_counted(parts)]
        own, rest = [b for b in rest if about(b) == {n}], [b for b in rest if about(b) != {n}]
        # The AI's advice stays where the app would plan for the habit too. Elsewhere it may say not to, so the coach gets the counter.
        lead += own[:1] if own and by_ai and parts["earlier"]["dependable"] else [
            bullet(f"Plan for {parts['earlier']['name']}", _advice(parts["earlier"]["answer"], us=False), *filter(None, [parts.get("later"), parts["earlier"]]))]
    return said | {"evidence": [*said["evidence"], *more], "recommendation": [*lead, *rest][:MOST] or write(facts, side, False, skipped)["recommendation"]}


def with_calls(sections: list[dict], facts: list[dict], calls: dict[int, dict]) -> list[dict]:
    """The finished game plan with the coach's plans first, any doubt the app has beside them, and each note once."""
    doubts, noted = {f["habit"]: f["doubt"] for f in facts if f["habit"]}, set()
    plan = next(s for s in sections if s["name"] == "recommendation")
    planned = {n for n in calls if calls[n]["call"] == "plan"}
    plan["bullets"].sort(key=lambda b: not planned & set(b["habits"]))
    for b in plan["bullets"]:
        mine = [n for n in b["habits"] if n in calls and n not in noted]
        noted |= set(mine)
        b["planned"] = bool(planned & set(b["habits"]))
        b["notes"] = [calls[n]["note"] for n in mine if calls[n]["note"]]
        b["care"] = [doubts[n] for n in mine if n in planned and doubts[n]]
    return sections


# ---- what every report must pass, whoever wrote it

def check(report: object, facts: list[dict], names: dict[str, str]) -> list[str]:
    """What is wrong with a report. An empty list means it may be shown."""
    if not isinstance(report, dict) or set(report) != set(SECTIONS):
        return [f"The report needs exactly these sections: {', '.join(SECTIONS)}."]
    wrong, given = [], allowed(facts, names)
    for section in SECTIONS:
        bullets = report[section]
        if not isinstance(bullets, list) or not 1 <= len(bullets) <= MOST:
            wrong.append(f"{section}: write 1 to {MOST} bullets.")
            continue
        for number, b in enumerate(bullets, 1):
            wrong += check_bullet(f"{section}, bullet {number}", section, b, facts, given)
    return wrong


def allowed(facts: list[dict], names: dict[str, str]) -> list[str]:
    """Digits it was given: stand-ins, times such as "first 20 seconds", and places we have no name for. Longest first."""
    given = {*names, *(f[k] for f in facts for k in ("when", "where", "now", "place") if f.get(k) and re.search(r"\d", f[k]))}
    given |= {part for f in facts if f.get("when") for part in re.findall(r"first \d+ seconds|\d+ to \d+ seconds|after \d+ seconds", f["when"])}
    return sorted(given, key=len, reverse=True)


def check_bullet(where: str, section: str, b: object, facts: list[dict], given: list[str]) -> list[str]:
    """What is wrong with one bullet. `section` sets the rules: only a recommendation may say "always"."""
    if not isinstance(b, dict) or set(b) != {"label", "text", "evidence"} or not all(isinstance(b[k], str) and b[k].strip() for k in ("label", "text")) \
            or not isinstance(b["evidence"], list) or not all(isinstance(e, str) for e in b["evidence"]):
        return [f"{where}: it needs a label, a text and a list of evidence IDs."]
    used, wrong = [*b["evidence"], *TOKEN.findall(b["text"])], []
    if unknown := sorted(set(used) - {f["id"] for f in facts}):
        wrong.append(f"{where}: there is no evidence called {', '.join(unknown)}.")
    if not used:
        wrong.append(f"{where}: it names no evidence.")
    if section == "evidence" and not TOKEN.search(b["text"]):
        wrong.append(f"{where}: put the evidence ID in the text, like {{e1}}, so its count is shown.")
    about = " ".join(f["about"] for f in facts if f["id"] in used).lower()
    for plain in (b["label"], TOKEN.sub(" ", b["text"])):
        for phrase in given:
            plain = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", " ", plain, flags=re.I)
        wrong += [f"{where}: {claim}" for claim in claims(section, plain)]
        if "{" in plain or "}" in plain:
            wrong.append(f"{where}: braces are only for evidence IDs in the text, like {{e1}}.")
        if section != "recommendation" and (gun := WEAPON.search(plain)) and gun[0].lower() not in about:
            wrong.append(f"{where}: it speaks of the {gun[0]} but names no evidence about it.")
    if len(b["label"]) > 60 or len(b["text"]) > LONGEST or any(len(re.findall(r"[.!?](?=\s|$)", plan)) > 2 for plan in re.split(PLAN, b["text"])):
        wrong.append(f"{where}: keep the label short and the text to one or two sentences.")
    return wrong


def finish(report: dict, facts: list[dict], names: dict[str, str], team: str) -> list[dict]:
    """The sections as the page shows them: habits that held up first, the rest labelled."""
    out = []
    for section in SECTIONS:
        bullets = [filled(b, facts, names, team) for b in report[section]]
        bullets.sort(key=lambda b: min((RANK.get(v, 3) for v in b["verdicts"]), default=RANK[None]))
        out.append({"name": section, "bullets": bullets})
    return out


def filled(b: dict, facts: list[dict], names: dict[str, str], team: str) -> dict:
    """One bullet with its counts and the real names put in."""
    by_id = {f["id"]: f for f in facts}

    def real(words: str) -> str:
        words = re.sub(rf"\b([Tt]he )?{OPPONENT}\b", lambda _: team, words)
        return re.sub(r"\bplayer (\d+)\b", lambda m: names.get(f"Player {m[1]}", m[0]), words, flags=re.I)

    parts, basis = [], None
    spaced = re.sub(r"(?<=\})\s*(?=\{)", ", ", re.sub(r"(?<=\w)(?=\{)|(?<=\})(?=\w)", " ", b["text"]))  # counts must not run into words or each other
    for n, piece in enumerate(TOKEN.split(spaced)):
        if n % 2 == 0:
            parts += [real(piece)] if piece else []
            continue
        f = by_id[piece]
        parts.append({"count": f"{f['n']}/{f['of']}", "basis": "" if f["basis"] == basis else f["basis"], "about": f"{real(f['about'])}, {f['says']}"})
        basis = f["basis"]
    used = [by_id[e] for e in dict.fromkeys([*TOKEN.findall(b["text"]), *b["evidence"]])]
    return {"label": real(b["label"]), "parts": parts, "verdicts": list(dict.fromkeys(f["verdict"] for f in used if f["verdict"])),
            "habits": list(dict.fromkeys(f["habit"] for f in used if f["habit"])),
            "rests_on": [{"about": real(f["about"]), "says": f["says"], "count": f"{f['n']}/{f['of']}", "basis": f["basis"]} for f in used]}


# ---- the version with AI

SYSTEM = f"""You write a one-page scouting report for a professional VALORANT coach. You get a numbered list of evidence that was counted \
from real matches, and nothing else. Pick what matters most for this map and side, and say it plainly.

Sections:
- evidence: what happened. Every bullet puts at least one evidence ID in its text.
- insight: what the evidence could mean. Word it as a reading ("may", "could", "suggests"), not as fact.
- recommendation: what to practise or try. List the IDs it rests on. Our own counters are ideas you may use or improve. \
To plan for a habit, give both ways in one text: "Safe: ..." waits, baits or goes elsewhere, and "Risky: ..." takes the space and the first fight. Never say that one wins more.

Rules, which are checked by a program:
- Point to evidence by its ID in braces, such as {{e3}}. The app replaces it with the count in "shown_as", so write the sentence around that: \
"They did it in {{e3}}."
- Never write a number, a percentage or a count of your own, in digits or in words such as "half", "twice", "once", "every round", "most rounds" or "always". \
In a recommendation, "always" and "every round" are fine for what the reader should do, not for what {OPPONENT} did. \
Times and names that appear in the evidence, such as "in the first 20 seconds" or "Player 1", are fine as written.
- Put IDs in the text only, not in labels. "evidence" lists every ID the bullet rests on.
- Up to {MOST} bullets a section, each with a short label and one or two short sentences. Fewer good bullets beat more weak ones.
- "result" says how a habit did in the newest matches. Put habits that held up first. Do not build a plan on one that faded or was not tested.
- The data says where an ability was cast from, not where it went, and which weapon was held, not who paid for it. It cannot show what caused a win. \
So do not write "landed", "bought", "paid for", "caused" or "proves".
- "careful" names reasons to doubt a habit. Say the reason in any bullet that rests on that habit, and do not tell the coach to plan around it.
- If a habit is now "from" another place, say so. It moved, it did not stop.
- If the evidence is thin, say so.
- Use the names given: "{OPPONENT}" for the team, or "they"."""

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": list(SECTIONS),
    "properties": {s: {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["label", "text", "evidence"],
        "properties": {"label": {"type": "string"}, "text": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}}},
    }} for s in SECTIONS},
}


def message(facts: list[dict], map_name: str, side: str, us: bool) -> str:
    """Exactly what is sent: counts, and map, agent, ability and place names. No team or player names, dates, coordinates or rounds."""
    habits = {f["habit"]: f for f in facts if f["habit"]}
    return json.dumps({
        "reader": f"The coach of this team ({OPPONENT}), who wants to be harder to read" if us else f"A coach whose team plays against {OPPONENT}",
        "team": OPPONENT, "map": map_name.capitalize(), "side_the_team_is_on": side,
        "evidence": [{"id": f["id"], "what": ", ".join(filter(None, [f["about"], f.get("where"), f.get("when")])) + f" ({f['says']})",
                      "shown_as": f"{f['n']}/{f['of']} {f['basis']}"}
                     | ({"result": {"held up": "held up", "faded": "faded"}.get(f["verdict"], "not tested yet")} if f["verdict"] else {}) for f in facts],
        "careful": [f"{f['name']}: {f['doubt']}" for f in habits.values() if f["doubt"]],
        "our_counters": [f"{f['name']}: {f['counter']}" for f in habits.values() if f["counter"]],
    }, ensure_ascii=False, indent=1)


def tries(first: str, ask: Callable[[str], object], check: Callable[[object], list[str]]) -> tuple[object, list[str], list[str]]:
    """The AI's answer if it passes the check within its tries, every message sent, and what was wrong with the last try."""
    sent: list[str] = []
    wrong: list[str] = []
    for _ in range(TRIES):
        sent.append(first if not wrong else f"{first}\n\nAn earlier try was rejected. Write it again without these mistakes:\n- " + "\n- ".join(wrong))
        found = ask(sent[-1])
        if not (wrong := check(found)):
            return found, sent, []
    return None, sent, wrong
