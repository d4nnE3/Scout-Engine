"""The coach's own players: what each can play, and which fives can fill the line-ups of agents teams really use.

Ratings are typed by the coach. The app never fills one in, averages them or predicts one, and nothing here is linked to a player in the data.
A line-up's count is how often teams played those five agents on the map. It says nothing about how a five would do with it.
"""

import tomllib
from collections import Counter
from collections.abc import Callable, Iterable
from itertools import combinations

import duckdb

from c9hack.analysis.library import FOLDER
from c9hack.analysis.marks import LONGEST_NOTE, LONGEST_WORD, Refused
from c9hack.analysis.wording import nice

FIVE, MOST, SHOWN = 5, 8, 6  # players in a five, players in a roster, and fives the page lists
PLAYS, BEST = 3, 5  # from this rating on a player would play the agent in a match, and the highest rating
LONGEST_NAME = 24
UNREADABLE = "This could not be read. Reload the page and try again."
Ratings = dict[str, dict[str, int]]  # by player ID, then agent


def empty() -> dict:
    return {"players": [], "fives": {}}


# ---- what is saved: {"players": [{id, name, note, ratings, example}], "fives": {map: [player IDs]}}

def _line(words: object, longest: int, what: str) -> str:
    if not isinstance(words, str):
        raise Refused(UNREADABLE)
    words = " ".join(words.split())
    if len(words) > longest or not words.isprintable():
        raise Refused(f"Keep the {what} to {longest} plain letters.")
    return words


def made(said: object, agents: Iterable[str]) -> dict:
    """One player as the page sent it, checked. Agents that are not rated are left out."""
    if not isinstance(said, dict) or not isinstance(said.get("id"), str) or not isinstance(said.get("ratings"), dict):
        raise Refused(UNREADABLE)
    ratings, known = said["ratings"], set(agents)
    if any(a not in known or type(r) is not int or not 1 <= r <= BEST for a, r in ratings.items()):
        raise Refused(UNREADABLE)
    return {"id": said["id"], "name": _line(said.get("name"), LONGEST_NAME, "name"), "note": _line(said.get("note"), LONGEST_NOTE, "note"), "ratings": ratings}


def whole(saved: object) -> bool:
    """Whether what was read from the file is a roster. Somebody may have changed the file by hand."""
    try:
        ids = [p["id"] for p in saved["players"]]
        for p in saved["players"]:
            made(p, p["ratings"])
        return len(set(ids)) == len(ids) <= MOST and all(isinstance(p["example"], bool) for p in saved["players"]) and all(
            len(set(five)) == len(five) == FIVE and set(five) <= set(ids) for five in saved["fives"].values())
    except (Refused, KeyError, TypeError, AttributeError):
        return False


def changed(was: dict, said: dict, agents: Iterable[str], maps: Iterable[str]) -> dict:
    """The roster after one change: a player added or edited, one removed, the example loaded, or a five chosen for a map."""
    players, fives = was["players"], was["fives"]
    ids = [p["id"] for p in players]
    if "player" in said:
        rated = next((p["ratings"] for p in players if isinstance(said["player"], dict) and p["id"] == said["player"].get("id")), {})
        new = made(said["player"], {*agents, *rated})  # an agent rated in another league stays
        if new["id"]:
            if new["id"] not in ids:
                raise Refused("This player was removed. Reload the page.")
            return {"players": [new | {"example": p["example"]} if p["id"] == new["id"] else p for p in players], "fives": fives}
        if len(players) >= MOST:
            raise Refused(f"A roster holds {MOST} players.")
        new |= {"id": next(n for n in map(str, range(1, MOST + 1)) if n not in ids), "example": False}
        return {"players": [*players, new], "fives": fives}
    if "remove" in said:
        gone = said["remove"]
        return {"players": [p for p in players if p["id"] != gone], "fives": {m: five for m, five in fives.items() if gone not in five}}
    if "example" in said:
        if players:
            raise Refused("The example is only for an empty roster.")
        return {"players": example(), "fives": {}}
    five, map_name = said.get("five"), said.get("map")
    if map_name not in set(maps) or len(map_name) > LONGEST_WORD or not isinstance(five, list) or five and not (len(five) == FIVE and len(set(five)) == FIVE and set(five) <= set(ids)):
        raise Refused(UNREADABLE)
    return {"players": players, "fives": {**{m: f for m, f in fives.items() if m != map_name}, **({map_name: [n for n in ids if n in five]} if five else {})}}


