"""The slider from Safe to Risky, Plan B, and the slider's own test. On small made-up leagues. No real match data."""

import pytest

from c9hack import ai
from c9hack.analysis import board_test, risk_test, suggest
from c9hack.analysis.board import Piece
from c9hack.analysis.suggest import Spot
from tests.test_board import SCREEN, WALL, WALL_2, Board, bits
from tests.test_board_server import ASKED, answers  # noqa: F401 (a fixture)
from tests.test_suggest import FIVE, made, pick, place
from tests.test_tells import THEM

AT = {1: (0, 0), 2: (10, 0)}


def stood(zone, won, fight=False, agent="sova", **more):
    return {"agents": {"attacker": FIVE}, "seen": {agent: [("setup", AT[zone])]}, "we_win": won, "kills": [(5, "attacker", agent, "viper")] if fight else [], **more}


def choices(r, risk, *pieces):
    found, five, pools = suggest.options(r, "defender", THEM, "setup", list(pieces))
    return suggest.by_count(r, "defender", "setup", pools, found, list(pieces), five, risk)


@pytest.fixture
def two_ways():
    """Sova wins 12/20 from either place. From place 1 nobody fights him first, from place 2 he is in the first fight in 15/20."""
    return Board().play("a", 1, [stood(z, i < 12, fight=z == 2 and i < 15) for z in (1, 2) for i in range(20)]).load()


def test_the_slider_moves_an_agent_between_fewer_first_fights_and_more(two_ways):
    at = {risk: next((s.zone, s.fights, s.won, s.of) for s, _ in choices(two_ways, risk) if s.agent == "sova") for risk in suggest.RISKS}
    assert at == {-2: (1, 0, 12, 20), -1: (1, 0, 12, 20), 0: (1, 0, 12, 20), 1: (2, 15, 12, 20), 2: (2, 15, 12, 20)}


def test_risk_never_lets_in_a_place_that_won_less_than_normal():
    r = Board().play("a", 1, [stood(1, i < 15) for i in range(20)] + [stood(2, i < 2, fight=True) for i in range(20)]).load()
    assert [s.zone for s, _ in choices(r, 2)] == [1]


def test_off_the_middle_the_ai_gets_the_places_that_rank_highest_there():
    found = [Spot("seen", "sova", "", zone, 12, 20, fights=fights) for zone, fights in ((1, 0), (2, 5), (3, 10), (4, 15))] + [Spot("cast", "sova", "recon-bolt", 1, 12, 20)]
    zones = {risk: [s.zone for s in suggest.narrowed(found, risk) if s.kind == "seen"] for risk in (-2, 0, 2)}
    assert zones == {-2: [1, 2], 0: [1, 2, 3, 4], 2: [3, 4]}
    assert all(found[-1] in suggest.narrowed(found, risk) for risk in suggest.RISKS)


# ---- plan B

def test_plan_b_counts_only_rounds_where_what_was_placed_did_not_happen():
    r = Board().play("a", 1, [{"casts": [WALL]}, {"casts": [WALL_2]}, {}, {"agents": {"defender": ("jett",)}}]).load()
    left = lambda *pieces: suggest.otherwise(r, "setup", "defender", list(pieces))  # noqa: E731
    assert left() == left(Piece(False, "agent", "sova")) == r.all
    assert left(SCREEN) == bits(1, 2)  # Viper was played, and the wall did not come from place 1
    assert left(Piece(True, "cast", "viper", "toxic-screen")) == bits(2)  # from anywhere
    assert left(Piece(True, "agent", "viper")) == bits(0, 1, 2)
    assert left(SCREEN, Piece(True, "cast", "viper", "toxic-screen", 2)) == bits(2)


def test_plan_b_moves_the_same_agents_and_leaves_one_with_nowhere_to_go():
    """With the wall from place 1, Sova stands in place 1. Without it, he stands in place 2. The others only ever stand in place 1."""
    def round_(wall, zone, won):
        return {"agents": {"attacker": FIVE}, "casts": [wall], "seen": {a: [("setup", AT[zone if a == "sova" else 1])] for a in FIVE}, "we_win": won}
    r = Board().play("a", 1, [round_(WALL, 1, i < 12) for i in range(20)] + [round_(WALL_2, 2, i < 12) for i in range(20)]).load()
    plan_a = [s for s, _ in choices(r, 0, SCREEN)]
    assert {s.agent: s.zone for s in plan_a if s.kind == "seen"} == dict.fromkeys(FIVE, 1)
    plan_b = [s for s, _ in suggest.plan_b(r, "defender", THEM, "setup", [SCREEN], plan_a)]
    assert {s.agent: (s.zone, s.won, s.of, s.stays) for s in plan_b if s.kind == "seen"} == {a: (1, 12, 20, True) for a in FIVE[1:]} | {"sova": (2, 12, 20, False)}


