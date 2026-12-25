"""What If through the server: from the address the page asks for, to the answer, on the small made-up league."""

import http.client
import json
import threading

import pytest

from c9hack import ai, server, signin
from c9hack.analysis import tells
from c9hack.analysis.board import Piece
from tests.test_board import WALL, WALL_2, ZONES, Board
from tests.test_tells import THEM, US

ASKED = {"team": THEM, "map": "testmap", "side": "defense"}
SCREEN = "t:c:viper:toxic-screen:1:50:50"


@pytest.fixture
def answers(tmp_path, monkeypatch):
    """The real answers on a made-up league: they put the wall up from place 1 in 24 of 30 rounds."""
    made = Board().play("a", 1, [{"casts": [WALL], "we_win": True}] * 24 + [{"casts": [WALL_2]}] * 6)
    tells.prepare(made.db, ZONES)
    out = server.Answers(tmp_path)
    out.zones, out.maps = ZONES, {"names": {"testmap": {1: "B Site"}}, "typed": {}}
    monkeypatch.setattr(out, "ready", lambda: made.db)
    monkeypatch.setattr(server.screen, "choices", lambda db: [{"id": THEM, "name": "Quokkas", "us": False, "maps": [{"map": "testmap"}]},
                                                              {"id": US, "name": "Us", "us": True, "maps": [{"map": "testmap"}]}])
    monkeypatch.setattr(out, "habits_for", lambda *_: [])
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return out


def test_a_board_is_counted_from_its_address(answers):
    empty, one = answers.board(ASKED), answers.board({**ASKED, "board": SCREEN})
    assert (empty["rounds"], empty["scope"], empty["matched"]) == (30, "opponent", [])
    assert (one["rounds"], one["ignored"], one["matched"]) == (24, [], ["their Viper Toxic screen from B Site"])
    assert (one["events"]["win"]["k"], one["events"]["win"]["n"], one["events"]["win"]["normal"]["n"]) == (24, 24, 30)
    json.dumps(one)  # the page gets it as JSON


def test_an_untested_league_never_shows_the_boards_own_rate(answers):
    found = answers.board({**ASKED, "board": SCREEN})
    assert found["tested"] is None and found["events"]["win"]["uses"] == "untested" and "rate" not in found["events"]["win"]


def test_a_habit_is_on_the_board_only_as_the_same_kind_of_piece(answers, monkeypatch):
    """A buy level has no agent or place, and neither has a team's Operator habit. They are still different things."""
    monkeypatch.undo()
    habit = {"piece": {"kind": "o", "agent": "", "ability": "", "zone": 0, "part": 0}, "number": 1}
    answers.kept["prep", THEM, "defense", "testmap"] = {"tells": [habit]}
    for piece, on in ((Piece(True, "buy", buy="Eco"), False), (Piece(False, "operator"), False), (Piece(True, "operator"), True)):
        assert [t["on_board"] for t in answers.habits_for(ASKED, "setup", [piece])] == [on]


def test_the_part_of_the_round_changes_the_question_and_a_wrong_one_means_the_first(answers):
    assert answers.board({**ASKED, "when": "3"})["part"] == "40s+"
    assert {answers.board({**ASKED, "when": w})["part"] for w in ("", "0", "4", "-1", "x")} == {"setup"}


def test_a_place_without_a_name_is_still_told_apart(answers):
    assert answers.set_up(ASKED).called == {1: "B Site", 2: "Zone 2"}


@pytest.mark.parametrize("board", ["t:c:viper:toxic-screen:99:0:0", "x:s:viper::1:0:0", "t:s:nobody::1:0:0", "t:b:Rich", "t:s:viper::1:0:0;t:s:viper::2:0:0", "nonsense"])
@pytest.mark.parametrize("ask", ["board", "plan", "ai_plan"])
def test_a_bad_board_is_explained_and_never_sent(answers, monkeypatch, ask, board):
    monkeypatch.setattr(ai, "ask_with_lookups", lambda *_, **__: pytest.fail("it was sent"))
    with pytest.raises(server.Problem) as problem:
        getattr(answers, ask)({**ASKED, "mode": "ours", "board": board})
    assert problem.value.body["problem"] == "bad board"


