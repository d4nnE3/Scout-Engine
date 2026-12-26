"""The local server: who may ask, what it says when something is missing, and what it will not hand out."""

import http.client
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from c9hack import server, signin


@pytest.fixture
def ask(tmp_path, monkeypatch):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("page")
    (tmp_path / "secret.txt").write_text("secret")
    monkeypatch.setattr(server, "STATIC", static)
    gate = signin.Gate(tmp_path)
    token = gate.demo()
    running = server.Server((server.HOST, 0), server.make_handler(server.Answers(tmp_path), gate))
    threading.Thread(target=running.serve_forever, args=(0.01,), daemon=True).start()  # stops quickly

    def get(path, host=None, how="GET", **headers):
        """Signed in to the demo, as every test here but the ones in test_signin.py needs."""
        link = http.client.HTTPConnection(server.HOST, running.server_port)
        link.request(how, path, headers={"Host": host or f"{server.HOST}:{running.server_port}", "Cookie": f"{signin.cookie_name(running.server_port)}={token}", **headers})
        answer = link.getresponse()
        return answer.status, answer.read().decode()

    yield get
    running.shutdown()
    running.server_close()


def test_it_can_only_be_reached_from_this_computer():
    assert server.HOST == "127.0.0.1"


def test_a_page_full_of_files_can_be_asked_for_at_once(ask):
    with ThreadPoolExecutor(60) as pool:
        assert {status for status, _ in pool.map(ask, ["/"] * 300)} == {200}


def test_other_host_names_are_refused(ask):
    assert ask("/", host="evil.example")[0] == 403
    assert ask("/api/choices", host="evil.example:8765")[0] == 403
    assert ask("/", host="localhost:8765") == (200, "page")


@pytest.mark.parametrize("origin", [None, "null", "https://evil.example", "http://127.0.0.1:1"])
def test_another_website_cannot_post_to_the_app(ask, monkeypatch, origin):
    monkeypatch.setattr(server.Answers, "of", lambda *_: pytest.fail("it was asked"))
    assert ask("/api/report", how="POST", **({"Origin": origin} if origin else {}))[0] == 403


def test_our_own_page_can_ask_the_ai_for_a_report_and_nothing_else(ask, monkeypatch):
    monkeypatch.setattr(server.Answers, "ai_report", lambda self, asked: {"league": self.league.id, **asked})
    status, body = ask("/api/report?side=attack&league=gc-br-2026", host="localhost:5", how="POST", Origin="http://localhost:5")
    assert status == 200 and json.loads(body) == {"league": "gc-br-2026", "side": "attack"}
    for path in ("/api/prep", "/api/board", "/api/ai_report"):
        assert ask(path, host="localhost:5", how="POST", Origin="http://localhost:5")[0] == 404


def test_opening_the_report_never_asks_the_ai(ask, monkeypatch):
    monkeypatch.setattr(server.Answers, "ai_report", lambda *_: pytest.fail("the AI was asked"))
    monkeypatch.setattr(server.Answers, "report", lambda self, asked: {"league": self.league.id, **asked})
    status, body = ask("/api/report?side=attack&league=gc-br-2026", host="localhost:5")
    assert status == 200 and json.loads(body) == {"league": "gc-br-2026", "side": "attack"}
    assert ask("/api/ai_report", host="localhost:5")[0] == 404


@pytest.mark.parametrize("path", ["/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "//etc/passwd", "/nope.js"])
def test_files_outside_the_page_are_never_served(ask, path):
    status, body = ask(path)
    assert status == 404 and "secret" not in body


def test_missing_data_says_how_to_fix_it(ask, tmp_path, monkeypatch):
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "none"))
    status, body = ask("/api/choices")
    told = json.loads(body)
    assert status == 503 and told["problem"] == "no data" and "git clone" in told["fix"]


@pytest.fixture
def own_data(tmp_path, monkeypatch):
    """A match data folder that looks right, so no test needs the real one."""
    for name in ("val/series.csv", "meta/games.csv"):
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).write_text("")
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path))


def test_missing_database_says_to_build(ask, own_data):
    told = json.loads(ask("/api/prep?team=1&map=haven&side=attack")[1])
    assert told["problem"] == "no database" and "uv run c9hack build" in told["fix"]


