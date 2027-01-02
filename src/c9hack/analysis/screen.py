"""Everything the Prep screen shows for one opponent, map and side, in one answer. Each number has its count."""

from math import dist

import duckdb

from c9hack.analysis import tells
from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.library import counter, in_words
from c9hack.analysis.tells import PARTS, Tell, player_has_left, wilson_low
from c9hack.analysis.wording import COMMON, SIDE, WHEN, basis, nice, notes, player_name, subject
from c9hack.config import OUR_TEAMS

WINDOWS = ("setup", "0-20s", "20-40s", "40s+")
SAME_SPOT_CM = 200  # casts this close count as the same spot
FIRST_RATE = (1, 3)  # the habit to plan for first happened in at least a third of the newer rounds
MOVED_TIMES = 3  # later rounds from another zone before we say where a faded habit went


def choices(db: duckdb.DuckDBPyConnection) -> list[dict]:
    """Teams and the maps they have played, most data first."""
    out: dict[str, dict] = {}
    for team, name, map_name, matches, latest in db.execute(
        "SELECT t.team_id, max_by(n.name, t.began), t.map, count(DISTINCT t.series_id), max(t.began)::DATE "
        "FROM turns t JOIN teams n USING (series_id, game_id, team_id) GROUP BY 1, 3 ORDER BY 4 DESC, 3"
    ).fetchall():
        entry = out.setdefault(team, {"id": team, "name": name, "us": team in OUR_TEAMS, "maps": []})
        entry["maps"].append({"map": map_name, "matches": matches, "latest": f"{latest:%b %d}"})
    return sorted(out.values(), key=lambda t: (t["us"], -sum(m["matches"] for m in t["maps"]), t["name"]))


def prep(db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str, check: str | None = None) -> dict | None:
    """None when the team has no rounds for this choice."""
    plan = tells.split(db, team, side, map_name, check)
    if plan is None:
        return None
    matches = [
        {"id": s, "date": f"{began:%b %d}", "opponent": opponent, "rounds": n, "won": won,
         "part": "checked" if s in plan.late else "earlier" if began < plan.cut else "not used"}
        for s, began, opponent, n, won in db.execute(
            "SELECT t.series_id, t.began, max(o.name), count(DISTINCT t.turn), bool_and(us.won) "
            "FROM turns t JOIN teams us USING (series_id, game_id, team_id) "
            "JOIN teams o ON (o.series_id, o.game_id) = (t.series_id, t.game_id) AND o.team_id <> t.team_id "
            "WHERE t.team_id = ? AND t.side = ? AND t.map = ? GROUP BY 1, 2 ORDER BY 2, 1",
            [team, side, map_name],
        ).fetchall()
    ]
    earlier = [m for m in matches if m["part"] == "earlier"]
    cards = [tell_card(db, tell, plan) for tell in tells.prep(db, team, side, map_name, check)]
    anywhere = tells.split(db, team, side, None, check)
    return {
        "team": team, "side": side, "map": map_name, "check": check,
        "matches": matches,
        "earlier": {"matches": len(earlier), "rounds": sum(m["rounds"] for m in earlier)},
        "checked": {"matches": len(plan.late), "rounds": sum(m["rounds"] for m in matches if m["part"] == "checked"),
                    "from": f"{plan.cut:%b %d}"},
        "any_map": _any_map(db, plan, anywhere),
        "tells": in_order(cards, us=team in OUR_TEAMS),
        "casts": _casts(db, plan),
    }


def in_order(cards: list[dict], us: bool = False) -> list[dict]:
    """The order the screen shows: plan for first, held up, faded, then unsure. Numbers follow it.

    For our own team, the most predictable come first inside each group.
    """
    first = plan_first(cards)
    group = {"held up": 1, "faded": 2}
    if us:
        cards = sorted(cards, key=lambda c: -wilson_low(c["later"]["rounds"], c["later"]["of"] or 1))
    cards = sorted(cards, key=lambda c: 0 if c is first else group.get(c["verdict"], 3))
    return [{"number": n, "first": c is first, "dependable": dependable(c), **c} for n, c in enumerate(cards, 1)]


