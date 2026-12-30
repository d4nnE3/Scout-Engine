"""What If suggestions: what is counted, and what the AI may and may not say. On the small made-up league. No real match data."""

import json

import pytest

from c9hack import ai
from c9hack.analysis import suggest, tells
from c9hack.analysis.board import Piece
from tests.test_board import FULL, IN_1, KJ, SCREEN, SOVA, WALL, WALL_2, ZONES, Board, bits
from tests.test_board_server import ASKED, answers  # noqa: F401 (a fixture)
from tests.test_tells import THEM

FIVE = ("sova", "omen", "jett", "sage", "iso")
SEEN = {"sova": [("setup", (0, 0))], "omen": [("setup", (10, 0))]}
BOLT = ("attacker", "sova", "recon-bolt", -5, IN_1)


def place(zone):
    return {1: "B Site", 2: "Zone 2"}[zone]


@pytest.fixture
def r():
    """Our side attacks. Sova stands in place 1 in 20 rounds and we win 12 of them; Omen in place 2 in the same 20. Then 9 rounds elsewhere."""
    agents = {"attacker": FIVE}
    each = [{"agents": agents, "seen": SEEN, "casts": [BOLT], "we_win": i < 12} for i in range(20)]
    return Board().play("a", 1, each + [{"agents": agents, "seen": {"sova": [("setup", (10, 0))]}, "we_win": False}] * 9).load()


def spots(r, *pieces, pool=None):
    return suggest.spots(r, "defender", "setup", r.all if pool is None else pool, list(pieces))


def by_count(r, *pieces, pools=None):
    pools = pools or [r.all]
    return suggest.by_count(r, "defender", "setup", pools, spots(r, *pieces, pool=pools[0]), list(pieces), list(FIVE))


def test_a_spot_counts_the_rounds_an_agent_was_there_and_the_ones_its_side_won(r):
    assert [(s.kind, s.agent, s.ability, s.zone, s.won, s.of) for s in spots(r)] == [("seen", "omen", "", 2, 12, 20), ("seen", "sova", "", 1, 12, 20), ("cast", "sova", "recon-bolt", 1, 12, 20)]


def test_fewer_than_ten_rounds_is_not_a_suggestion(r):
    assert not any(s.agent == "sova" and s.zone == 2 for s in spots(r))  # seen there in 9
    assert spots(r, pool=(1 << 9) - 1) == []
    assert {s.of for s in spots(r, pool=(1 << 10) - 1)} == {10}


def test_a_spot_that_won_less_than_normal_is_not_a_suggestion():
    """Sova wins 3 of 12 from place 1 and 9 of 12 from place 2, where 12 of 24 is normal. In the bad rounds alone, place 1 is still a bad place."""
    rounds = [{"agents": {"attacker": FIVE}, "seen": {"sova": [("setup", at)]}, "casts": [BOLT] if at == (0, 0) else [], "we_win": i < good} for at, good in (((0, 0), 3), ((10, 0), 9)) for i in range(12)]
    r = Board().play("a", 1, rounds).load()
    assert [(s.zone, s.won, s.of) for s in spots(r)] == [(2, 9, 12)]
    assert spots(r, pool=(1 << 12) - 1) == []


def test_what_is_on_the_board_is_not_suggested_again(r):
    assert [s.agent for s in spots(r, SOVA) if s.kind == "seen"] == ["omen"]
    assert not any(s.kind == "cast" for s in spots(r, Piece(False, "cast", "sova", "recon-bolt", 1)))
    assert len(spots(r, SCREEN, FULL)) == 3  # the opponent's pieces take no seat of ours


def test_with_five_on_our_side_only_they_can_be_placed(r):
    others = [Piece(False, "agent", a) for a in ("sova", "jett", "sage", "iso", "breach")]
    assert {s.agent for s in spots(r, *others)} == {"sova"}


