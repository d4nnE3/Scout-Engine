"""The local web app: a small server from Python's standard library, reachable only from this computer.

It answers questions from `derived/matches.duckdb` and serves the page. Match data never leaves the computer.
"""

import json
import sys
import threading
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import duckdb

from c9hack.analysis import library, screen, tells
from c9hack.analysis.shapes import map_shapes
from c9hack.analysis.zones import Zones, load_zones
from c9hack.config import APP_NAME, DERIVED, DataMissing, data_dir
from c9hack.pipeline.store import open_store

HOST = "127.0.0.1"
STATIC = Path(__file__).parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".txt": "text/plain"}
SIDES = {"attack": "attacker", "defense": "defender"}


class Problem(Exception):
    """Something the person can fix. The page shows `title` and `fix`."""

    def __init__(self, status: HTTPStatus, kind: str, title: str, fix: str = "", **more: object):
        super().__init__(title)
        self.status, self.body = status, {"problem": kind, "title": title, "fix": fix, **more}


class Answers:
    """One database connection, used by one request at a time."""

    def __init__(self, folder: Path = DERIVED):
        self.folder, self.lock = folder, threading.Lock()
        self.db: duckdb.DuckDBPyConnection | None = None
        self.maps: dict = {}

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
            raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "no database", "No matches have been read yet.",
                          "Stop the app, run this, then start it again:\n  uv run c9hack build")
        try:
            db = open_store(path)
            zones = load_zones(db, self.folder / "zones.json")
            tells.prepare(db, zones)
            self.maps = {"shapes": map_shapes(db, zones), "names": names(zones), "starts": screen.starts(db)}
        except duckdb.Error as error:
            raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "no database", "The match database could not be opened.",
                          "If a build is running, wait for it. Otherwise delete derived/matches.duckdb and run:\n"
                          "  uv run c9hack build") from error
        self.db = db
        return db

    def choices(self, _: dict[str, str]) -> dict:
        db = self.ready()
        file = self.folder / "held-up.json"
        fresh = file.is_file() and file.stat().st_mtime >= (self.folder / "matches.duckdb").stat().st_mtime
        league = json.loads(file.read_text(encoding="utf-8")) if fresh else None
        return {"app": APP_NAME, "teams": screen.choices(db), "league": league, **self.maps}

    def prep(self, asked: dict[str, str]) -> dict:
        db = self.ready()
        team, map_name, side = (asked.get(name, "") for name in ("team", "map", "side"))
        if side not in SIDES:
            raise Problem(HTTPStatus.BAD_REQUEST, "bad choice", "Choose attack or defense.")
        found = screen.prep(db, team, SIDES[side], map_name, asked.get("check") or None)
        if found is None:
            other = next((t for t in screen.choices(db) if t["id"] == team), None)
            title = "No rounds for this choice."
            fix = f"{other['name']} has the most matches on {other['maps'][0]['map'].capitalize()}." if other else ""
            raise Problem(HTTPStatus.NOT_FOUND, "no rounds", title, fix,
                          suggest={"team": team, "map": other["maps"][0]["map"], "side": side} if other else None)
        return found


def names(zones: Zones) -> dict[str, dict[int, str]]:
    """Reads both files people edit by hand, so a mistake in either gets its own message."""
    try:
        library.rules()
        return library.zone_names(zones)
    except (ValueError, KeyError, TypeError) as error:
        raise Problem(HTTPStatus.SERVICE_UNAVAILABLE, "bad file", "A file in src/c9hack/library has a mistake.",
                      f"Fix this, then reload the page:\n  {error}") from error


def make_handler(answers: Answers) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            url = urlsplit(self.path)
            # Another website could point its own name at this computer. Only answer to ours.
            if self.headers.get("Host", "").rsplit(":", 1)[0] not in (HOST, "localhost"):
                return self.send(HTTPStatus.FORBIDDEN, b"Open this app at http://127.0.0.1", ".txt")
            if not url.path.startswith("/api/"):
                return self.page(url.path)
            asked = {name: values[-1] for name, values in parse_qs(url.query).items()}
            question = {"/api/choices": answers.choices, "/api/prep": answers.prep}.get(url.path)
            try:
                if question is None:
                    raise Problem(HTTPStatus.NOT_FOUND, "bad choice", "There is nothing at this address.")
                with answers.lock:
                    status, body = HTTPStatus.OK, question(asked)
            except Problem as problem:
                status, body = problem.status, problem.body
            except Exception as error:  # say what broke, so the page never blames the wrong thing
                traceback.print_exc()
                status = HTTPStatus.INTERNAL_SERVER_ERROR
                body = {"problem": "bug", "title": "The app hit an error.", "fix": f"{type(error).__name__}: {error}"}
            self.send(status, json.dumps(body, ensure_ascii=False).encode(), ".json")

        def page(self, path: str) -> None:
            file = (STATIC / (path.lstrip("/") or "index.html")).resolve()
            if not file.is_relative_to(STATIC.resolve()) or file.suffix not in TYPES or not file.is_file():
                return self.send(HTTPStatus.NOT_FOUND, b"Not found", ".txt")
            self.send(HTTPStatus.OK, file.read_bytes(), file.suffix)

        def send(self, status: HTTPStatus, body: bytes, kind: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", TYPES.get(kind, "application/json; charset=utf-8"))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            pass

    return Handler


def serve(port: int, open_page: bool = True) -> None:
    try:
        server = ThreadingHTTPServer((HOST, port), make_handler(Answers()))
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