def dependable(card: dict) -> bool:
    part, whole = FIRST_RATE
    return card["verdict"] == "held up" and not card["doubt"] and card["later"]["rounds"] * whole >= part * card["later"]["of"]


def plan_first(cards: list[dict]) -> dict | None:
    """The habit to plan for first: it held up, and was the most reliable when we checked it.

    Reliable is the low end of the Wilson interval on the newer rounds. A habit is passed over if it was rare in the
    newer rounds, rests on 1 or 2 of them, is shared by most teams, or belongs to someone who has since stopped
    playing or used another agent here.
    """
    return max(filter(dependable, cards), key=lambda c: wilson_low(c["later"]["rounds"], c["later"]["of"]), default=None)


def doubt(db: duckdb.DuckDBPyConnection, tell: Tell, plan: tells.Split) -> str | None:
    """The one reason a coach most needs before trusting this habit, short enough for the list."""
    if other := other_agent(db, tell, plan):
        return other
    if player_has_left(db, tell):
        return "Whoever did this was not in their newest match"
    if tell.weak:
        return f"Only {tell.late_rounds} newer round{'s' * (tell.late_rounds != 1)}, so this could be chance"
    if tell.base_rounds >= COMMON * tell.base_eligible:
        return "Most teams do this too"
    return None


def other_agent(db: duckdb.DuckDBPyConnection, tell: Tell, plan: tells.Split) -> str | None:
    """Says so when a player habit is on an agent they did not use here in the matches kept for checking."""
    if tell.habit.kind != "player":
        return None
    used = [agent for (agent,) in db.execute(
        "SELECT DISTINCT agent FROM played JOIN turns USING (turn) "
        "WHERE player_id = ? AND map = ? AND list_contains(?, series_id) ORDER BY 1",
        [tell.habit.who, plan.map, list(plan.late)],
    ).fetchall()]
    if tell.habit.needs in used:
        return None
    here = f"on {plan.map.capitalize()} {'on' if len(plan.late) == 1 else 'since'} {plan.cut:%b %d}"
    if not used:
        return f"Did not play {here}"
    return f"Played {' and '.join(map(nice, used))} {here}, not {nice(tell.habit.needs)}"


def starts(db: duckdb.DuckDBPyConnection) -> dict[str, dict[str, list[int]]]:
    """Where each side starts on each map: the middle of every team's start. The only landmarks the data gives."""
    out: dict[str, dict[str, list[int]]] = {}
    for map_name, side, x, y in db.execute(
        "SELECT map, side, median(start_x), median(start_y) FROM round_teams JOIN games USING (series_id, game_id) "
        "GROUP BY 1, 2 ORDER BY 1, 2"
    ).fetchall():
        out.setdefault(map_name, {})[SIDE[side]] = [round(x), round(y)]
    return out


def _any_map(db: duckdb.DuckDBPyConnection, plan: tells.Split, anywhere: tells.Split) -> dict:
    """What any-map habits were found in. That can include this map, even when it has no earlier match of its own."""
    here, others = db.execute(
        "SELECT count(DISTINCT turn) FILTER (map = $map), count(DISTINCT series_id) FILTER (map <> $map) FROM turns "
        "WHERE team_id = $team AND side = $side AND began < $cut",
        {"map": plan.map, "team": plan.team, "side": plan.side, "cut": anywhere.cut},
    ).fetchone()
    return {"rounds_here": here, "matches_elsewhere": others}


def _casts(db: duckdb.DuckDBPyConnection, plan: tells.Split) -> list[list]:
    """All utility on this map in the earlier matches: x, y, window, turn. For the heat map only."""
    return [
        [round(x), round(y), WINDOWS.index(win), turn]
        for x, y, win, turn in db.execute(
            "SELECT x, y, win, turn FROM used JOIN turns USING (turn) "
            "WHERE team_id = ? AND side = ? AND map = ? AND began < ? ORDER BY turn, seconds",
            [plan.team, plan.side, plan.map, plan.cut],
        ).fetchall()
    ]


