"""The coach's own players, the fives they make, and Suggest setup for a chosen five. Every player here is made up. No real match data."""

import json

import pytest

from c9hack import ai, private, server
from c9hack.analysis import roster, suggest
from c9hack.analysis.marks import Refused
from tests.test_board_server import ASKED, answers  # noqa: F401 (a fixture)
from tests.test_signin import GOOD, ask, gate, kept, quick  # noqa: F401 (fixtures)
from tests.test_suggest import FIVE, app, made, pick, r  # noqa: F401 (fixtures)
from tests.test_tells import THEM

AGENTS = ["fade", "jett", "kay/o", "killjoy", "neon", "omen", "sova", "viper"]
# Six made-up players. Dee and Flo can both play Viper, and only Bo plays Sova.
SIX = [("Ash", {"neon": 5, "jett": 4}), ("Bo", {"sova": 4, "fade": 3}), ("Cam", {"omen": 5}), ("Dee", {"viper": 5, "omen": 2}), ("Eli", {"killjoy": 3}), ("Flo", {"viper": 3, "fade": 5, "killjoy": 4})]
TOP, SECOND, THIRD = (("killjoy", "neon", "omen", "sova", "viper"), 6), (("fade", "killjoy", "neon", "omen", "viper"), 3), (("fade", "jett", "omen", "sova", "viper"), 1)
PLAYED = [TOP, SECOND, THIRD]


def team(*players):
    return [{"id": str(n), "name": name, "note": "", "ratings": rated, "example": False} for n, (name, rated) in enumerate(players, 1)]


def without(found):
    """Each five by who sits out."""
    return {"".join({"1", "2", "3", "4", "5", "6"} - set(f["five"])): f for f in found}


# ---- line-ups

def test_six_players_give_the_six_line_ups_worked_out_by_hand():
    found = roster.line_ups(team(*SIX), PLAYED)
    by = without(found)
    assert {out: f["best"] and (f["best"]["maps"], f["best"]["low"], f["best"]["total"]) for out, f in by.items()} == {
        "6": (6, 3, 22),  # Ash 5, Bo 4, Cam 5, Dee 5, Eli 3
        "5": (6, 4, 23),  # Flo on Killjoy 4 instead of Eli
        "4": (6, 3, 20),  # Flo on Viper 3, Eli on Killjoy 3
        "3": None, "2": (3, 3, 23), "1": None}  # without Bo: Ash 5, Cam 5, Dee 5, Flo on Fade 5, Eli on Killjoy 3
    assert [f["best"] and (f["best"]["low"], f["best"]["total"]) for f in found] == [(4, 23), (3, 23), (3, 22), (3, 20), None, None]
    assert {s["agent"]: s["player"] for s in by["5"]["best"]["agents"]} == {"Killjoy": "6", "Neon": "1", "Omen": "3", "Sova": "2", "Viper": "4"}
    assert {out: f["fills"] for out, f in by.items()} == {"6": 2, "5": 3, "4": 2, "3": 0, "2": 1, "1": 0}
    assert by["3"]["missing"] == "Nobody here is rated 3 or more on Omen." and by["2"]["missing"] == "Nobody here is rated 3 or more on Sova."
    assert all(by[out]["missing"] is None for out in "456")


@pytest.mark.parametrize(("players", "words"), [
    ([("A", {"neon": 5, "omen": 5}), ("B", {"sova": 5}), ("C", {"viper": 5}), ("D", {"killjoy": 5}), ("E", {})], "Only A is rated 3 or more on Neon and Omen."),
    ([("A", {"neon": 5, "omen": 5, "sova": 5}), ("B", {"neon": 3, "omen": 3, "sova": 3}), ("C", {"viper": 5}), ("D", {"killjoy": 5}), ("E", {})], "Only A and B are rated 3 or more on Neon, Omen and Sova."),
    ([("A", {"neon": 5}), ("B", {"sova": 2}), ("C", {"viper": 5}), ("D", {"killjoy": 5}), ("E", {})], "Nobody here is rated 3 or more on Omen or Sova."),
])
def test_what_is_missing_is_named(players, words):
    found, = roster.line_ups(team(*players), [TOP])
    assert (found["best"], found["missing"]) == (None, words)


