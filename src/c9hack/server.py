"""The local web app: a small server from Python's standard library, reachable only from this computer.

It answers questions from `derived/matches.duckdb` and serves the page. Match data never leaves the computer. The one exception is the two AI
buttons, on Report and What If: only when the coach presses one, `ai.py` sends counts and rates with no team or player names in them.
"""

import json
import socket
import sys
import tempfile
import threading
import traceback
from collections import Counter
from collections.abc import Callable
from functools import cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import NoReturn
from urllib.parse import parse_qs, urlsplit

import duckdb

from c9hack import ai, private, signin, window
from c9hack.analysis import agents, board, board_test, library, marks, places, record, report, risk_test, roster, screen, suggest, tells, whatif
from c9hack.analysis.combos import combos
from c9hack.analysis.economy import timeline
from c9hack.analysis.filters import Filters, options
from c9hack.analysis.kills import rounds_for, spots
from c9hack.analysis.operator import operator
from c9hack.analysis.plants import plants
from c9hack.analysis.shapes import areas, cast_squares, ground_of, map_shape
from c9hack.analysis.utility import utility
from c9hack.analysis.wording import WHEN, nice, player_name
from c9hack.analysis.zones import CELL_CM, Zones, load_zones
from c9hack.config import APP_NAME, DERIVED, OUR_TEAMS, DataMissing, data_dir
from c9hack.pipeline import imports
from c9hack.pipeline.leagues import BY_ID, DEFAULT, LEAGUES, League, find, with_mine, without_mine
from c9hack.pipeline.store import open_store