def test_there_is_no_plan_b_when_nobody_can_move():
    r = Board().play("a", 1, [stood(1, i < 12) for i in range(20)]).load()
    plan_a = [s for s, _ in choices(r, 0)]
    assert plan_a and suggest.plan_b(r, "defender", THEM, "setup", [], plan_a) == []
    assert suggest.plan_b(r, "defender", THEM, "setup", [SCREEN], plan_a) == []  # and no round at all without the wall's agent


@pytest.mark.parametrize(("pieces", "words"), [
    ([], "Switch if they read Plan A."), ([Piece(True, "agent", "viper")], "Switch if they read Plan A."), ([SCREEN], "Switch if Viper's Toxic screen does not come from B Site."),
    ([Piece(True, "cast", "viper", "toxic-screen")], "Switch if Viper does not use Toxic screen."), ([Piece(True, "seen", "killjoy", zone=2)], "Switch if Killjoy is not at Zone 2."),
    ([Piece(True, "hold", zone=1)], "Switch if no Operator is at B Site."), ([Piece(True, "operator")], "Switch if nobody has an Operator."),
    ([Piece(True, "operator", "jett")], "Switch if Jett has no Operator."), ([Piece(True, "buy", buy="Eco")], "Switch if it is not their eco."),
    ([SCREEN, Piece(True, "seen", "killjoy", zone=2)], "Switch if they do none of what you placed.")])
def test_one_line_says_when_to_switch(pieces, words):
    assert suggest.switch_when(pieces, place) == words


# ---- through the server

def test_moving_the_slider_never_asks_the_ai_and_the_button_does(answers, monkeypatch):  # noqa: F811
    monkeypatch.setenv("GEMINI_API_KEY", "a-key")
    asked = []
    monkeypatch.setattr(ai, "ask", lambda *_: asked.append(1) or {"picks": [pick("p1")]})
    app = made(answers, monkeypatch)
    told = app.suggest({**ASKED, "risk": "2", "counted": "1"})
    assert (told["by"], told["why"], told["sent"], asked) == ("app", "", None, []) and told["picks"]
    assert app.suggest({**ASKED, "risk": "2"})["by"] == "ai" and asked == [1]  # one press, one request, whatever plan B needs


@pytest.mark.parametrize("risk", ["", "0", "3", "-9", "x", "1.5"])
def test_a_wrong_stop_means_the_middle(answers, monkeypatch, risk):  # noqa: F811
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = made(answers, monkeypatch)
    assert app.suggest({**ASKED, "risk": risk}) == app.suggest(ASKED)


def test_a_place_says_how_often_it_met_the_first_fight_and_an_ability_does_not():
    done = suggest.finish([(Spot("seen", "sova", "", 1, 12, 20, fights=3), ""), (Spot("cast", "sova", "recon-bolt", 1, 12, 20), "")], place)
    assert [(p["fights"], p["of"], p["stays"]) for p in done] == [(3, 20, False), (None, 20, False)]


# ---- the slider's own test

def league(lasts):
    """20 matches. Sova is in the first fight from place 2 and not from place 1, in the newest matches only if it `lasts`."""
    out = Board()
    for day in range(20):
        out.play(f"m{day:02}", day, [stood(z, i < 6, fight=(z == 2) if day < 16 or lasts else i % 2 == 0) for z in (1, 2) for i in range(10)])
    return out


def test_the_slider_holds_up_only_when_the_difference_does():
    for lasts in (True, False):
        found = league(lasts)
        r, (_, cut) = found.load(), board_test.cuts(found.db)
        told = risk_test.run({"testmap": r}, cut)
        assert told["held"] is lasts and told["matches"] == 4, told
        assert (told["fights"]["-2"], told["fights"]["2"]) == ((0.0, 1.0) if lasts else (0.5, 0.5))


def test_setups_are_picked_without_the_newest_matches():
    one, two = league(True), league(False)
    r, other, (_, cut) = one.load(), two.load(), board_test.cuts(one.db)
    picked = [risk_test.setups(risk_test.only(x, x.before(cut)), "defender", THEM, "setup") for x in (r, other)]
    assert picked[0] == picked[1] and picked[0][-2] != picked[0][2]


def test_a_league_with_nothing_to_compare_does_not_hold_up():
    found = Board().play("a", 1, [{}] * 3)
    assert risk_test.run({"testmap": found.load()}, board_test.cuts(found.db)[1])["held"] is False