def test_the_usual_five_is_the_one_played_most_and_keeps_who_is_chosen(r):
    assert suggest.usual_team(r, "defender", r.all, set()) == sorted(FIVE) == suggest.usual_team(r, "defender", r.all, {"sova"})
    assert suggest.usual_team(r, "defender", r.all, {"breach"}) == ["breach"]  # never played together, so nobody is made up


def test_our_own_picks_spread_out_and_never_repeat_an_agent(r):
    picks = by_count(r)
    assert sorted((s.agent, s.zone) for s, _ in picks if s.kind == "seen") == [("omen", 2), ("sova", 1)]
    assert [s.agent for s, _ in by_count(r, SOVA) if s.kind == "seen"] == ["omen"]
    full = [Piece(False, "agent", a) for a in ("jett", "sage", "iso", "breach", "sova")]
    assert {s.agent for s, _ in by_count(r, *full)} == {"sova"}  # a sixth agent is never added


def test_the_closest_rounds_share_the_most_with_the_board():
    r = Board().play("a", 1, [{"casts": [WALL], "seen": {"killjoy": [("setup", (0, 0))]}}, {"casts": [WALL_2]}, {}, {"agents": {"defender": ("jett",)}}]).play("b", 2, [{}], them="others").load()
    # This opponent, Viper, Killjoy, the screen, its place, Killjoy's place: six points at most, and one agent asked for twice is one point.
    assert suggest.closest(r, "defender", THEM, "setup", [SCREEN, KJ, Piece(True, "agent", "viper")]) == [bits(0), bits(0, 1), bits(0, 1, 2), bits(0, 1, 2, 4), r.all]
    assert suggest.closest(r, "defender", THEM, "setup", []) == [bits(0, 1, 2, 3), r.all]
    assert suggest.closest(r, "defender", "nobody", "setup", []) == [r.all]


def test_the_suggestion_follows_what_the_opponent_placed():
    """Sova wins from place 1 when they screen from place 1, and from place 2 when they screen from place 2."""
    others = {a: [("setup", (0, 0))] for a in FIVE[1:]}
    rounds = [{"agents": {"attacker": FIVE}, "casts": [wall], "seen": others | {"sova": [("setup", at)]}, "we_win": won}
              for wall, good in ((WALL, (0, 0)), (WALL_2, (10, 0))) for at in ((0, 0), (10, 0)) for won in [at == good] * 12]
    r = Board().play("a", 1, rounds).load()
    for zone in (1, 2):
        pieces = [Piece(True, "cast", "viper", "toxic-screen", zone)]
        found, five, pools = suggest.options(r, "defender", THEM, "setup", pieces)
        assert pools[0].bit_count() == 24 and set(five) == set(FIVE)
        assert {s.agent: s.zone for s, _ in suggest.by_count(r, "defender", "setup", pools, found, pieces, five)}["sova"] == zone


def test_each_agent_gets_one_ability_it_used_from_where_it_stands(r):
    assert [(s.agent, s.ability, s.wider) for s, _ in by_count(r) if s.kind == "cast"] == [("sova", "recon-bolt", False)]
    assert not [s for s, _ in by_count(r, Piece(False, "seen", "sova", zone=2)) if s.kind == "cast"]  # never cast from there while in place 2
    assert not [s for s, _ in by_count(r, SOVA, Piece(False, "cast", "sova", "shock-bolt", 1)) if s.kind == "cast"]  # it already has one


def test_an_ability_too_rare_in_the_closest_rounds_is_counted_in_wider_ones_and_says_so(r):
    stands = Piece(False, "seen", "sova", zone=1)
    [cast] = [s for s, _ in by_count(r, stands, pools=[bits(*range(9)), r.all]) if s.kind == "cast"]
    assert (cast.won, cast.of, cast.wider) == (12, 20, True)
    assert suggest.finish([(cast, "")], place)[0]["wider"] is True


def pick(id="p1", job="Hold the lane, then swing with Sova."):
    return {"id": id, "job": job}