def test_an_unknown_team_or_map_is_explained(answers):
    for wrong in ({"team": "nobody"}, {"map": "nowhere"}):
        with pytest.raises(server.Problem):
            answers.board({**ASKED, **wrong})


def test_last_season_is_only_added_when_it_was_read(answers):
    found = answers.board({**ASKED, "wide": "1"})
    assert found["wide"]["on"] is False and found["wide"]["can"] is False


@pytest.mark.parametrize("mode", [None, "", "mine", "SYSTEM"])
def test_a_plan_needs_one_of_the_two_modes(answers, mode):
    with pytest.raises(server.Problem) as problem:
        answers.plan({**ASKED, **({"mode": mode} if mode is not None else {})})
    assert "plan" in problem.value.body["title"]


def test_what_would_be_sent_names_no_team(answers):
    sends = json.dumps(answers.plan({**ASKED, "mode": "theirs", "board": SCREEN})["sends"])
    assert "Toxic screen" in sends and "B Site" in sends
    assert "Quokkas" not in sends and f"{THEM}-viper" not in sends and f'"{THEM}"' not in sends


def test_without_a_key_nothing_is_sent_and_it_says_so(answers):
    found = answers.ai_plan({**ASKED, "mode": "ours", "board": SCREEN})
    assert found == {"plan": None, "why": "No API key is set.", "sent": None}


def test_the_rest_of_the_app_works_while_the_ai_is_writing(answers, monkeypatch):
    """The lock is free while we wait for the AI, and held again for each lookup."""
    free = []

    def slow(system, messages, schema, tools, use, until, lookups):
        def other():  # a different request, on its own thread
            if got := answers.lock.acquire(timeout=1):
                answers.lock.release()
            free.append(got)
        thread = threading.Thread(target=other)
        thread.start()
        thread.join()
        free.append(json.loads(use("buy_levels", {}))["buy_levels"] != [])
        raise ai.NoAnswer("The AI took too long.")

    monkeypatch.setattr(ai, "ask_with_lookups", slow)
    found = answers.ai_plan({**ASKED, "mode": "ours", "board": SCREEN})
    assert free == [True, True] and found["plan"] is None and found["why"] == "The AI took too long." and found["sent"]["messages"]


def test_a_plan_that_fails_our_checks_is_not_shown(answers, monkeypatch):
    monkeypatch.setattr(ai, "ask_with_lookups", lambda *_: {"plan": "just win"})
    found = answers.ai_plan({**ASKED, "mode": "ours", "board": SCREEN})
    assert found["plan"] is None and "did not pass our checks" in found["why"]


@pytest.mark.parametrize("path", ["/api/report", "/api/plan"])
def test_only_our_own_page_may_ask_the_ai(monkeypatch, tmp_path, path):
    """Another website, or a page with no address, is refused before anything is counted."""
    asked = []
    for name in ("ai_report", "ai_plan"):
        monkeypatch.setattr(server.Answers, name, lambda self, about, name=name: asked.append(name) or {})
    gate = signin.Gate(tmp_path)
    running = server.Server((server.HOST, 0), server.make_handler(server.Answers(tmp_path), gate))
    threading.Thread(target=running.serve_forever, args=(0.01,), daemon=True).start()
    own = f"http://{server.HOST}:{running.server_port}"

    session = {"Cookie": f"{signin.cookie_name(running.server_port)}={gate.demo()}"}

    def post(origin):
        link = http.client.HTTPConnection(server.HOST, running.server_port)
        link.request("POST", path, headers=session | ({"Origin": origin} if origin else {}))
        return link.getresponse().status

    try:
        assert [post(o) for o in (None, "null", "https://evil.example", f"{own}0")] == [403] * 4 and asked == []
        assert post(own) == 200 and asked == [server.WRITES[path]]
    finally:
        running.shutdown()
        running.server_close()