HOST = "127.0.0.1"
STATIC = Path(__file__).parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".txt": "text/plain"}
WEAPONS = ("operator", "odin")
SIDES = {"attack": "attacker", "defense": "defender"}
QUESTIONS = {"leagues", "choices", "dashboard", "opponents", "opponent", "match", "prep", "utility", "operator", "agents", "report", "board", "imports", "roster"}  # what the page may ask
AI_BUTTONS = {"/api/report": "ai_report", "/api/suggest": "suggest"}  # what a press may ask, by POST only
IMPORTS = ("/api/import", "/api/forget")  # a coach's own match files, by POST only. Nothing leaves this computer
MARKED = {"prep", "dashboard", "ai_report"}  # answers that follow the coach's own marks. They are laid on last, and never kept with the shared answers
MINE = ("/api/mark", "/api/players", "/api/delete-mine")  # what a coach types, by POST only and in its body, so it is never in an address
SIGNED_OUT = {"problem": "signed out", "title": "You are signed out. Reload this page to sign in.", "fix": ""}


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
        wanted = find(league) if league else self.league
        if not wanted:
            raise Problem(HTTPStatus.NOT_FOUND, "not read", "We do not have this league.", "The address may be mistyped.")
        return self.others.setdefault(wanted.id, Answers(self.derived, wanted))

    def leagues(self, _: dict[str, str]) -> dict:
        """Every league the app can show, and which have been read. `home` is the Cloud9 team that played in it."""
        def read(x: League) -> bool:
            return (x.folder(self.derived) / "matches.duckdb").is_file()

        every = [y for x in LEAGUES for y in ([x, with_mine(x)] if read(with_mine(x)) else [x])]
        return {"leagues": [{"id": x.id, "name": x.name, "home": x.us and library.OUR_NAMES[without_mine(x) is not DEFAULT], "low_rate": x.low_rate, "read": read(x)} for x in every]}

    def imports(self, _: dict[str, str]) -> dict:
        """The coach's own matches in this league, newest first. Each opens on the opponent it is about."""
        league, ours = without_mine(self.league), OUR_TEAMS
        matches = []
        for m in imports.kept(imports.folder_of(self.derived, league)):
            used = [g for g in m["games"] if g["game_id"] in m["used"]]
            teams = [(used[0][f"team{i}_id"], used[0][f"team{i}_name"]) for i in (1, 2)]
            matches.append({"id": m["series"]["series_id"], "title": m["series"]["teams"], "event": m["series"]["event"], "started": m["series"]["scheduled_start"],
                            "maps": [g["map"] for g in used], "left_out": len(m["games"]) - len(used), "rounds": m["rounds"], "open": next((t for t, _ in teams if t not in ours), teams[0][0])})
        return {"league": league.id, "name": league.name, "mine": with_mine(league).id, "matches": sorted(matches, key=lambda m: m["started"], reverse=True)}

    def close(self) -> None:
        """Let go of the database, so a match can be added to it. The next question opens it again."""
        for db in (self.db, self.older):
            if db:
                db.close()
        self.db, self.older, self.maps, self.owner, self.zones, self.kept = None, None, {}, {}, {}, {}

    def bring(self, league: str, change: Callable[[League], object]) -> dict:
        """Add or remove a match in a league's copy, and say what the copy now holds."""
        chosen = without_mine(self.of(league).league)
        copy = self.of(with_mine(chosen).id)
        with copy.lock:
            copy.close()
            try:
                change(chosen)
            except imports.Refused as refused:
                raise Problem(HTTPStatus.UNPROCESSABLE_ENTITY, "refused", str(refused)) from refused
            return copy.imports({})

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
            if self.league.mine:
                raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "not read", "You have not added any matches to this league.")
            if self.league is not DEFAULT:
                raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "not read", f"{self.league.name} has not been read yet.",
                              f"Run this in another terminal window, then reload this page:\n  {self.command}")
            raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "no database", "No matches have been read yet.",
                          "Stop the app, run this, then start it again:\n  uv run c9hack build")
        try:
            db = open_store(path)
            zones = self.cut(db)
            tells.prepare(db, zones)
            self.maps, self.owner = drawing(db, zones)
            self.zones = zones
        except duckdb.Error as error:
            raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "no database", "The match database could not be opened.",
                          f"If a build is running, wait for it. Otherwise delete {path} and run:\n  {self.command}") from error
        self.db = db
        return db

    def cut(self, db: duckdb.DuckDBPyConnection) -> Zones:
        """The map's zones. A copy with imported matches keeps the league's own, so a place means the same in both. Only a map new to the league gets its own."""
        if not self.league.mine:
            return load_zones(db, self.folder / "zones.json")
        base = without_mine(self.league).folder(self.derived)
        with open_store(base / "matches.duckdb") as theirs:
            zones = load_zones(theirs, base / "zones.json")
        if new := {m for (m,) in db.execute("SELECT DISTINCT map FROM games").fetchall()} - set(zones):
            zones |= {m: cells for m, cells in load_zones(db, self.folder / "zones.json").items() if m in new}
        return zones

    @property
    def command(self) -> str:
        return "uv run c9hack build" + ("" if self.league is DEFAULT else f" --league {self.league.id}")

    def choices(self, _: dict[str, str]) -> dict:
        db = self.ready()
        file = self.folder / "held-up.json"
        fresh = file.is_file() and file.stat().st_mtime >= (self.folder / "matches.duckdb").stat().st_mtime
        league = json.loads(file.read_text(encoding="utf-8")) if fresh else None
        return {"app": APP_NAME, "league_id": self.league.id, "teams": screen.choices(db), "league": league, **self.maps}

    def find_habits(self, asked: dict[str, str]) -> dict:
        db, (team, side, map_name) = self.ready(), self.choice(asked)
        found = screen.prep(db, team, side, map_name, asked.get("check") or None)
        if not found:
            self.no_rounds(asked)
        return name_habits(found, self.owner.get(map_name, {}), self.maps["typed"].get(map_name, {}), self.maps["names"].get(map_name, {}), self.maps["places"].get(map_name, []))

    def called(self, tells: list[dict], mine: list[dict], map_name: str) -> list[dict]:
        return marks.lay_on(tells, mine, self.zones.get(map_name, {})) if mine else tells

    def prep(self, asked: dict[str, str], mine: list[dict] = ()) -> dict:
        """The habits, where the same team gets kills and dies on this map and side, and the sites it plants on when it attacks."""
        found, team = self.find_habits(asked), asked["team"]
        found["tells"] = self.called(found["tells"], mine, asked["map"])
        planted = plants(self.ready(), team, asked["map"], self.area(asked["map"])) if asked["side"] == "attack" else None
        return {**found, "plants": planted, "heat": self.where([(*r, team) for r in rounds_for(self.ready(), team, asked["map"], side=asked["side"])], asked["map"])}

    def where(self, rounds: list[tuple[str, int, str]], map_name: str) -> dict:
        """The heat map of some rounds. A spot off the floor is looked up among every square, so each answer is kept."""
        owner = self.owner.get(map_name, {})
        return spots([self.ready()], rounds, cache(lambda x, y: places.at(owner, x, y)) if owner else None)

    def brief(self, asked: dict[str, str]) -> tuple[dict, list[dict], dict[str, str]]:
        """What a report is written from: the Prep answer, the numbered evidence, and the names behind its stand-ins."""
        found = self.find_habits(asked)
        owner, called = self.owner.get(found["map"], {}), self.maps["names"].get(found["map"], {})
        return found, *report.evidence(self.db, found, asked["side"], (lambda x, y: places.at(owner, x, y)) if owner else None,
                                       lambda zone: called.get(zone, f"Zone {zone}"))

    def about(self, team: str) -> tuple[str, bool]:
        found = next(t for t in screen.choices(self.db) if t["id"] == team)
        return found["name"], found["us"]

    def report(self, asked: dict[str, str]) -> dict:
        """What the Report page knows before its button is pressed: the match-up, and what would be sent."""
        found, facts, _ = self.brief(asked)
        _, us = self.about(found["team"])
        return {"map": found["map"], "earlier": found["earlier"], "ai": {"sends": sending(report.SYSTEM, report.SCHEMA, [report.message(facts, found["map"], asked["side"], us)]) if ai.ready() else None}}

    def ai_report(self, asked: dict[str, str], mine: list[dict] = ()) -> dict:
        """The three sections, written by AI. When it cannot, they come from our own rules, with the reason. The lock is let go before asking,
        so the rest of the app still works meanwhile. The coach's marks change the game plan afterwards, and are never sent."""
        with self.lock:
            found, facts, names = self.brief(asked)
            name, us = self.about(found["team"])
            calls = {t["number"]: t["mark"] for t in self.called(found["tells"], mine, found["map"]) if t.get("mark")}
        sent = []
        written, why = self.with_ai(report.message(facts, found["map"], asked["side"], us), lambda words: ai.ask(report.SYSTEM, words, report.SCHEMA),
                                    lambda answer: report.check(answer, facts, names), sent)
        said = written or report.write(facts, asked["side"], us, frozenset(n for n in calls if calls[n]["call"] == "skip"))
        sections = report.finish(report.follow(said, facts, asked["side"], calls, by_ai=bool(written)) if calls else said, facts, names, name)
        return {"sections": report.with_calls(sections, facts, calls) if calls else sections, "by": "ai" if written else "app", "why": why,
                "sent": sending(report.SYSTEM, report.SCHEMA, sent) if sent else None}

    @staticmethod
    def with_ai(words: str, ask: Callable[[str], object], check: Callable[[object], list[str]], sent: list[str]) -> tuple[object, str]:
        """The AI's answer, or None and why there is none. `sent` is filled with every message that left this computer."""
        def send(message: str) -> object:
            sent.append(message)
            try:
                return ask(message)
            except ai.NotSent:
                sent.pop()
                raise

        try:
            written, _, wrong = report.tries(words, send, check)
        except ai.NoAnswer as error:
            return None, str(error)
        return written, "" if written else f"The AI's answer did not pass our checks, twice. The last problem: {wrong[0]}"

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
        """Test the What If board and its slider on the newest matches, with and without last season. Run after matches are read."""
        db, older = self.ready(), self.last_season()
        cuts = board_test.cuts(db)
        maps, wider = board_test.every_map(db, self.area), board_test.every_map(db, self.area, older) if older else None
        usual, buys = board_test.run(maps, *cuts), board_test.by_vote(self.league.id, board_test.run(maps, *cuts, buys=True))
        risk = {"usual": risk_test.run(maps, cuts[1]), "wider": risk_test.run(wider, cuts[1]) if wider else None}
        board_test.save(self.folder, usual, board_test.run(wider, *cuts) if wider else None, buys, risk)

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

        slider = (scores.get("risk") or {}).get("wider" if wide else "usual")
        return SimpleNamespace(slider_held=bool(slider and slider["held"]), db=db, team=team, name=name, side=side, map=map_name, wide=wide, older=older, rounds=rounds, kits=kits, called=called,
                               pieces=pieces, part=board.PARTS[int(asked["when"]) if asked.get("when") in ("0", "1", "2", "3") else 0], answer=answer)

    def board(self, asked: dict[str, str]) -> dict:
        """One What If board. `side` is the opponent's, as everywhere else."""
        on = self.set_up(asked)
        found, _ = on.answer(on.pieces, on.part)
        return {"map": on.map, "wide": {"on": on.wide, "can": bool(self.last_season()), "name": BY_ID[self.league.wider].name if self.league.wider else None},
                "agents": self.keep(("agents", on.map, on.team, on.side), lambda: board.agents(on.db, on.map, on.team, on.side)),
                "kits": self.keep(("kit names",), lambda: whatif.kits_in_words(on.kits)), "buys": board.BUYS, "slider_held": on.slider_held, **found}

    def suggest(self, asked: dict[str, str], ours: dict | None = None) -> dict:
        """Places for our side on a What If board. The AI picks from spots we counted. When it cannot, the counts pick, and `why` says what went wrong.

        `risk` is where the coach's slider stands. Moving it asks again with `counted`, which never asks the AI. Plan B always comes from our own counts.
        `ours` is the five the coach chose on Roster. Then only agents they can play are offered. The AI gets places for the agents our counts picked, and never hears of a player.
        """
        may = roster.may_join(ours["ratings"]) if ours else suggest.anyone
        risk = int(asked["risk"]) if asked.get("risk") in map(str, suggest.RISKS) else 0
        with self.lock:
            on = self.set_up(asked)
            found, five, pools = suggest.options(on.rounds, on.side, on.team, on.part, on.pieces, may)
            counted = suggest.by_count(on.rounds, on.side, on.part, pools, found, on.pieces, five, risk, may)
            found, board = suggest.narrowed(found, risk), suggest.free(on.pieces)[0]
            if ours:
                found = [s for s in found if s.agent in board | {s.agent for s, _ in counted}]
            habits = [f"{' '.join(filter(None, [t['agent'], t['action']]))} from {t['place']}: {t['earlier']['rounds']}/{t['earlier']['of']} {t['basis']}"
                      for t in self.habits_for(asked, on.part) if t["zone"] and t["verdict"] != "faded"]
        if not counted:
            return {"picks": [], "by": "app", "why": "Nothing to add, or too few rounds with what your five can play." if ours else "Nothing to add, or too few rounds to say.", "sent": None, "plan_b": None}
        place, sent = on.called.__getitem__, []
        words = suggest.message(found, on.pieces, five, on.map, on.side, WHEN[on.part], habits, place)
        written, why = (None, "") if asked.get("counted") == "1" else self.with_ai(words, lambda words: ai.ask(suggest.SYSTEM, words, suggest.SCHEMA, "LOW"), lambda answer: suggest.check(answer, found, on.pieces, place), sent)
        picks = [(found[int(p["id"][1:]) - 1], p["job"]) for p in written["picks"]] if written else counted
        other = suggest.plan_b(on.rounds, on.side, on.team, on.part, on.pieces, [s for s, _ in picks], risk, may)
        who = {a: ours["names"][n] for a, n in roster.players_for(board, {s.agent for s, _ in picks}, ours["ratings"]).items()} if ours else None
        return {"picks": suggest.finish(picks, place, who), "plan_b": {"picks": suggest.finish(other, place, who), "switch": suggest.switch_when(on.pieces, place)} if other else None, "by": "ai" if written else "app", "why": why, "sent": sending(suggest.SYSTEM, suggest.SCHEMA, sent, "LOW") if sent else None} | ({"ours": list(ours["names"].values())} if ours else {})

    def agents_and_maps(self) -> tuple[list[str], Counter]:
        """What a roster can name: every agent played in this league, and each map with how many times a team played it."""
        db = self.ready()
        return self.keep(("roster",), lambda: ([a for (a,) in db.execute("SELECT DISTINCT agent FROM round_players ORDER BY 1").fetchall()],
                                               Counter(dict(db.execute("SELECT map, count(*) FROM teams JOIN games USING (series_id, game_id) GROUP BY map").fetchall()))))

    def roster(self, asked: dict[str, str], saved: dict | None = None) -> dict:
        """The coach's players, and the fives they make for one map. Only the line-ups teams played are kept: they hold nothing of the coach's."""
        agents, maps = self.agents_and_maps()
        map_name = asked["map"] if asked.get("map") in maps else maps.most_common(1)[0][0]
        return roster.view(saved or roster.empty(), self.keep(("line-ups", map_name), lambda: roster.played(self.db, map_name)), agents, maps, map_name)

    def habits_for(self, asked: dict[str, str], part: str, pieces: list[board.Piece] = ()) -> list[dict]:
        """The opponent's habits in this part of the round, those on the board first."""
        asked = {k: asked[k] for k in ("team", "side", "map")}
        try:
            found = self.keep(("prep", *asked.values()), lambda: self.find_habits(asked))
        except Problem:
            return []  # the opponent never played this side here
        on = {(p.kind, p.agent, p.ability, p.zone) for p in pieces if p.theirs}
        rows = [t | {"on_board": (whatif.CODES[t["piece"]["kind"]], t["piece"]["agent"], t["piece"]["ability"], t["piece"]["zone"]) in on}
                for t in found["tells"] if t["piece"] and board.PARTS[t["piece"]["part"]] == part]
        return sorted(({k: v for k, v in t.items() if k not in ("evidence", "spots", "notes")} for t in rows), key=lambda t: (not t["on_board"], t["number"]))

    def utility(self, asked: dict[str, str]) -> dict:
        return self.browse(asked, lambda db, where, filters: utility(db, *where, filters) | {"combos": combos(db, *where, filters)})

    def agents(self, asked: dict[str, str]) -> dict:
        """How every team in the league plays one agent. `side` is the agent's own, and `hero` names it: the most-played one unless the page asks for another."""
        db, (_, side, map_name) = self.ready(), self.choice(asked)
        if map_name not in self.zones:
            raise Problem(HTTPStatus.NOT_FOUND, "no rounds", "No rounds on this map in this league.")
        listed, every = agents.playable(db, side, map_name)
        hero = asked.get("hero") or (listed[0]["id"] if listed else "")
        known = hero in every
        found = agents.plans(db, side, map_name, hero, OUR_TEAMS) if hero in {a["id"] for a in listed} else {"rounds": 0, "teams": 0, **every.get(hero, {}), "plans": []}
        return {"map": map_name, "agents": listed, "hero": {"id": hero if known else "", "name": nice(hero) if known else ""}, **found}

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

    def dashboard(self, asked: dict[str, str], mine: list[dict] = ()) -> dict:
        """One number from each of the other pages, for the match-up chosen at the top."""
        found, facts, _ = self.brief(asked)
        habits = self.called(found["tells"], mine, found["map"])
        lead = marks.leading(habits) if mine else habits
        db, where = self.db, self.choice(asked)
        team, side, map_name = where
        results, ours = record.results(db, team), next((t for t in screen.choices(db) if t["us"]), None)
        casts, held = utility(db, *where, Filters()), operator(db, *where, WEAPONS[0], Filters())
        busy: dict[int, set] = {}
        for *_, turn, _, zone in casts["casts"]:
            busy.setdefault(zone, set()).add(turn)
        busy.pop(0, None)  # a cast off the map's floor has no zone
        zone = min(busy, key=lambda z: (-len(busy[z]), z), default=None)
        holders = Counter()
        for x in (x for m in held["matches"] for x in m["holders"]):
            holders[x["player"], x["agent"]] += x["rounds"]
        empty, _ = self.set_up({k: asked.get(k, "") for k in ("team", "side", "map")}).answer([], board.PARTS[0])
        first = {f["part"]: {"n": f["n"], "of": f["of"]} for f in facts if f.get("kind") == "first"}
        played = self.agents({"side": asked["side"], "map": map_name})
        start = next(iter(played["plans"]), None)
        try:
            our_habits = self.find_habits({**asked, "team": ours["id"], "check": ""})["tells"] if ours and team not in OUR_TEAMS else []
        except Problem:
            our_habits = []  # we never played this side here
        return {
            "map": map_name, "opponents": {"record": record.tally(results), "met": [{k: m[k] for k in ("won", "maps_won", "maps_lost")} for m in results if m["opponent"]["us"]]},
            "prep": brief_habit(lead), "skipped": len(habits) - len(lead), "utility": zone and {"zone": zone, "place": self.maps["names"].get(map_name, {}).get(zone, f"Zone {zone}"), "n": len(busy[zone]), "of": casts["rounds"]},
            "operator": {"n": held["held"], "of": held["rounds"], "holder": dict(zip(("player", "agent"), min(holders, key=lambda h: (-holders[h], h)), strict=True)) | {"n": max(holders.values())} if holders else None},
            "whatif": {"n": empty["events"]["win"]["k"], "of": empty["events"]["win"]["n"], "theirs": empty["scope"] == "opponent"},
            "agents": start and {**played["hero"], "zone": start["zone"], "n": start["rounds"], "of": played["rounds"]},
            "report": first, "us": brief_habit(our_habits), "ours": ours and ours["name"]}

    def opponents(self, _: dict[str, str]) -> dict:
        db = self.ready()
        return {"teams": record.opponents(db)}

    def opponent(self, asked: dict[str, str]) -> dict:
        return record.opponent(self.ready(), asked.get("team", "")) or self.not_held("team")

    def match(self, asked: dict[str, str]) -> dict:
        return record.match(self.ready(), asked.get("match", "")) or self.not_held("match")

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