@pytest.fixture
def own_library(tmp_path, monkeypatch):
    """An empty library folder. Rules are kept after the first read, so forget them before and after."""
    monkeypatch.setattr(server.library, "FOLDER", tmp_path)
    server.library.rules.cache_clear()
    yield tmp_path
    server.library.rules.cache_clear()


@pytest.mark.parametrize(("counters", "names", "told"), [
    ('[[rule]]\ntext = "Expect {abilty}."', "", "counters.toml, rule 1: unknown word in braces 'abilty'"),
    ('[[rule]]\nsides = ["attack"]\ntext = "x"', "", "counters.toml, rule 1: unknown word 'sides'"),
    ('[[rule]]\nside = ["attack"]', "", "counters.toml, rule 1: it has no text"),
    ("", '[[haven]]\nname = "Garden"\ny = 1', "zone_names.toml: a place on haven has no x"),
])
def test_a_mistake_in_a_file_people_edit_is_named(own_library, counters, names, told):
    (own_library / "counters.toml").write_text(counters)
    (own_library / "zone_names.toml").write_text(names)
    with pytest.raises(server.Problem) as problem:
        server.names({"haven": {(0, 0): 1}})
    assert told in problem.value.body["fix"]


def test_an_unexpected_error_is_told_not_hidden(ask, monkeypatch):
    def broken(*_):
        raise RuntimeError("something odd")
    monkeypatch.setattr(server.Answers, "ready", broken)
    status, body = ask("/api/choices")
    assert status == 500 and "something odd" in json.loads(body)["fix"]


def test_a_damaged_database_is_explained(ask, tmp_path):
    (tmp_path / "matches.duckdb").write_text("not a database")
    told = json.loads(ask("/api/choices")[1])
    assert told["problem"] == "no database" and "could not be opened" in told["title"]


@pytest.mark.parametrize("path", ["/api/utility", "/api/operator"])
def test_a_wrong_choice_is_explained(monkeypatch, tmp_path, path):
    answers = server.Answers(tmp_path)
    monkeypatch.setattr(answers, "ready", lambda: None)
    view = {"/api/utility": answers.utility, "/api/operator": answers.operator}[path]
    with pytest.raises(server.Problem) as problem:
        view({"team": "1", "map": "haven", "side": "left"})
    assert "attack or defense" in problem.value.body["title"]


def test_only_the_operator_and_odin_can_be_asked_for(tmp_path):
    with pytest.raises(server.Problem) as problem:
        server.Answers(tmp_path).operator({"weapon": "vandal"})
    assert "Operator or the Odin" in problem.value.body["title"]


def test_another_teams_match_is_not_called_an_empty_map(monkeypatch, tmp_path):
    answers = server.Answers(tmp_path)
    monkeypatch.setattr(answers, "ready", lambda: None)
    monkeypatch.setattr(server.screen, "choices", lambda db: [{"id": "1", "name": "Us", "maps": [{"map": "lotus"}, {"map": "haven"}]}])
    with pytest.raises(server.Problem) as problem:
        answers.no_rounds({"team": "1", "map": "haven", "side": "attack", "check": "9"})
    assert problem.value.body["title"] == "Us did not play that match here."
    assert problem.value.body["suggest"]["map"] == "haven"


@pytest.mark.parametrize(("path", "what"), [("/api/opponent?team=1", "team"), ("/api/match?match=1", "match")])
def test_a_team_or_match_we_do_not_have_is_explained(ask, monkeypatch, path, what):
    monkeypatch.setattr(server.Answers, "ready", lambda self: None)
    monkeypatch.setattr(server.record, what if what == "match" else "opponent", lambda db, wanted: None)
    status, body = ask(path)
    assert status == 404 and json.loads(body)["title"] == f"We do not have this {what}."


def test_the_dashboard_links_an_event_to_a_team_by_any_of_its_names(own_library, monkeypatch, tmp_path):
    (own_library / "events.toml").write_text(
        '[[event]]\ndate = 2099-01-02\nevent = "Final"\nopponent = "old NAME"\nsource = "https://example.com"\n'
        '[[event]]\ndate = 2099-01-01\nevent = "Semi"\nsource = "https://example.com"\n')
    (own_library / "results.toml").write_text("")
    answers = server.Answers(tmp_path)
    monkeypatch.setattr(answers, "ready", lambda: None)
    monkeypatch.setattr(server.record, "team_names", lambda db: {"7": ["New name", "Old name"]})
    monkeypatch.setattr(server.record, "dashboard", lambda db: {})
    assert [(e["date"], e["opponent"], e["team"]) for e in answers.dashboard({})["events"]] == [
        ("Jan 1, 2099", None, None), ("Jan 2, 2099", "old NAME", "7")]