@pytest.mark.parametrize(("size", "fives"), [(0, 0), (4, 0), (5, 1), (6, 6), (8, 56)])
def test_every_five_the_roster_allows(size, fives):
    saved = {"players": team(*[(f"P{n}", {a: 3 for a in AGENTS}) for n in range(size)]), "fives": {}}
    seen = roster.view(saved, PLAYED, AGENTS, {"haven": 10}, "haven")
    assert (seen["of"], len(seen["fives"])) == (fives, min(fives, 6)) and (seen["line_ups"], seen["teams"]) == (3, 10)
    assert roster.line_ups(saved["players"], []) == []


def test_line_ups_played_equally_often_go_by_who_suits_them():
    players = team(("A", {"neon": 3, "jett": 5}), ("B", {"omen": 4}), ("C", {"sova": 4}), ("D", {"viper": 4}), ("E", {"killjoy": 4, "fade": 4}))
    even = [(("killjoy", "neon", "omen", "sova", "viper"), 2), (("fade", "jett", "omen", "sova", "viper"), 2)]
    best = roster.line_ups(players, even)[0]
    assert (best["best"]["low"], best["best"]["total"], best["missing"]) == (4, 21, None)


def test_who_plays_what_agrees_with_trying_everything():
    """The quick check whether a line-up can be filled, against every order of the players."""
    from itertools import permutations
    from random import Random
    dice = Random(1)
    for _ in range(300):
        ratings = {str(n): {a: dice.randint(1, 5) for a in AGENTS if dice.random() < .35} for n in range(5)}
        agents = dice.sample(AGENTS, 5)
        ways = [[ratings[p].get(a, 0) for a, p in zip(agents, order, strict=True)] for order in permutations(ratings)]
        good = [(min(w), sum(w)) for w in ways if min(w) >= 3]
        who = roster.who_plays(agents, ratings)
        assert (roster.covered(agents, ratings) == 5) == bool(good) == bool(who)
        assert roster.covered(agents, ratings) == max(sum(r >= 3 for r in w) for w in ways)
        if who:
            rated = [ratings[p][a] for a, p in who.items()]
            assert (min(rated), sum(rated)) == max(good) and len(set(who.values())) == 5


# ---- what may be saved

def change(was, said):
    return roster.changed(was, said, AGENTS, ["haven", "lotus"])


def test_players_are_added_edited_and_removed():
    one = change(roster.empty(), {"player": {"id": "", "name": "  Ash  ", "note": "", "ratings": {"neon": 5}}})
    assert one["players"] == [{"id": "1", "name": "Ash", "note": "", "ratings": {"neon": 5}, "example": False}]
    two = change(change(one, {"player": {"id": "", "name": "", "note": "", "ratings": {}}}), {"player": {"id": "1", "name": "Ash", "note": "Lead", "ratings": {}}})
    assert [(p["id"], p["note"]) for p in two["players"]] == [("1", "Lead"), ("2", "")] and roster.called(two["players"])["2"] == "Player 2"
    assert [p["id"] for p in change(change(two, {"remove": "1"}), {"player": {"id": "", "name": "New", "note": "", "ratings": {}}})["players"]] == ["2", "1"]
    full = {"players": team(*[("P", {})] * roster.MOST), "fives": {}}
    with pytest.raises(Refused):
        change(full, {"player": {"id": "", "name": "", "note": "", "ratings": {}}})


@pytest.mark.parametrize("player", [None, "Ash", {}, {"ratings": {"neon": 0}}, {"ratings": {"neon": 6}}, {"ratings": {"neon": True}}, {"ratings": {"neon": "5"}}, {"ratings": {"Ash": 5}}, {"ratings": []},
                                    {"name": "x" * 25}, {"name": 5}, {"name": "a\u202eb"}, {"note": "x" * 201}, {"note": "\ud800"}, {"id": "7"}, {"id": 1}])