def example() -> list[dict]:
    """Six made-up players, each marked as an example wherever they are named."""
    found = tomllib.loads((FOLDER / "example_roster.toml").read_text(encoding="utf-8"))["player"]
    return [made({"id": str(n), "note": "", **p}, p["ratings"]) | {"example": True} for n, p in enumerate(found, 1)]


def called(players: list[dict]) -> dict[str, str]:
    """Each player's name by ID, as shown outside the roster's own cards."""
    return {p["id"]: (p["name"] or f"Player {n}") + (" (example)" if p["example"] else "") for n, p in enumerate(players, 1)}


def chosen(saved: dict, map_name: str) -> dict | None:
    """The five the coach chose for this map: their names, and what each is rated."""
    ids, names = saved["fives"].get(map_name), called(saved["players"])
    return {"names": {n: names[n] for n in ids}, "ratings": {p["id"]: p["ratings"] for p in saved["players"] if p["id"] in ids}} if ids else None


# ---- who can play what

def _seat(agent: str, ratings: Ratings, seats: dict[str, str], tried: set[str]) -> bool:
    """Find the agent a player, moving others to another agent of theirs when that helps. `seats` is who sits where so far, by player."""
    for player, rated in ratings.items():
        if rated.get(agent, 0) >= PLAYS and player not in tried:
            tried.add(player)
            if player not in seats or _seat(seats[player], ratings, seats, tried):
                seats[player] = agent
                return True
    return False


def covered(agents: Iterable[str], ratings: Ratings) -> int:
    """The most of these agents that can be played at once, one each, by players rated 3 or more on them."""
    seats: dict[str, str] = {}
    return sum(_seat(a, ratings, seats, set()) for a in sorted(set(agents)))


def may_join(ratings: Ratings) -> Callable[[set[str], str], bool]:
    """Whether these players can also cover one more agent. What the coach put on the board by hand always stays, even when nobody is rated for it."""
    return lambda team, agent: agent in team or covered({*team, agent}, ratings) > covered(team, ratings)


def who_plays(agents: Iterable[str], ratings: Ratings) -> dict[str, str] | None:
    """A player for each agent: the highest lowest rating, then the highest total. Ties go by the order of the roster. None when it cannot be done."""
    agents, best = sorted(agents), None

    def sit(n: int, taken: tuple[str, ...], low: int, total: int) -> None:
        nonlocal best
        if best and low < best[0]:
            return
        if n == len(agents):
            if best is None or (low, total) > best[:2]:
                best = low, total, taken
            return
        for player, rated in ratings.items():
            if player not in taken and (r := rated.get(agents[n], 0)) >= PLAYS:
                sit(n + 1, (*taken, player), min(low, r), total + r)

    sit(0, (), BEST, 0)
    return dict(zip(agents, best[2], strict=True)) if best else None


def players_for(board: set[str], picked: set[str], ratings: Ratings) -> dict[str, str]:
    """Who plays each agent of a suggested setup. An agent on the board that none of the five is rated for is left without a name."""
    join, team = may_join(ratings), set()
    for agent in [*sorted(picked), *sorted(board - picked)]:
        if join(team, agent):
            team.add(agent)
    return who_plays(team, ratings) or {}


# ---- line-ups

