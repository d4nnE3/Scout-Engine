"""The local web app: a small server from Python's standard library, reachable only from this computer.

It answers questions from `derived/matches.duckdb` and serves the page. Match data never leaves the computer. The one exception is AI for
the coaching report and the What If board: with an API key set, and only when the coach presses the button, `ai.py` sends counts and
rates with no team or player names in them.
"""

import json
import sys
import threading
import traceback
import webbrowser
from collections import Counter
from collections.abc import Callable
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic
from types import SimpleNamespace
from typing import NoReturn
from urllib.parse import parse_qs, urlsplit

import duckdb

from c9hack import ai, signin
from c9hack.analysis import board, board_test, library, places, plan, record, report, screen, tells, whatif
from c9hack.analysis.economy import timeline
from c9hack.analysis.filters import Filters, options
from c9hack.analysis.kills import CHOICES, RAW, busiest, heat
from c9hack.analysis.operator import operator
from c9hack.analysis.shapes import areas, cast_squares, ground_of, map_shape
from c9hack.analysis.utility import utility
from c9hack.analysis.wording import nice, player_name
from c9hack.analysis.zones import CELL_CM, Zones, load_zones
from c9hack.config import APP_NAME, DERIVED, DataMissing, data_dir
from c9hack.pipeline.leagues import BY_ID, DEFAULT, LEAGUES, League
from c9hack.pipeline.store import open_store

HOST = "127.0.0.1"
STATIC = Path(__file__).parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".txt": "text/plain"}
WEAPONS = ("operator", "odin")
SIDES = {"attack": "attacker", "defense": "defender"}
QUESTIONS = {"leagues", "choices", "dashboard", "opponents", "opponent", "match", "prep", "utility", "operator", "report", "board", "plan"}  # what the page may ask
SIGNED_OUT = {"problem": "signed out", "title": "You are signed out. Reload this page to sign in.", "fix": ""}
WRITES = {"/api/report": "ai_report", "/api/plan": "ai_plan"}  # what it may ask the AI for


class Problem(Exception):
    """Something the person can fix. The page shows `title` and `fix`."""

    def __init__(self, status: HTTPStatus, kind: str, title: str, fix: str = "", **more: object):
        super().__init__(title)
        self.status, self.body = status, {"problem": kind, "title": title, "fix": fix, **more}