def sending(system: str, schema: dict, messages: list[str], thinking: str = "MEDIUM") -> dict:
    """What goes to the AI service, laid out for the coach to read. Each message is one try."""
    whole = ai.request(system, "", schema, thinking)
    return {"model": ai.MODEL, "instructions": system, "messages": messages,
            "settings": json.dumps({k: v for k, v in whole.items() if k not in ("systemInstruction", "contents")}, indent=1)}


def brief_habit(habits: list[dict]) -> dict | None:
    """The first habit of a list, for the Dashboard: the one to plan for, when there is one."""
    return {k: habits[0][k] for k in ("number", "first", "agent", "action", "player", "place", "zone", "when", "basis", "earlier", "later", "verdict", "counter", "plans", "moved", "spots", "doubt")} | {"planned": marks.called(habits[0]) == "plan"} if habits else None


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


def elsewhere(counter: str, place: str | None, known: list[dict]) -> str:
    """The same counter, with "another site" named, when the habit's place belongs to one site of this map."""
    areas = {p["area"] for p in known if p["name"] in (place or "").split(" / ")}
    sites = sorted(p["area"] for p in known if p["name"] == f"{p['area']} Site")
    if len(areas) != 1 or not areas < set(sites):
        return counter
    return counter.replace("another site", " or ".join(f"{s} Site" for s in sites if s not in areas))