def played(db: duckdb.DuckDBPyConnection, map_name: str) -> list[tuple[tuple[str, ...], int]]:
    """Every five agents a team used on this map, with in how many of its games, most played first. Every team counts."""
    rows = db.execute("SELECT five, count(*) FROM (SELECT list_sort(list(DISTINCT agent)) AS five FROM round_players JOIN games USING (series_id, game_id) "
                      "WHERE map = ? GROUP BY series_id, game_id, team_id) WHERE len(five) = 5 GROUP BY five ORDER BY 2 DESC, 1", [map_name]).fetchall()
    return [(tuple(five), n) for five, n in rows]


def _and(words: Iterable[str], last: str = "and") -> str:
    *most, end = words
    return f"{', '.join(most)} {last} {end}" if most else end


def missing(agents: tuple[str, ...], ratings: Ratings, names: dict[str, str]) -> str:
    """Why these players cannot fill a line-up, in one sentence about the fewest agents that explain it."""
    can = {a: [n for n, rated in ratings.items() if rated.get(a, 0) >= PLAYS] for a in agents}
    if nobody := [a for a in agents if not can[a]]:
        return f"Nobody here is rated {PLAYS} or more on {_and(map(nice, nobody), 'or')}."
    for size in range(2, FIVE + 1):
        for some in combinations(agents, size):
            if len(who := [n for n in ratings if any(n in can[a] for a in some)]) < size:
                return f"Only {_and(names[n] for n in who)} {'is' if len(who) == 1 else 'are'} rated {PLAYS} or more on {_and(map(nice, some))}."
    raise ValueError("These players can fill it")


def line_up(five: tuple[str, ...], played: list[tuple[tuple[str, ...], int]], ratings: Ratings, names: dict[str, str]) -> dict:
    """What one five can do on a map: the most played line-up it can fill, and what it lacks for the most played of all."""
    mine, most = {n: ratings[n] for n in five}, played[0][1]
    fills = [(agents, n) for agents, n in played if covered(agents, mine) == len(agents)]
    found = {"five": list(five), "fills": len(fills), "best": None, "missing": None}
    if fills:
        tries = [(agents, who_plays(agents, mine)) for agents, n in fills if n == fills[0][1]]  # played equally often: the one that suits these players most
        agents, who = max(tries, key=lambda t: _rank(t[1], mine))
        low, total = _rank(who, mine)
        found["best"] = {"maps": fills[0][1], "low": low, "total": total, "agents": [{"agent": nice(a), "player": who[a], "rating": mine[who[a]][a]} for a in agents]}
    if not fills or fills[0][1] < most:
        found["missing"] = missing(played[0][0], mine, names)
    return found


def _rank(who: dict[str, str], ratings: Ratings) -> tuple[int, int]:
    rated = [ratings[player][agent] for agent, player in who.items()]
    return min(rated), sum(rated)


def line_ups(players: list[dict], played: list[tuple[tuple[str, ...], int]]) -> list[dict]:
    """Every five the roster allows, by the lowest rating in its line-up and then the total. Fives that can fill none come last."""
    if not played:
        return []
    ratings, names = {p["id"]: p["ratings"] for p in players}, called(players)
    found = [line_up(five, played, ratings, names) for five in combinations(ratings, FIVE)]
    return sorted(found, key=lambda f: (-f["best"]["low"], -f["best"]["total"]) if f["best"] else (0, 0))


def view(saved: dict, played: list[tuple[tuple[str, ...], int]], agents: list[str], maps: Counter, map_name: str) -> dict:
    """Everything the page draws."""
    fives = line_ups(saved["players"], played)
    top = played[0] if played else None
    return {"players": saved["players"], "names": called(saved["players"]), "most": MOST, "agents": [{"id": a, "name": nice(a)} for a in sorted({*agents, *(a for p in saved["players"] for a in p["ratings"])}, key=nice)],
            "map": map_name, "maps": [{"map": m, "teams": n} for m, n in sorted(maps.items())], "line_ups": len(played), "teams": sum(n for _, n in played),
            "top": {"agents": [nice(a) for a in top[0]], "maps": top[1]} if top else None, "fives": fives[:SHOWN], "of": len(fives), "chosen": saved["fives"].get(map_name, [])}