class Answers:
    """One league's database connection, used by one request at a time. The first one also hands out the others."""

    def __init__(self, folder: Path = DERIVED, league: League = DEFAULT):
        self.derived, self.league = folder, league
        self.folder, self.lock = league.folder(folder), threading.Lock()
        self.others: dict[str, Answers] = {league.id: self}
        self.db: duckdb.DuckDBPyConnection | None = None
        self.maps: dict = {}
        self.owner: dict = {}  # the named place each square belongs to
        self.zones: Zones = {}
        self.older: duckdb.DuckDBPyConnection | None = None  # last season, for the What If board's wider choice
        self.kept: dict = {}  # answers What If asks for on every move

    def of(self, league: str) -> Answers:
        """The same answers for another league. Each has its own database, so nothing is ever added across them."""
        if league and league not in BY_ID:
            raise Problem(HTTPStatus.NOT_FOUND, "not read", "We do not have this league.", "The address may be mistyped.")
        return self.others.setdefault(league or self.league.id, Answers(self.derived, BY_ID.get(league, self.league)))

    def leagues(self, _: dict[str, str]) -> dict:
        """Every league the app can show, and which have been read. `home` is the Cloud9 team that played in it."""
        return {"leagues": [{"id": x.id, "name": x.name, "home": x.us and library.OUR_NAMES[x is not DEFAULT], "low_rate": x.low_rate,
                             "read": (x.folder(self.derived) / "matches.duckdb").is_file()} for x in LEAGUES]}

    def ready(self) -> duckdb.DuckDBPyConnection:
        """Open the database on first use, so the page can explain a missing one instead of not starting."""
        if self.db:
            return self.db
        path = self.folder / "matches.duckdb"
        if not path.is_file():
            try:
                data_dir()
            except DataMissing as missing:
                title, _, fix = str(missing).partition("\n")
                raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "no data", title, fix) from missing
            if self.league is not DEFAULT:
                raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "not read", f"{self.league.name} has not been read yet.",
                              f"Run this in another terminal window, then reload this page:\n  {self.command}")
            raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "no database", "No matches have been read yet.",
                          "Stop the app, run this, then start it again:\n  uv run c9hack build")
        try:
            db = open_store(path)
            zones = load_zones(db, self.folder / "zones.json")
            tells.prepare(db, zones)
            self.maps, self.owner = drawing(db, zones)
            self.zones = zones
        except duckdb.Error as error:
            raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "no database", "The match database could not be opened.",
                          f"If a build is running, wait for it. Otherwise delete {path} and run:\n  {self.command}") from error
        self.db = db
        return db

    @property
    def command(self) -> str:
        return "uv run c9hack build" + ("" if self.league is DEFAULT else f" --league {self.league.id}")

    def choices(self, _: dict[str, str]) -> dict:
        db = self.ready()
        file = self.folder / "held-up.json"
        fresh = file.is_file() and file.stat().st_mtime >= (self.folder / "matches.duckdb").stat().st_mtime
        league = json.loads(file.read_text(encoding="utf-8")) if fresh else None
        return {"app": APP_NAME, "league_id": self.league.id, "teams": screen.choices(db), "league": league, **self.maps}

    def prep(self, asked: dict[str, str]) -> dict:
        db, (team, side, map_name) = self.ready(), self.choice(asked)
        found = screen.prep(db, team, side, map_name, asked.get("check") or None)
        if not found:
            self.no_rounds(asked)
        return name_habits(found, self.owner.get(map_name, {}), self.maps["typed"].get(map_name, {}), self.maps["names"].get(map_name, {}))

    def brief(self, asked: dict[str, str]) -> tuple[dict, list[dict], dict[str, str]]:
        """What a report is written from: the Prep answer, the numbered evidence, and the names behind its stand-ins."""
        found = self.prep(asked)
        owner, called = self.owner.get(found["map"], {}), self.maps["names"].get(found["map"], {})
        return found, *report.evidence(self.db, found, asked["side"], (lambda x, y: places.at(owner, x, y)) if owner else None,
                                       lambda zone: called.get(zone, f"Zone {zone}"))

    def about(self, team: str) -> tuple[str, bool]:
        found = next(t for t in screen.choices(self.db) if t["id"] == team)
        return found["name"], found["us"]

    def report(self, asked: dict[str, str]) -> dict:
        """The report without AI, and what would be sent if the coach asked for one with it."""
        found, facts, names = self.brief(asked)
        name, us = self.about(found["team"])
        words = report.message(facts, found["map"], asked["side"], us)
        return {**{k: found[k] for k in ("map", "earlier", "checked", "any_map")},
                "habits": [{k: t[k] for k in ("number", "zone", "place", "any_map")} | {"name": " ".join(filter(None, [t["agent"], t["action"]]))} for t in found["tells"]],
                "sections": report.finish(report.write(facts, asked["side"], us), facts, names, name),
                "ai": {"on": bool(ai.key()), "model": ai.MODEL, "sends": sending([words])}}

    def ai_report(self, asked: dict[str, str]) -> dict:
        """The same report written by AI. The lock is let go before asking, so the rest of the app still works meanwhile."""
        with self.lock:
            found, facts, names = self.brief(asked)
            name, us = self.about(found["team"])
        words, sent = report.message(facts, found["map"], asked["side"], us), []

        def ask(messages: list[dict]) -> object:
            sent.append(messages[0]["content"])
            return ai.ask(report.SYSTEM, messages, report.SCHEMA)

        try:
            written, _, wrong = report.with_ai(facts, names, words, ask)
        except ai.NoAnswer as error:
            return {"sections": None, "why": str(error), "sent": None if isinstance(error, ai.NotSent) else sending(sent)}
        if not written:
            return {"sections": None, "why": f"The AI's report did not pass our checks, twice. The last problem: {wrong[0]}", "sent": sending(sent)}
        return {"sections": report.finish(written, facts, names, name), "why": "", "sent": sending(sent)}

    def area(self, map_name: str) -> Callable[[float, float], str] | None:
        return places.site_of(places.listed().get(map_name, []))

    def last_season(self) -> duckdb.DuckDBPyConnection | None:
        """The league's earlier season, cut into this season's zones, when both have been read."""
        wider = BY_ID.get(self.league.wider or "")
        path = wider and wider.folder(self.derived) / "matches.duckdb"
        if not self.older and path and path.is_file():
            older = open_store(path)
            tells.prepare(older, self.zones)
            self.older = older
        return self.older

    def test_board(self) -> None:
        """Test the What If board on the newest matches, with and without last season. Run after matches are read."""
        db, older = self.ready(), self.last_season()
        cuts = board_test.cuts(db)

        maps = board_test.every_map(db, self.area)
        usual, buys = board_test.run(maps, *cuts), board_test.by_vote(self.league.id, board_test.run(maps, *cuts, buys=True))
        board_test.save(self.folder, usual, board_test.run(board_test.every_map(db, self.area, older), *cuts) if older else None, buys)

    def keep(self, key: tuple, find: Callable[[], object]) -> object:
        if key not in self.kept:
            self.kept[key] = find()
        return self.kept[key]

    def set_up(self, asked: dict[str, str]) -> SimpleNamespace:
        """What every What If question needs. A board is asked about on every move, so all but the counting is kept."""
        db, (team, side, map_name) = self.ready(), self.choice(asked)
        name = self.keep(("teams",), lambda: {t["id"]: t["name"] for t in screen.choices(db)}).get(team)
        if not name or map_name not in self.zones:
            self.no_rounds(asked)
        wide = asked.get("wide") == "1" and self.last_season() is not None
        older, area = self.older if wide else None, self.area(map_name)
        rounds = self.keep(("rounds", map_name, wide), lambda: board_test.with_older(board.load(db, map_name, area), older, map_name, area))
        kits = self.keep(("kits",), lambda: board.kits(db))
        zones = sorted(set(self.zones[map_name].values()))
        called = {zone: self.maps["names"].get(map_name, {}).get(zone, f"Zone {zone}") for zone in zones}
        scores = self.keep(("tested",), lambda: board_test.saved(self.folder))
        tested = whatif.Tested(scores.get("wider"), None) if wide else whatif.Tested(scores.get("usual"), scores.get("buys"))
        try:
            pieces = whatif.read(asked.get("board", ""), set(zones), kits)
        except whatif.BadBoard as wrong:
            raise Problem(HTTPStatus.BAD_REQUEST, "bad board", "This board could not be read.", f"The address may be mistyped: {wrong}.") from wrong

        def answer(pieces: list[board.Piece], part: str) -> tuple[dict, board.Similar]:
            return whatif.answer(rounds, side, team, pieces, part, tested, called.__getitem__)

        return SimpleNamespace(db=db, team=team, name=name, side=side, map=map_name, wide=wide, older=older, rounds=rounds, kits=kits, called=called,
                               pieces=pieces, part=board.PARTS[int(asked["when"]) if asked.get("when") in ("0", "1", "2", "3") else 0], answer=answer)

    def board(self, asked: dict[str, str]) -> dict:
        """One What If board. `side` is the opponent's, as everywhere else."""
        on = self.set_up(asked)
        found, some = on.answer(on.pieces, on.part)
        called = self.keep(("names", on.wide), lambda: board.team_names(on.db, on.older))
        return {"map": on.map, "wide": {"on": on.wide, "can": bool(self.last_season()), "name": BY_ID[self.league.wider].name if self.league.wider else None},
                "agents": self.keep(("agents", on.map, on.team, on.side), lambda: board.agents(on.db, on.map, on.team, on.side)),
                "kits": self.keep(("kit names",), lambda: whatif.kits_in_words(on.kits)), "buys": board.BUYS, **found,
                "examples": whatif.examples(on.rounds, some.rounds, on.side, called), "habits": self.habits_for(asked, on.part, on.pieces),
                "ai": {"on": bool(ai.key()), "model": ai.MODEL}}

    def habits_for(self, asked: dict[str, str], part: str, pieces: list[board.Piece] = ()) -> list[dict]:
        """The opponent's habits in this part of the round, those on the board first."""
        asked = {k: asked[k] for k in ("team", "side", "map")}
        try:
            found = self.keep(("prep", *asked.values()), lambda: self.prep(asked))
        except Problem:
            return []  # the opponent never played this side here
        on = {(p.kind, p.agent, p.ability, p.zone) for p in pieces if p.theirs}
        rows = [t | {"on_board": (whatif.CODES[t["piece"]["kind"]], t["piece"]["agent"], t["piece"]["ability"], t["piece"]["zone"]) in on}
                for t in found["tells"] if t["piece"] and board.PARTS[t["piece"]["part"]] == part]
        return sorted(({k: v for k, v in t.items() if k not in ("evidence", "spots", "notes")} for t in rows), key=lambda t: (not t["on_board"], t["number"]))

    def desk(self, asked: dict[str, str]) -> tuple[plan.Desk, str, SimpleNamespace]:
        """What the AI may use for this board, and the first message to it."""
        on, mode = self.set_up(asked), asked.get("mode")
        if mode not in plan.MODES:
            raise Problem(HTTPStatus.BAD_REQUEST, "bad choice", "Choose our plan, or a counter to theirs.")
        desk = plan.Desk(on.rounds, on.side, on.team, on.called, on.kits, lambda pieces, part: on.answer(pieces, part)[0], lambda part: self.habits_for(asked, part),
                         [p["name"] for p in places.listed().get(on.map, [])])
        return desk, plan.message(desk, on.pieces, on.part, mode, on.map), on

    def plan(self, asked: dict[str, str]) -> dict:
        """Exactly what would be sent first, for the coach to read before asking."""
        with_board = self.desk(asked)[1]
        return {"sends": plan_sending([with_board])}

    def ai_plan(self, asked: dict[str, str]) -> dict:
        """The AI's plan. The lock is only held while we count, so the rest of the app still works meanwhile."""
        with self.lock:
            desk, first, on = self.desk(asked)
        until = monotonic() + plan.SECONDS

        def use(name: str, about: dict) -> str:
            with self.lock:
                return desk.use(name, about)

        messages: list[dict] = []

        def ask(now: list[dict]) -> object:
            nonlocal messages
            messages = now
            return ai.ask_with_lookups(plan.SYSTEM, now, plan.SCHEMA, list(plan.LOOKUP.values()), use, until, plan.LOOKUPS)

        try:
            written, _, wrong = plan.with_ai(desk, first, ask)
        except ai.NoAnswer as error:
            return {"plan": None, "why": str(error), "sent": None if isinstance(error, ai.NotSent) else plan_sending(plan.as_sent(messages))}
        if not written:
            return {"plan": None, "why": f"The AI's plan did not pass our checks, twice. The last problem: {wrong[0]}", "sent": plan_sending(plan.as_sent(messages))}
        return {"plan": plan.finish(written, desk, on.name), "why": "", "sent": plan_sending(plan.as_sent(messages))}

    def utility(self, asked: dict[str, str]) -> dict:
        return self.browse(asked, lambda db, where, filters: utility(db, *where, filters))

    def operator(self, asked: dict[str, str]) -> dict:
        weapon = asked.get("weapon") or WEAPONS[0]
        if weapon not in WEAPONS:
            raise Problem(HTTPStatus.BAD_REQUEST, "bad choice", "Choose the Operator or the Odin.")


        def view(db: duckdb.DuckDBPyConnection, where: tuple, filters: Filters) -> dict:
            """The timeline shows the match asked for, or the newest one the filters leave."""
            found, (team, _, map_name) = operator(db, *where, weapon, filters), where
            shown = [m["id"] for m in found["matches"]]
            series = asked["match"] if asked.get("match") in shown else next(iter(shown), "")
            return {**found, "timeline": timeline(db, series, map_name, team, weapon, filters),
                    "instead": bool(asked.get("match")) and series != asked["match"]}

        return self.browse(asked, view)

    def browse(self, asked: dict[str, str], view: Callable) -> dict:
        """The parts Utility and Operator share: the match-up, its filters and what each filter can be set to."""
        db, where = self.ready(), self.choice(asked)
        can = options(db, *where)
        if not can["agents"]:
            self.no_rounds(asked)
        for player in can["players"]:
            player["name"] = player_name(db, player["id"])
        for agent in can["agents"]:
            agent["name"] = nice(agent["id"])
        can["five"]["agents"] = [nice(a) for a in can["five"]["agents"]]
        filters = Filters(asked.get("patch", ""), asked.get("five") == "1", asked.get("player", ""),
                          asked.get("agent", ""), asked.get("ability", ""))
        return {"map": where[2], "options": can, **view(db, where, filters)}

    def dashboard(self, _: dict[str, str]) -> dict:
        db = self.ready()
        try:
            ours = library.OUR_NAMES[self.league is not DEFAULT]
            coming, past = library.events(date.today(), ours)
            found = record.dashboard(db)
            since, covered = library.results(ours, found.pop("newest", None))
        except (ValueError, TypeError) as error:
            raise bad_file(error) from error
        ids = {name.casefold(): team for team, names in record.team_names(db).items() for name in names}
        return {**found, "past_events": past, "covered": covered, "since": [
            {"date": record.day(r["date"]), "event": r["event"], "source": r["source"], "opponent": r["opponent"],
             "maps": [{"map": m.lower(), "score": us, "against": them} for m, us, them in r["maps"]],
             "maps_won": (won := sum(us > them for _, us, them in r["maps"])), "maps_lost": len(r["maps"]) - won} for r in since], "events": [
            {"date": record.day(e["date"]), "event": e["event"], "source": e["source"], "opponent": e.get("opponent"),
             "team": ids.get(e.get("opponent", "").casefold())} for e in coming]}

    def opponents(self, _: dict[str, str]) -> dict:
        db = self.ready()
        return {"teams": record.opponents(db), "covers": record.everything(db)}

    def opponent(self, asked: dict[str, str]) -> dict:
        found = record.opponent(self.ready(), asked.get("team", "")) or self.not_held("team")
        return {**found, "heat": self.heat(asked, found["id"], [m["map"] for m in found["maps"]])}

    def match(self, asked: dict[str, str]) -> dict:
        """The heat map is about the team chosen on it, or the one this page was opened from, or whichever is not ours."""
        found = record.match(self.ready(), asked.get("match", "")) or self.not_held("match")
        teams = [t["id"] for t in sorted(found["teams"], key=lambda t: t["us"])]
        team = next((t for t in (asked.get("of"), asked.get("team")) if t in teams), teams[0])
        return {**found, "heat": self.heat(asked, team, [g["map"] for g in found["games"]], found["id"])}

    def heat(self, asked: dict[str, str], team: str, maps: list[str], series: str = "") -> dict:
        """Kills and deaths for one team on one map. A choice that does not exist here falls back to everything."""
        map_name = asked["map"] if asked.get("map") in maps else maps[0]
        rounds, side = asked.get("rounds", ""), asked.get("half", "")
        rounds = rounds if rounds in CHOICES or (series and rounds.isdigit()) else ""
        choice = team, map_name, series, asked.get("who", ""), side if side in RAW else ""
        found = heat(self.ready(), *choice, rounds)
        if rounds.isdigit() and int(rounds) not in found["numbers"]:
            found = heat(self.ready(), *choice, "")  # this map had no such round
        owner = self.owner.get(map_name, {})
        return {**found, "places": busiest(found["events"], lambda x, y: places.at(owner, x, y)) if owner else {}}

    @staticmethod
    def not_held(what: str) -> NoReturn:
        raise Problem(HTTPStatus.NOT_FOUND, "not held", f"We do not have this {what}.",
                      "It may be left out because GRID marked it invalid, or the address may be mistyped.")

    @staticmethod
    def choice(asked: dict[str, str]) -> tuple[str, str, str]:
        if asked.get("side") not in SIDES:
            raise Problem(HTTPStatus.BAD_REQUEST, "bad choice", "Choose attack or defense.")
        return asked.get("team", ""), SIDES[asked["side"]], asked.get("map", "")

    def no_rounds(self, asked: dict[str, str]) -> NoReturn:
        team = asked.get("team", "")
        other = next((t for t in screen.choices(self.ready()) if t["id"] == team), None)
        if other and asked.get("check") and asked.get("map") in [m["map"] for m in other["maps"]]:
            raise Problem(HTTPStatus.NOT_FOUND, "no rounds", f"{other['name']} did not play that match here.",
                          "Check against their newest match instead.",
                          suggest={"team": team, "map": asked["map"], "side": asked["side"]})
        fix = f"{other['name']} has the most matches on {other['maps'][0]['map'].capitalize()}." if other else ""
        raise Problem(HTTPStatus.NOT_FOUND, "no rounds", "No rounds for this choice.", fix,
                      suggest={"team": team, "map": other["maps"][0]["map"], "side": asked["side"]} if other else None)