def test_good_picks_pass_and_come_back_with_our_own_counts(r):
    found = spots(r)
    assert suggest.check({"picks": [pick("p3"), pick("p2"), pick("p1", "Smoke, then hold Zone 2.")]}, found, [], place) == []  # Zone 2 is a place's name, not a count
    done = suggest.finish([(found[2], "Scan first."), (found[1], "")], place)
    assert [(p["kind"], p["name"], p["place"], p["won"], p["of"], p["job"]) for p in done] == [("s", "Sova", "B Site", 12, 20, ""), ("c", "Sova Recon bolt", "B Site", 12, 20, "Scan first.")]


@pytest.mark.parametrize(("picks", "why"), [
    (None, "needs a list"), ([], "needs a list"), ([{"id": "p1"}], "needs a list"), ([{**pick(), "won": "90%"}], "needs a list"), ([pick("p9")], "no option called p9"),
    ([pick("p1"), pick("p1")], "one place"), ([pick("p3")], "not placed"), ([pick(job="You win 60% here.")], "number"), ([pick(job="It landed on the site.")], "p1:"),
    ([pick(job=" ")], "one short order"), ([pick(job="x" * 200)], "one short order")])
def test_picks_that_break_a_rule_are_named(r, picks, why):
    wrong = suggest.check({"picks": picks}, spots(r), [], place)
    assert wrong and any(why in w for w in wrong), wrong


def test_a_sixth_agent_is_refused(r):
    others = [Piece(False, "agent", a) for a in ("jett", "sage", "iso", "breach", "cypher")]
    assert any("5 agents" in w for w in suggest.check({"picks": [pick("p1")]}, spots(r), others, place))


# ---- through the server

@pytest.fixture
def app(answers, monkeypatch, r):  # noqa: F811
    monkeypatch.setenv("GEMINI_API_KEY", "a-key")
    return answers


def made(app, monkeypatch):
    """The same league, with our side seen often enough to suggest something."""
    league = Board().play("a", 1, [{"agents": {"attacker": FIVE}, "seen": SEEN, "casts": [BOLT, WALL], "we_win": i < 12} for i in range(20)])
    tells.prepare(league.db, ZONES)
    monkeypatch.setattr(app, "ready", lambda: league.db)
    return app


def test_the_ai_picks_from_counted_spots_and_the_app_stays_free(app, monkeypatch):
    sent = []

    def ask(system, words, schema, thinking):
        assert not app.lock.locked()
        sent.append(words)
        return {"picks": [pick("p2"), pick("p1")]}

    monkeypatch.setattr(ai, "ask", ask)
    told = made(app, monkeypatch).suggest({**ASKED, "board": "t:c:viper:toxic-screen:1:50:50"})
    assert (told["by"], told["why"], sorted(p["agent"] for p in told["picks"])) == ("ai", "", ["omen", "sova"])
    assert told["sent"]["messages"] == sent and "a-key" not in json.dumps(told)
    assert not any(name in sent[0] for name in ("Quokkas", "them", "2026", "50"))  # no team, player, date or coordinate
    assert json.loads(sent[0])["opponent_on_the_board"] == ["Viper Toxic screen at B Site"] and json.loads(sent[0])["options"][0]["rounds_won"] == "12/20"


@pytest.mark.parametrize("answer", [ai.NoAnswer("The AI took too long."), {"picks": [pick("p99")]}])
def test_when_the_ai_cannot_the_counts_pick_and_say_so(app, monkeypatch, answer):
    def ask(*_):
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(ai, "ask", ask)
    told = made(app, monkeypatch).suggest(ASKED)
    assert (told["by"], len(told["picks"]), {p["job"] for p in told["picks"]}) == ("app", 3, {""}) and told["why"]  # two agents and an ability


def test_with_no_key_nothing_is_sent_and_with_no_rounds_nothing_is_asked(app, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    told = made(app, monkeypatch).suggest(ASKED)
    assert (told["sent"], told["why"], told["by"]) == (None, "", "app") and told["picks"]
    monkeypatch.setattr(ai, "ask", lambda *_: pytest.fail("it was asked"))
    assert app.suggest({**ASKED, "when": "3"})["picks"] == []  # nobody was seen that late
