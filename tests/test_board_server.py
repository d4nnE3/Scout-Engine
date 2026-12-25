"""What If through the server: from the address the page asks for, to the answer, on the small made-up league."""

import json

import pytest

from c9hack import server
from c9hack.analysis import library, tells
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
def test_a_bad_board_is_explained(answers, board):
    with pytest.raises(server.Problem) as problem:
        answers.board({**ASKED, "board": board})
    assert problem.value.body["problem"] == "bad board"


def test_an_unknown_team_or_map_is_explained(answers):
    for wrong in ({"team": "nobody"}, {"map": "nowhere"}):
        with pytest.raises(server.Problem):
            answers.board({**ASKED, **wrong})


def test_last_season_is_only_added_when_it_was_read(answers):
    found = answers.board({**ASKED, "wide": "1"})
    assert found["wide"]["on"] is False and found["wide"]["can"] is False


def test_a_note_comes_for_their_abilities_only_and_for_the_part_and_side_asked(answers):
    wall = lambda **more: answers.board({**ASKED, "board": SCREEN, **more})["notes"]  # noqa: E731
    [found] = wall()
    assert found == {"name": "Viper Toxic screen", **library.note("toxic-screen", "setup", "defense")}
    assert wall(when="3") == [{"name": "Viper Toxic screen", **library.note("toxic-screen", "40s+", "defense")}] != [found]
    for none in ("", "t:s:viper::1:0:0", "t:b:Eco", SCREEN.replace("t:", "o:", 1)):
        assert answers.board({**ASKED, "board": none})["notes"] == []


def test_their_operator_has_one_note_wherever_it_is(answers):
    pieces = [Piece(True, "operator"), Piece(True, "hold", zone=1), Piece(False, "operator")]
    assert answers.notes_for(pieces, "setup", "attack") == [{"name": "Operator", **library.note("operator", "start", "attack")}]