def sending(messages: list[str]) -> dict:
    """What goes to the AI service, laid out for the coach to read. Each message is one try."""
    return laid_out(ai.request(report.SYSTEM, [], report.SCHEMA), messages)


def plan_sending(messages: list[str]) -> dict:
    """The same for a plan. After the first message come the answers to what the AI looked up."""
    return laid_out(ai.request(plan.SYSTEM, [], plan.SCHEMA, list(plan.LOOKUP.values())), messages)


def laid_out(whole: dict, messages: list[str]) -> dict:
    return {"instructions": whole.pop("system"), "messages": messages, "settings": json.dumps({k: v for k, v in whole.items() if k != "messages"}, indent=1)}


def drawing(db: duckdb.DuckDBPyConnection, zones: Zones) -> tuple[dict, dict]:
    """What the page needs to draw and name every map, and the place each square belongs to."""
    ground, starts, typed = ground_of(db), screen.starts(db), names(zones)
    filled = {m: areas(cells, ground[m]) for m, cells in zones.items()}
    known = {m: places.on_map(found, set(filled[m]), starts.get(m, {})) for m, found in places.listed().items() if m in filled}
    points = {m: places.on_floor(found, set(filled[m])) for m, found in known.items()}
    owner = {m: places.nearest(set(cells), points.get(m, {})) for m, cells in filled.items()}
    casts = cast_squares(db)
    labels = {m: places.label(cells, known.get(m, []), owner[m], casts.get(m)) for m, cells in filled.items()}
    return {
        "shapes": {m: map_shape(cells, ground[m]) for m, cells in zones.items()},
        "names": {m: found | typed.get(m, {}) for m, (found, _) in labels.items()},
        "places": {m: [{"name": p["name"], "area": p["area"], "at": [round((c + 0.5) * CELL_CM) for c in points[m][p["name"]]]}
                       for p in found] for m, found in known.items()},
        "pictures": places.pictures(),
        "starts": starts,
        "typed": typed,
    }, owner