def name_habits(found: dict, owner: dict, typed: dict[int, str], unique: dict[int, str], known: list[dict] = ()) -> dict:
    """Name each habit for where its own casts came from. A name a person typed for the zone wins. `known` is the map's named places.

    Two zones can lie in one named place. If one habit would then have the same name twice, each gets its zone's own name from `unique`.
    Two habits in different zones never share a name either.
    """
    for tell in found["tells"]:
        early = [[x, y] for x, y, later in tell["spots"] if not later]
        spoken = places.of_spots(owner, early)
        tell["place"] = tell["zone"] and (typed.get(tell["zone"]) or spoken)
        tell["counter"], tell["answer"] = (elsewhere(tell[k], tell["zone"] and spoken, known) for k in ("counter", "answer"))
        tell["plans"] = tell.get("plans") and {k: elsewhere(words, tell["zone"] and spoken, known) for k, words in tell["plans"].items()}
        for went in tell["moved"]:
            went["place"] = typed.get(went["zone"]) or places.of_spots(owner, went.pop("spots"))
        spots = [tell, *tell["moved"]]
        shared = Counter(s["place"] for s in spots)
        for spot in spots:
            if spot["place"] and shared[spot["place"]] > 1:
                spot["place"] = unique.get(spot["zone"], spot["place"])
    tell_apart(found["tells"], unique)
    return found