def tell_card(db: duckdb.DuckDBPyConnection, tell: Tell, plan: tells.Split) -> dict:
    h = tell.habit
    weapon = h.action in ("operator", "odin")
    who = player_name(db, h.who) if h.kind == "player" else None
    rounds = evidence_rounds(db, tell)
    done = [r for r in rounds if r["did"]]
    words = {"ability": nice(h.action), "zone": f"Zone {h.zone}", "player": who or "", "when": WHEN[h.window]}
    moved = _moved(db, tell)
    other, plans = other_agent(db, tell, plan), counter(h, SIDE[tell.split.side], words)
    return {
        "claim": subject(db, tell), "kind": h.kind, "action": nice(h.action),
        "group": "weapon" if weapon else GROUP_OF[h.action], "agent": None if h.kind == "team" or
        (weapon and h.kind == "map") else nice(h.needs), "player": who, "zone": h.zone or None, "window": h.window,
        "when": WHEN[h.window], "any_map": h.kind != "map",
        "piece": piece(h), "key": {"kind": h.kind, "needs": h.needs, "action": h.action, "window": h.window, "who": h.who},  # what a coach's mark is kept under
        "needs": f"with a team loadout {h.needs}" if h.kind == "team" else None, "basis": basis(tell),
        "doubt": doubt(db, tell, plan), "one_match": tell.matches == 1,
        "earlier": {"rounds": tell.rounds, "of": tell.eligible, "matches": tell.matches,
                    "of_matches": len({r["match"] for r in rounds if r["part"] == "earlier"})},
        "others": {"rounds": tell.base_rounds, "of": tell.base_eligible, "teams": tell.base_teams},
        "later": {"rounds": tell.late_rounds, "of": tell.late_eligible, "matches": len(tell.split.late),
                  "from": f"{tell.split.cut:%b %d}"},
        "verdict": tell.verdict, "notes": notes(db, tell) + ([other] if other else []), "same_spot": same_spot(tell, rounds), "moved": moved,
        "counter": _less_often(tell, moved) if tell.verdict == "faded" else in_words(plans),
        "plans": None if tell.verdict == "faded" else plans, "answer": in_words(plans),  # the answer to it even when it faded, for a coach who plans for it anyway
        "lost": {"rounds": sum(not r["won"] for r in done), "of": len(done)},
        "evidence": rounds,
        "spots": [[*spot, r["part"] == "later"] for r in done if r["map"] == plan.map for spot in r["spots"]],
    }


def piece(h: tells.Habit) -> dict | None:
    """The habit as a What If piece. None when the board has no piece for it, such as an Odin."""
    part = WINDOWS.index(h.window) if h.window in WINDOWS else 0  # weapons at round start belong to the part before it
    if h.action == "operator":
        return {"kind": "h" if h.zone else "o", "agent": h.needs if h.kind == "player" else "", "ability": "", "zone": h.zone, "part": part}
    if h.action == "odin":
        return None
    return {"kind": "c", "agent": h.needs, "ability": h.action, "zone": h.zone, "part": part}  # zone 0: from anywhere


def same_spot(tell: Tell, rounds: list[dict]) -> dict | None:
    """How many newer rounds used an exact spot from earlier. A zone can hold up while the spot inside it changes."""
    if tell.habit.kind != "map" or tell.habit.action == "operator" or not tell.late_rounds:
        return None
    old = [spot for r in rounds if r["did"] and r["part"] == "earlier" for spot in r["spots"]]
    new = [r["spots"] for r in rounds if r["did"] and r["part"] == "later"]
    known = sum(any(dist(a, b) <= SAME_SPOT_CM for a in spots for b in old) for spots in new)
    return {"rounds": known, "of": len(new)}


def _less_often(tell: Tell, moved: list[dict]) -> str:
    """Always gives the old spot's own count, because a faded habit can still happen."""
    now = f"{tell.late_rounds}/{tell.late_eligible} newer rounds"
    if not moved:
        return f"Do not build a plan around this. It happened in {now}, less often than before."
    places = " and ".join(f"Zone {m['zone']} in {m['rounds']}/{m['of']}" for m in moved)
    return f"Do not plan for this spot{' alone' if tell.late_rounds else ''}. It came from Zone {tell.habit.zone} in {now}, {places}."