def name_habits(found: dict, owner: dict, typed: dict[int, str], unique: dict[int, str]) -> dict:
    """Name each habit for where its own casts came from. A name a person typed for the zone wins.

    Two zones can lie in one named place. If one habit would then have the same name twice, each gets its zone's own name from `unique`.
    """
    for tell in found["tells"]:
        early = [[x, y] for x, y, later in tell["spots"] if not later]
        tell["place"] = tell["zone"] and (typed.get(tell["zone"]) or places.of_spots(owner, early))
        for went in tell["moved"]:
            went["place"] = typed.get(went["zone"]) or places.of_spots(owner, went.pop("spots"))
        spots = [tell, *tell["moved"]]
        shared = Counter(s["place"] for s in spots)
        for spot in spots:
            if spot["place"] and shared[spot["place"]] > 1:
                spot["place"] = unique.get(spot["zone"], spot["place"])
    return found


def names(zones: Zones) -> dict[str, dict[int, str]]:
    """Reads both files people edit by hand, so a mistake in either gets its own message."""
    try:
        library.rules()
        return library.zone_names(zones)
    except (ValueError, KeyError, TypeError) as error:
        raise bad_file(error) from error


def bad_file(error: Exception) -> Problem:
    return Problem(HTTPStatus.SERVICE_UNAVAILABLE, "bad file", "A file in src/c9hack/library has a mistake.",
                   f"Fix this, then reload the page:\n  {error}")