def test_a_mistake_in_the_events_file_reaches_the_page(own_library, monkeypatch, tmp_path):
    (own_library / "events.toml").write_text("[[event]\n")
    answers = server.Answers(tmp_path)
    monkeypatch.setattr(answers, "ready", lambda: None)
    with pytest.raises(server.Problem) as problem:
        answers.dashboard({})
    assert problem.value.body["problem"] == "bad file"


def test_the_operator_view_shows_the_match_asked_for_or_the_newest(monkeypatch, tmp_path):
    answers, asked = server.Answers(tmp_path), {"team": "1", "map": "haven", "side": "attack"}
    monkeypatch.setattr(answers, "browse", lambda asked, view: view(None, ("1", "attacker", "haven"), server.Filters()))
    monkeypatch.setattr(server, "operator", lambda *_: {"matches": [{"id": "new"}, {"id": "old"}]})
    monkeypatch.setattr(server, "timeline", lambda db, series, *_: series)
    found = [answers.operator({**asked, "match": m}) for m in ("old", "gone", "")]
    assert [(f["timeline"], f["instead"]) for f in found] == [("old", False), ("new", True), ("new", False)]


def test_a_league_that_was_not_read_says_how_to_read_it(ask, own_data):
    status, body = ask("/api/choices?league=gc-br-2026")
    told = json.loads(body)
    assert status == 503 and told["problem"] == "not read" and "uv run c9hack build --league gc-br-2026" in told["fix"]


@pytest.mark.parametrize("league", ["nope", "../..", "gc-na-2026/../x"])
def test_an_unknown_league_never_reaches_the_disk(ask, league):
    status, body = ask(f"/api/choices?league={league}")
    assert status == 404 and json.loads(body)["title"] == "We do not have this league."


def test_each_league_has_its_own_folder_and_answers(tmp_path):
    answers = server.Answers(tmp_path)
    other = answers.of("gc-na-2025")
    assert answers.of("") is answers.of("gc-na-2026") is answers and answers.of("gc-na-2025") is other
    assert (answers.folder, other.folder) == (tmp_path, tmp_path / "leagues" / "gc-na-2025")
    (tmp_path / "matches.duckdb").touch()
    assert [x["id"] for x in answers.leagues({})["leagues"] if x["read"]] == ["gc-na-2026"]


def test_an_event_belongs_to_one_league_at_most():
    from c9hack.pipeline.leagues import LEAGUES
    events = ["Game Changers NA - Split 1 2026", "Game Changers NA - Split 1 2025", "VCT Americas - Kickoff 2025", "Game Changers Championship - 2025"]
    assert [[x.id for x in LEAGUES if x.has(e)] for e in events] == [["gc-na-2026"], ["gc-na-2025"], ["vct-americas-2025"], []]


@pytest.mark.parametrize(("asked", "used"), [
    ({"map": "haven", "rounds": "5", "half": "attack"}, ("haven", "m", "", "attack", "5")),
    ({"map": "nowhere", "rounds": "best", "half": "left", "who": "7"}, ("lotus", "m", "7", "", ""))])
def test_a_mistyped_heat_map_choice_falls_back_to_everything(monkeypatch, tmp_path, asked, used):
    answers, seen = server.Answers(tmp_path), []
    monkeypatch.setattr(answers, "ready", lambda: None)
    monkeypatch.setattr(server, "heat", lambda db, team, *rest: seen.append(rest) or {"events": [], "numbers": [5]})
    answers.heat(asked, "1", ["lotus", "haven"], "m")
    assert seen == [used]


def test_a_round_this_map_did_not_have_falls_back_to_every_round(monkeypatch, tmp_path):
    answers, seen = server.Answers(tmp_path), []
    monkeypatch.setattr(answers, "ready", lambda: None)
    monkeypatch.setattr(server, "heat", lambda *asked: seen.append(asked[-1]) or {"events": [], "numbers": [1, 2]})
    answers.heat({"rounds": "99"}, "1", ["lotus"], "m")
    assert seen == ["99", ""]