def test_a_player_that_cannot_be_kept_is_refused(player):
    good = {"id": "", "name": "Ash", "note": "", "ratings": {"neon": 5}}
    with pytest.raises(Refused):
        change(roster.empty(), {"player": {**good, **player} if isinstance(player, dict) and player else player})


def test_a_five_belongs_to_one_map_and_goes_with_its_player():
    saved = change({"players": team(*SIX), "fives": {}}, {"five": ["5", "1", "2", "3", "4"], "map": "haven"})
    assert saved["fives"] == {"haven": ["1", "2", "3", "4", "5"]}
    assert roster.chosen(saved, "lotus") is None and roster.chosen(saved, "haven")["names"]["1"] == "Ash"
    assert change(saved, {"five": [], "map": "haven"})["fives"] == {}
    assert change(saved, {"remove": "6"})["fives"] and not change(saved, {"remove": "1"})["fives"]
    for bad in (["1"], ["1", "1", "2", "3", "4"], ["1", "2", "3", "4", "9"], "12345", None):
        with pytest.raises(Refused):
            change(saved, {"five": bad, "map": "haven"})
    with pytest.raises(Refused):
        change(saved, {"five": [], "map": "Ash"})


def test_the_example_is_marked_and_only_for_an_empty_roster():
    saved = change(roster.empty(), {"example": True})
    assert len(saved["players"]) == 6 and all(p["example"] for p in saved["players"]) and all(n.endswith("(example)") for n in roster.called(saved["players"]).values())
    first = saved["players"][0]
    edited = roster.changed(saved, {"player": first | {"example": False, "name": "Zed"}}, AGENTS, [])
    assert edited["players"][0]["example"] is True  # a page cannot take the label off
    with pytest.raises(Refused):
        change(saved, {"example": True})


# ---- who can read it

NEW = {"league": "gc-na-2026", "map": "haven", "player": {"id": "", "name": "Secret Sam", "note": "Tilts", "ratings": {"neon": 5}}}


@pytest.fixture
def sheet(ask, gate, monkeypatch):  # noqa: F811
    monkeypatch.setattr(server.Answers, "agents_and_maps", lambda self: (AGENTS, server.Counter(haven=10)))
    monkeypatch.setattr(server.Answers, "keep", lambda self, key, make: PLAYED)
    return lambda cookie: [p["name"] for p in ask("/api/roster?map=haven", cookie=cookie)[1]["players"]]


def test_the_demo_never_sees_the_accounts_roster_nor_another_demos(ask, sheet, tmp_path):  # noqa: F811
    coach, one, two = kept(ask("/sign-up", "POST", GOOD)[2]), *(kept(ask("/demo", "POST")[2]) for _ in range(2))
    assert [p["id"] for p in ask("/api/players", "POST", NEW, cookie=coach)[1]["players"]] == ["1"]
    ask("/api/players", "POST", NEW | {"player": NEW["player"] | {"name": "Demo"}}, cookie=one)
    assert (sheet(coach), sheet(one), sheet(two)) == (["Secret Sam"], ["Demo"], [])
    assert (tmp_path / private.FILE).stat().st_mode & 0o077 == 0 and "Demo" not in (tmp_path / private.FILE).read_text()
    assert ask("/api/imports", cookie=coach)[1]["rostered"] == 1
    ask("/api/delete-mine", "POST", cookie=coach)
    assert sheet(coach) == [] and sheet(one) == ["Demo"]