def make_handler(answers: Answers, gate: signin.Gate) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            url = urlsplit(self.path)
            if not self.ours():
                return
            if url.path == "/session":
                return self.session()
            if not url.path.startswith("/api/"):
                return self.page(url.path)
            if self.who() is None:
                return self.tell(HTTPStatus.UNAUTHORIZED, SIGNED_OUT)

            def found(asked: dict[str, str]) -> dict:
                question = url.path.removeprefix("/api/")
                if question not in QUESTIONS:
                    raise Problem(HTTPStatus.NOT_FOUND, "bad choice", "There is nothing at this address.")
                league = answers.of(asked.get("league", ""))
                with league.lock:
                    return getattr(league, question)(asked)

            self.answer(url.query, found)

        def do_POST(self) -> None:
            """Signing in and out, and asking the AI, which sends counts out and costs money. Another website must not be able to start either."""
            url, origin, size = urlsplit(self.path), self.headers.get("Origin", ""), self.headers.get("Content-Length") or "0"
            body = self.rfile.read(min(int(size), 1 << 16)) if size.isdecimal() else b""
            if not self.ours():
                return
            if origin != f"http://{self.headers['Host']}":
                return self.send(HTTPStatus.FORBIDDEN, b"Only this app's own page may ask for that", ".txt")
            if url.path in ("/sign-in", "/sign-up", "/demo", "/sign-out"):
                return self.sign(url.path, body)
            if url.path.startswith("/api/") and self.who() is None:
                return self.tell(HTTPStatus.UNAUTHORIZED, SIGNED_OUT)
            if url.path not in WRITES:
                return self.send(HTTPStatus.NOT_FOUND, b"Not found", ".txt")
            self.answer(url.query, lambda asked: getattr(answers.of(asked.get("league", "")), WRITES[url.path])(asked))

        def token(self) -> str:
            return signin.token_in(self.headers.get("Cookie", ""), self.server.server_port)

        def who(self) -> str | None:
            return gate.who(self.token())

        def session(self) -> None:
            """What the sign-in page needs to know. It holds no match data and no account name unless signed in."""
            who = self.who()
            try:
                found = {"signed_in": who is not None, "name": who or "", "account": gate.account() is not None, "damaged": ""}
            except signin.Damaged as damaged:
                found = {"signed_in": who is not None, "name": who or "", "account": True, "damaged": str(damaged)}
            self.tell(HTTPStatus.OK, found)

        def sign(self, path: str, body: bytes) -> None:
            if path == "/sign-out":
                gate.sign_out(self.token())
                return self.tell(HTTPStatus.OK, {}, signin.set_cookie("", self.server.server_port))
            try:
                asked = json.loads(body or b"{}")
                name, password = (asked.get(k, "") for k in ("name", "password"))
                if not isinstance(name, str) or not isinstance(password, str):
                    raise TypeError
                (name + password).encode()  # half a character cannot be hashed or saved
            except (ValueError, AttributeError, TypeError, RecursionError):
                return self.tell(HTTPStatus.BAD_REQUEST, {"title": "This could not be read. Reload the page and try again."})
            try:
                token = gate.demo() if path == "/demo" else (gate.create if path == "/sign-up" else gate.sign_in)(name, password)
            except signin.Refused as refused:
                return self.tell(HTTPStatus.TOO_MANY_REQUESTS if refused.wait else HTTPStatus.FORBIDDEN, {"title": str(refused), "wait": refused.wait})
            except signin.Damaged as damaged:
                return self.tell(HTTPStatus.SERVICE_UNAVAILABLE, {"title": "The account file is damaged.", "damaged": str(damaged)})
            gate.sign_out(self.token())  # a new session replaces the old one
            self.tell(HTTPStatus.OK, {}, signin.set_cookie(token, self.server.server_port))

        def ours(self) -> bool:
            """Another website could point its own name at this computer. Only answer to ours."""
            if self.headers.get("Host", "").rsplit(":", 1)[0] in (HOST, "localhost"):
                return True
            self.send(HTTPStatus.FORBIDDEN, b"Open this app at http://127.0.0.1", ".txt")
            return False

        def answer(self, query: str, find: Callable[[dict[str, str]], dict]) -> None:
            try:
                status, body = HTTPStatus.OK, find({name: values[-1] for name, values in parse_qs(query).items()})
            except Problem as problem:
                status, body = problem.status, problem.body
            except Exception as error:  # say what broke, so the page never blames the wrong thing
                traceback.print_exc()
                status = HTTPStatus.INTERNAL_SERVER_ERROR
                body = {"problem": "bug", "title": "The app hit an error.", "fix": f"{type(error).__name__}: {error}"}
            self.tell(status, body)

        def tell(self, status: HTTPStatus, body: dict, cookie: str = "") -> None:
            self.send(status, json.dumps(body, ensure_ascii=False).encode(), ".json", cookie)

        def page(self, path: str) -> None:
            file = (STATIC / (path.lstrip("/") or "index.html")).resolve()
            if not file.is_relative_to(STATIC.resolve()) or file.suffix not in TYPES or not file.is_file():
                return self.send(HTTPStatus.NOT_FOUND, b"Not found", ".txt")
            self.send(HTTPStatus.OK, file.read_bytes(), file.suffix)

        def send(self, status: HTTPStatus, body: bytes, kind: str, cookie: str = "") -> None:
            self.send_response(status)
            self.send_header("Content-Type", TYPES.get(kind, "application/json; charset=utf-8"))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            pass

    return Handler


class Server(ThreadingHTTPServer):
    request_queue_size = 128  # the page asks for many files at once; the usual 5 drops some and leaves it half loaded


def serve(port: int, open_page: bool = True) -> None:
    try:
        server = Server((HOST, port), make_handler(Answers(), signin.Gate(DERIVED)))
    except OSError:
        sys.exit(f"Port {port} is in use. Is the app already open? To use another one: uv run c9hack app --port {port + 1}")
    address = f"http://{HOST}:{server.server_port}"
    print(f"{APP_NAME} is running at {address}\nIt can only be reached from this computer. Press Ctrl+C to stop.")
    if open_page:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