def tell_apart(tells: list[dict], unique: dict[int, str]) -> None:
    """Add words such as "map right" where habits in different zones have one name. The zone's own words when it has them, so every page says the same."""
    for same in clashes(tells):
        for tell in same:
            if (own := unique.get(tell["zone"], "")).startswith(f"{tell['place']} ("):
                tell["place"] = own
    for same in clashes(tells):  # zones that are mostly somewhere else are told apart by where the casts came from
        zones = {t["zone"]: [s[:2] for s in t["spots"] if not s[2]] or [[0, 0]] for t in same}
        words = places.apart([(sum(x for x, _ in s) / len(s), sum(y for _, y in s) / len(s)) for s in zones.values()])
        for tell in same:
            tell["place"] += f" ({dict(zip(zones, words, strict=True))[tell['zone']]})"


def clashes(tells: list[dict]) -> list[list[dict]]:
    """Habits that share a place name but not a zone."""
    by_place: dict[str, list[dict]] = {}
    for tell in tells:
        if tell["place"]:
            by_place.setdefault(tell["place"], []).append(tell)
    return [same for same in by_place.values() if len({t["zone"] for t in same}) > 1]


def names(zones: Zones) -> dict[str, dict[int, str]]:
    """Reads the files people edit by hand, so a mistake in any of them gets its own message."""
    try:
        library.rules()
        return library.zone_names(zones)
    except (ValueError, KeyError, TypeError) as error:
        raise bad_file(error) from error