def evidence_rounds(db: duckdb.DuckDBPyConnection, tell: Tell) -> list[dict]:
    """Every round where the habit could have happened, and the spots where it did."""
    s, h = tell.split, tell.habit
    values = {"team": s.team, "side": s.side, "map": s.map, "cut": s.cut, "late": list(s.late)}
    spots: dict[int, list[list[int]]] = {}
    weapon = h.action in ("operator", "odin")
    if not weapon or h.kind == "map":
        source = "held" if weapon else "used"
        for turn, x, y in db.execute(
            PARTS + f"SELECT turn, x, y FROM {source} JOIN part USING (turn) WHERE part IN ('early', 'late') "
            f"AND {'weapon' if weapon else 'ability'} = $action AND win = $win AND $zone IN (0, zone) "
            "AND $who IN ('', player_id)" + ("" if weapon else " AND agent = $needs") + " ORDER BY turn, seconds",
            values | {"action": h.action, "win": h.window, "zone": h.zone, "who": h.who}
            | ({} if weapon else {"needs": h.needs}),
        ).fetchall():
            spots.setdefault(turn, []).append([round(x), round(y)])
    habit = {"kind": h.kind, "needs": h.needs, "who": h.who}
    did = {
        turn
        for (turn,) in db.execute(
            "SELECT turn FROM did WHERE (kind, needs, action, zone, win, who) = ($kind, $needs, $action, $zone, $win, $who)",
            habit | {"action": h.action, "zone": h.zone, "win": h.window},
        ).fetchall()
    }
    return [
        {"part": "later" if part == "late" else "earlier", "match": series, "date": f"{began:%b %d}",
         "opponent": opponent, "map": map_name, "round": number, "won": won, "did": turn in did,
         "spots": spots.get(turn, [])}
        for turn, part, series, began, opponent, map_name, number, won in db.execute(
            PARTS + "SELECT DISTINCT turn, part, t.series_id, t.began, o.name, t.map, t.round, t.won "
            "FROM could JOIN part p USING (turn) JOIN turns t USING (turn) JOIN teams o "
            "ON (o.series_id, o.game_id) = (t.series_id, t.game_id) AND o.team_id <> t.team_id "
            "WHERE part IN ('early', 'late') AND (kind, needs, who) = ($kind, $needs, $who) ORDER BY turn",
            values | habit,
        ).fetchall()
    ]


def _late_spots(db: duckdb.DuckDBPyConnection, tell: Tell, zone: int) -> list[list[int]]:
    """Where a habit's ability was cast from in one zone in the newer matches. For naming the place."""
    s, h = tell.split, tell.habit
    return [[round(x), round(y)] for x, y in db.execute(
        PARTS + "SELECT x, y FROM used JOIN part USING (turn) WHERE part = 'late' AND ability = $action AND win = $win "
        "AND zone = $zone AND agent = $needs ORDER BY turn, seconds",
        {"team": s.team, "side": s.side, "map": s.map, "cut": s.cut, "late": list(s.late), "needs": h.needs,
         "action": h.action, "win": h.window, "zone": zone}).fetchall()]


def _moved(db: duckdb.DuckDBPyConnection, tell: Tell) -> list[dict]:
    """For a faded map habit: other zones the same ability came from later, in the same time window."""
    s, h = tell.split, tell.habit
    if tell.verdict != "faded" or h.kind != "map" or h.action == "operator":
        return []
    return [
        {"zone": zone, "rounds": n, "of": tell.late_eligible, "spots": _late_spots(db, tell, zone)}
        for zone, n in db.execute(
            PARTS + "SELECT zone, count(DISTINCT turn) AS n FROM did JOIN part USING (turn) WHERE part = 'late' "
            "AND (kind, needs, action, win) = ('map', $needs, $action, $win) AND zone <> $zone "
            "GROUP BY 1 HAVING n >= $times ORDER BY 2 DESC, 1 LIMIT 2",
            {"team": s.team, "side": s.side, "map": s.map, "cut": s.cut, "late": list(s.late),
             "needs": h.needs, "action": h.action, "win": h.window, "zone": h.zone, "times": MOVED_TIMES},
        ).fetchall()
    ]