def test_nothing_typed_is_in_a_log_or_an_error(ask, sheet, capfd):  # noqa: F811
    demo = kept(ask("/demo", "POST")[2])
    bad = [NEW | {"player": NEW["player"] | more} for more in ({"name": "Secret Sam" * 9}, {"id": "Secret Sam"}, {"ratings": {"Secret Sam": 5}})] + [{"player": "Secret Sam"}, ["Secret Sam"], NEW | {"player": ["Secret Sam"]}]
    told = [ask("/api/players", "POST", x, cookie=demo) for x in bad]
    assert [t[0] for t in told] == [400] * 6 and "Secret" not in json.dumps([t[1] for t in told]) + "".join(capfd.readouterr())


def test_a_roster_broken_by_hand_is_explained_and_never_written_over(ask, sheet, tmp_path):  # noqa: F811
    coach, file = kept(ask("/sign-up", "POST", GOOD)[2]), tmp_path / private.FILE
    for bad in (1, {}, {"players": [{"id": "1"}], "fives": {}}, {"players": team(("Secret Sam", {"neon": "x"})), "fives": {}}, {"players": [], "fives": {"haven": ["1"]}}):
        file.write_text(json.dumps({"marks": [], "roster": bad}))
        was = file.read_text()
        for status, told, _ in (ask("/api/roster?map=haven", cookie=coach), ask("/api/players", "POST", NEW, cookie=coach)):
            assert status == 503 and "Secret" not in json.dumps(told)
        assert file.read_text() == was
    file.write_text('{"marks": []}')  # from before there was a roster
    assert sheet(coach) == []


# ---- Suggest setup for a chosen five

def ours(*rated):
    return roster.chosen({"players": team(*rated), "fives": {"haven": ["1", "2", "3", "4", "5"]}}, "haven")


CAN = [(f"Secret {a}", {a: 4}) for a in FIVE]


def setup(r, five, *pieces):  # noqa: F811
    may = roster.may_join(five["ratings"]) if five else suggest.anyone
    found, usual, pools = suggest.options(r, "defender", THEM, "setup", list(pieces), may)
    return {s.agent for s, _ in suggest.by_count(r, "defender", "setup", pools, found, list(pieces), usual, may=may)}


def test_a_setup_uses_only_agents_the_five_can_play_one_each(r):  # noqa: F811
    everyone = setup(r, None)
    assert everyone and setup(r, ours(*CAN)) == everyone
    a, b = sorted(everyone)[:2]
    fewer = setup(r, ours(*[(n, {} if a in rated else rated) for n, rated in CAN]))
    assert a not in fewer and b in fewer
    shared = setup(r, ours(("A", {a: 5, b: 5}), *[("x", {})] * 4))
    assert len(shared) == 1 and shared <= {a, b}  # one player cannot play two agents


def test_who_plays_what_is_named_and_never_sent(app, monkeypatch):  # noqa: F811
    sent = []
    monkeypatch.setenv("GEMINI_API_KEY", "a-key")
    monkeypatch.setattr(ai, "ask", lambda system, words, *_: sent.append(words) or {"picks": [pick("p1")]})
    app = made(app, monkeypatch)
    found = app.suggest(ASKED, ours(*CAN))
    assert found["by"] == "ai" and all(p["player"] == f"Secret {p['agent']}" for p in found["picks"]) and found["ours"][0].startswith("Secret")
    assert "Secret" not in "".join(sent) + json.dumps(found["sent"])
    assert "player" not in app.suggest(ASKED)["picks"][0] and "ours" not in app.suggest(ASKED)
    one = json.loads((app.suggest(ASKED, ours(CAN[0], *[("x", {})] * 4)), sent[-1])[1])
    assert {o["agent"] for o in one["options"]} == {"Sova"}  # the AI is only offered agents these five can play together


def test_an_agent_put_on_the_board_by_hand_stays_and_has_no_name():
    ratings = ours(*CAN)["ratings"]  # sova, omen, jett, sage and iso, in that order
    assert roster.players_for({"viper", "jett"}, {"sova"}, ratings) == {"sova": "1", "jett": "3"}
    may = roster.may_join(ratings)
    assert may({"viper"}, "sova") and may({"viper"}, "viper") and not may(set(), "viper")