def bad_file(error: Exception) -> Problem:
    return Problem(HTTPStatus.SERVICE_UNAVAILABLE, "bad file", "A file in src/c9hack/library has a mistake.",
                   f"Fix this, then reload the page:\n  {error}")


def make_handler(answers: Answers, gate: signin.Gate) -> type[BaseHTTPRequestHandler]:
    kept = private.Private(answers.derived)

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
                more = self.typed_for(question, league, asked)
                with league.lock:
                    told = getattr(league, question)(asked, *more)
                return told | self.how_many() if question == "imports" else told

            self.answer(url.query, found)

        def do_POST(self) -> None:
            """Signing in and out, and asking the AI, which sends counts out and costs money. Another website must not be able to start either."""
            url, origin, size = urlsplit(self.path), self.headers.get("Origin", ""), self.headers.get("Content-Length") or "0"
            length = int(size) if size.isdecimal() else 0
            body = self.rfile.read(min(length, 1 << 16)) if url.path != "/api/import" else b""  # a match file is saved as it comes in, once we know who sent it
            if not self.ours():
                return
            if origin != f"http://{self.headers['Host']}":
                return self.send(HTTPStatus.FORBIDDEN, b"Only this app's own page may ask for that", ".txt")
            if url.path in ("/sign-in", "/sign-up", "/demo", "/sign-out"):
                return self.sign(url.path, body)
            if url.path.startswith("/api/") and self.who() is None:
                return self.tell(HTTPStatus.UNAUTHORIZED, SIGNED_OUT)
            if url.path in IMPORTS:
                return self.answer(url.query, lambda asked: self.take(asked, length) if url.path == "/api/import" else
                                   answers.bring(asked.get("league", ""), lambda league: imports.remove(answers.derived, league, asked.get("match", ""))))
            if url.path in MINE:
                return self.answer("", lambda _: {"/api/mark": self.mark, "/api/players": self.players, "/api/delete-mine": self.delete_mine}[url.path](body))
            if url.path not in AI_BUTTONS:
                return self.send(HTTPStatus.NOT_FOUND, b"Not found", ".txt")

            def press(asked: dict[str, str]) -> dict:
                league, question = answers.of(asked.get("league", "")), AI_BUTTONS[url.path]
                return getattr(league, question)(asked, *self.typed_for(question, league, asked))

            self.answer(url.query, press)

        def mine(self) -> dict:
            """What this account, or this one demo session, has typed."""
            try:
                return kept.read(self.token(), self.who() or "")
            except private.Damaged as damaged:
                raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "bad file", "Your saved notes could not be read.", f"Move or delete this file, then reload the page:\n  {damaged}") from None

        def typed_for(self, question: str, league: Answers, asked: dict[str, str]) -> list:
            """What the coach typed that an answer should follow, as one more argument, or nothing. Marks are about opponents, so never about our own team."""
            if question in ("roster", "suggest"):
                saved = self.mine()["roster"]
                return [saved if question == "roster" else roster.chosen(saved, asked.get("map", ""))]
            if question not in MARKED or asked.get("team") in OUR_TEAMS:
                return []
            found = marks.here(self.mine()["marks"], without_mine(league.league).id, *(asked.get(k, "") for k in ("team", "side", "map")))
            return [found] if found else []

        def how_many(self) -> dict:
            """How much the coach has typed. `None` when the file cannot be read, so the page can still offer to delete it."""
            try:
                mine = self.mine()
                return {"marked": len(mine["marks"]), "rostered": len(mine["roster"]["players"])}
            except Problem:
                return {"marked": None, "rostered": None}

        def players(self, body: bytes) -> dict:
            """One change to the coach's roster. Answers with the whole page as it is now."""
            try:
                said = json.loads(body)
                league = answers.of(said["league"] if isinstance(said["league"], str) else "?")
                with league.lock:
                    agents, maps = league.agents_and_maps()
                self.mine()  # a damaged file is explained, never written over
                kept.change(self.token(), self.who() or "", lambda was: was | {"roster": roster.changed(was["roster"], said, agents, maps)})
                saved = self.mine()["roster"]
                with league.lock:
                    return league.roster({"map": said["map"]} if isinstance(said.get("map"), str) else {}, saved)
            except roster.Refused as refused:
                raise Problem(HTTPStatus.BAD_REQUEST, "refused", str(refused)) from None
            except (ValueError, TypeError, KeyError, RecursionError):  # never quote what was sent
                raise Problem(HTTPStatus.BAD_REQUEST, "refused", roster.UNREADABLE) from None

        def mark(self, body: bytes) -> dict:
            """Keep the coach's call on one habit. A league and its copy with imported matches share their marks."""
            try:
                said = json.loads(body)
                league = answers.of(said["league"] if isinstance(said["league"], str) else "?")
                with league.lock:
                    league.ready()
                    cells = league.zones.get(said["map"], {})
                if said["team"] in OUR_TEAMS or said["side"] not in SIDES or not cells:
                    raise marks.Refused("This habit could not be read. Reload the page and try again.")
                new = marks.made(said | {"league": without_mine(league.league).id}, cells)
                self.mine()  # a damaged file is explained, never written over
                kept.change(self.token(), self.who() or "", lambda was: was | {"marks": marks.put(was["marks"], new, cells)})
            except marks.Refused as refused:
                raise Problem(HTTPStatus.BAD_REQUEST, "refused", str(refused)) from None
            except (ValueError, TypeError, KeyError, RecursionError):  # never quote what was sent
                raise Problem(HTTPStatus.BAD_REQUEST, "refused", "This could not be read. Reload the page and try again.") from None
            return {"mark": {k: new[k] for k in ("call", "note")} if new["call"] or new["note"] else None}

        def delete_mine(self, _: bytes) -> dict:
            kept.delete(self.token(), self.who() or "")
            return {"marked": 0, "rostered": 0}

        def take(self, asked: dict[str, str], length: int) -> dict:
            """Save a match file as it comes in, then add it. The upload itself is always deleted."""
            if not 0 < length <= imports.BIGGEST_FILE:
                raise Problem(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "refused", "This file is empty, or larger than 2 GB.")
            with tempfile.TemporaryDirectory() as folder:
                upload = Path(folder) / "upload"
                with open(upload, "wb") as out:
                    while length and (part := self.rfile.read(min(length, 1 << 20))):
                        length -= len(part)
                        out.write(part)
                if length:
                    raise Problem(HTTPStatus.BAD_REQUEST, "refused", "The file did not arrive whole. Try again.")
                return answers.bring(asked.get("league", ""), lambda league: imports.add(answers.derived, league, upload))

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
                kept.leave(self.token())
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
            kept.leave(self.token())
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


def already_open(port: int) -> bool:
    """Whether this app is what answers there. It asks this computer only."""
    try:
        with socket.create_connection((HOST, port), timeout=2) as link:
            link.sendall(f"GET /session HTTP/1.0\r\nHost: {HOST}:{port}\r\n\r\n".encode())
            answer = b"".join(iter(lambda: link.recv(4096), b""))
        return {"signed_in", "account", "damaged"} <= set(json.loads(answer.partition(b"\r\n\r\n")[2]))
    except (OSError, ValueError, TypeError):
        return False


def serve(port: int, open_page: bool = True, own_window: bool = True) -> None:
    try:
        server = Server((HOST, port), make_handler(Answers(), signin.Gate(DERIVED)))
    except OSError:
        if already_open(port):
            print(f"{APP_NAME} is already running at http://{HOST}:{port}")
            if open_page:
                window.show(f"http://{HOST}:{port}", own_window)
            return
        sys.exit(f"Port {port} is in use by another program. To use another one: uv run c9hack app --port {port + 1}")
    address = f"http://{HOST}:{server.server_port}"
    print(f"{APP_NAME} is running at {address}\nIt can only be reached from this computer. Press Ctrl+C to stop.")
    if open_page:
        window.show(address, own_window)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
