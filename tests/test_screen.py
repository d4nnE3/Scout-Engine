"""What the Prep screen is told, on the small made-up league from test_tells."""

import json

import pytest
from tests.test_tells import IN_1, IN_2, THEM, THIRD, US, WIRE, League, others

from c9hack.analysis import library, screen, tells
from c9hack.analysis.abilities import GROUPS
from c9hack.analysis.tells import Habit

MOVED = [("trapwire", -10, IN_2)]


def add_names(league):
    """The screen names opponents, so each game needs both teams."""
    for series, team in league.db.execute("SELECT DISTINCT series_id, team_id FROM round_teams").fetchall():
        other = THIRD if team == THEM else THEM
        league.add("teams", series, series, team, team.upper(), 0, True)
        league.add("teams", series, series, other, other.upper(), 0, False)
    return league.ready()


def moved_league():
    league = others(League()).match("a", 1, US, [WIRE] * 9 + [[]] * 2)
    return add_names(league.match("z", 9, US, [MOVED] * 7 + [[]] * 3))


def test_evidence_adds_up_and_names_the_opponent():
    [card] = [c for c in screen.prep(moved_league(), US, "defender", "testmap")["tells"] if c["kind"] == "map"]
    earlier = [r for r in card["evidence"] if r["part"] == "earlier"]
    assert (sum(r["did"] for r in earlier), len(earlier)) == (card["earlier"]["rounds"], card["earlier"]["of"]) == (9, 11)
    assert [r["round"] for r in earlier] == list(range(1, 12))
    assert earlier[0]["spots"] == [list(IN_1)] and earlier[-1]["spots"] == []
    assert earlier[0]["opponent"] == "THEM"
    assert card["spots"] == [[*IN_1, False]] * 9


def test_a_faded_habit_says_where_it_went_with_counts():
    [card] = [c for c in screen.prep(moved_league(), US, "defender", "testmap")["tells"] if c["kind"] == "map"]
    assert card["verdict"] == "faded"
    # The spots are where those later casts came from, so the page can name the place.
    assert card["moved"] == [{"zone": 2, "rounds": 7, "of": 10, "spots": [[1510, 10]] * 7}]
    assert card["counter"] == "Do not plan for this spot. It came from Zone 1 in 0/10 newer rounds, Zone 2 in 7/10."
    assert card["plans"] is None and card["answer"].startswith("Safe: ")  # the answer stays for a coach who plans for it anyway


def test_every_counter_is_two_short_plans_that_differ_in_who_takes_the_fight():
    for number, rule in enumerate(library.rules(), 1):
        safe, risky = rule["safe"], rule["risky"]
        for words in (safe, risky):
            assert words.endswith(".") and words.count(". ") <= 1 and len(words) <= 170, (number, words)
            assert not any(c.isdigit() for c in words) and not any(w in words.lower() for w in ("always", "best", "wins more", "safer")), (number, words)
        assert not any(w in safe.lower() for w in ("flash over", "flash through", "swing", "as a pair")), (number, safe)
        assert any(w in risky.lower() for w in ("as a pair", "together", "with a second", "second player", "defuse", "gap")), (number, risky)


def test_lost_rounds_count_only_rounds_where_it_happened():
    league = others(League()).match("a", 1, US, [WIRE] * 9 + [[]] * 2).match("z", 9, US, [WIRE] * 10)
    league.db.execute("UPDATE rounds SET winner = 'them' WHERE series_id = 'a' AND round IN (1, 2, 11)")
    card = screen.prep(add_names(league), US, "defender", "testmap")["tells"][0]
    assert card["lost"] == {"rounds": 2, "of": 19}


def test_a_new_exact_spot_in_the_same_zone_is_counted():
    """Zone 1 is one square, so 'near' is 1 m from the old spot and 'far' is in the same zone but over 2 m away."""
    league = others(League()).match("a", 1, US, [WIRE] * 10)
    near, far = [("trapwire", -10, (110, 10))], [("trapwire", -10, (149, 149))]
    db = add_names(league.match("z", 9, US, [near] * 4 + [far] * 6))
    assert screen.prep(db, US, "defender", "testmap")["tells"][0]["same_spot"] == {"rounds": 10, "of": 10}
    db.execute("UPDATE used SET x = 400 WHERE x = 149")
    assert screen.prep(db, US, "defender", "testmap")["tells"][0]["same_spot"] == {"rounds": 4, "of": 10}


@pytest.mark.parametrize(("later", "first"), [([WIRE] * 10, 1), ([WIRE] * 2 + [[]] * 18, None), ([[]] * 10, None)])
def test_plan_first_needs_a_habit_that_held_up_on_enough_rounds(later, first):
    league = others(League()).match("a", 1, US, [WIRE] * 10 + [[]] * 60).match("z", 9, US, later)
    assert first_of(screen.prep(add_names(league), US, "defender", "testmap")) == first


def first_of(found):
    return next((c["number"] for c in found["tells"] if c["first"]), None)


def test_plan_first_passes_over_a_habit_that_was_rare_when_checked():
    """3/10 newer rounds keeps the earlier rate of 10/40, but is under a third."""
    for newer, first in ((3, None), (4, 1)):
        league = others(League(), rounds=40).match("a", 1, US, [WIRE] * 10 + [[]] * 30)
        found = screen.prep(add_names(league.match("z", 9, US, [WIRE] * newer + [[]] * (10 - newer))), US, "defender", "testmap")
        assert found["tells"][0]["verdict"] == "held up"
        assert first_of(found) == first


def test_plan_first_passes_over_a_player_who_is_gone():
    league = others(League()).match("a", 1, US, [WIRE] * 10).match("b", 5, US, [WIRE] * 10)
    found = screen.prep(add_names(league.match("z", 9, US, [[]] * 10, map_name="other", player="new")), US, "defender", "testmap")
    assert {c["doubt"] for c in found["tells"]} == {"Whoever did this was not in their newest match"}
    assert first_of(found) is None


def test_a_player_habit_on_another_agent_than_they_used_here_is_flagged():
    league = others(League()).match("a", 1, US, [WIRE] * 10, map_name="other").match("b", 3, US, [[]] * 10, agent="jett")
    db = add_names(league.match("z", 9, US, [WIRE] * 10, map_name="other"))
    [card] = screen.prep(db, US, "defender", "testmap")["tells"]
    assert card["verdict"] == "held up" and not card["first"]
    assert card["doubt"] == "Played Jett on Testmap on Jan 04, not Cypher" and card["doubt"] in card["notes"]


def test_numbers_follow_the_order_on_screen():
    cards = [{"verdict": v, "doubt": None, "later": {"rounds": n, "of": 10}, "was": n}
             for v, n in (("faded", 1), ("not tested yet", 0), ("held up", 5), ("held up", 9))]
    shown = screen.in_order(cards)
    assert [(c["number"], c["was"], c["first"]) for c in shown] == [(1, 9, True), (2, 5, False), (3, 1, False), (4, 0, False)]


def test_a_count_says_what_it_counts_and_how_many_matches():
    league = others(League()).match("a", 1, US, [WIRE] * 10).match("b", 2, US, [[]] * 10)
    card = screen.prep(add_names(league.match("z", 9, US, [WIRE] * 10)), US, "defender", "testmap")["tells"][0]
    assert card["earlier"] == {"rounds": 10, "of": 20, "matches": 1, "of_matches": 2}
    assert card["basis"] in ("rounds with Cypher", "rounds on Cypher")


def test_a_team_habit_keeps_its_condition():
    league = others(League()).match("a", 1, US, [[]] * 10, items=["operator"])
    db = add_names(league.match("z", 9, US, [[]] * 10))
    plan = tells.split(db, US, "defender", None)
    [tell] = [t for t in tells.find(db, plan) if t.habit.kind == "team"]
    card = screen.tell_card(db, tell, tells.split(db, US, "defender", "testmap"))
    assert card["needs"] == "with a team loadout over 20k" and card["basis"] == "rounds with a team loadout over 20k"


def test_any_map_habits_say_when_they_include_this_map():
    """This map's only match is kept for checking here, but it is an earlier match for habits on any map."""
    league = others(League()).match("a", 1, US, [WIRE] * 4, map_name="other").match("b", 3, US, [[]] * 11)
    found = screen.prep(add_names(league.match("z", 9, US, [[]] * 10, map_name="other")), US, "defender", "testmap")
    assert found["earlier"]["rounds"] == 0
    assert found["any_map"] == {"rounds_here": 11, "matches_elsewhere": 1}


@pytest.mark.parametrize("action", ["shear", "razorvine", "cyber-cage", "chokehold"])
def test_no_advice_to_break_a_device_that_may_not_be_breakable(action):
    for side in ("attack", "defense"):
        for window in ("setup", "0-20s", "40s+"):
            text = library.in_words(library.counter(Habit("map", "x", action, 1, window, ""), side, {"ability": "A", "when": "B"}))
            assert not any(word in text.lower() for word in ("clear", "break", "look for", "shoot"))


def test_starts_come_from_every_team():
    league = League().match("a", 1, US, [[]] * 3).match("b", 2, THEM, [[]] * 3, side="attacker")
    league.db.execute("UPDATE round_teams SET start_x = 500, start_y = -20 WHERE side = 'attacker'")
    assert screen.starts(league.db) == {"testmap": {"attack": [500, -20], "defense": [0, 0]}}


def test_heat_uses_earlier_matches_only():
    found = screen.prep(moved_league(), US, "defender", "testmap")
    assert {tuple(c[:2]) for c in found["casts"]} == {IN_1}
    assert found["earlier"] == {"matches": 1, "rounds": 11}
    assert [m["part"] for m in found["matches"]] == ["earlier", "checked"]


def test_matches_after_a_chosen_one_are_marked_not_used():
    league = others(League()).match("a", 1, US, [WIRE] * 10).match("b", 5, US, [WIRE] * 10)
    found = screen.prep(add_names(league.match("c", 9, US, [WIRE] * 10)), US, "defender", "testmap", "b")
    assert [m["part"] for m in found["matches"]] == ["earlier", "checked", "not used"]


def test_no_rounds_gives_none_and_everything_can_be_sent():
    db = moved_league()
    assert screen.prep(db, US, "attacker", "testmap") is None
    json.dumps([screen.prep(db, US, "defender", "testmap"), screen.choices(db)])


@pytest.mark.parametrize("action", [a for g in GROUPS.values() for a in g] + ["operator", "odin"])
def test_every_habit_has_a_counter_with_no_blanks(action):
    words = {"ability": "ABILITY", "zone": "Zone 1", "player": "P", "when": "after 40 seconds"}
    for kind in ("map", "player", "team"):
        for window in ("setup", "0-20s", "40s+", "start"):
            for side in ("attack", "defense"):
                text = library.in_words(library.counter(Habit(kind, "x", action, 1, window, ""), side, words))
                assert text and "{" not in text and "landed" not in text and "bought" not in text
                if side == "attack":  # they attack, so the reader is not the one going in
                    assert not any(w in text for w in ("arrive, ", "commits", "draw it out", "Go before", "go in", "another site"))
                if window == "setup":
                    assert "draw it out" not in text and "Go before" not in text


def test_a_zone_name_follows_its_place_and_a_wrong_one_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "FOLDER", tmp_path)
    (tmp_path / "zone_names.toml").write_text('[[testmap]]\nname = "Garden"\nx = 1510\ny = 10\n')
    assert library.zone_names({"testmap": {(0, 0): 1, (10, 0): 2}}) == {"testmap": {2: "Garden"}}
    with pytest.raises(ValueError, match="Garden"):
        library.zone_names({"testmap": {(0, 0): 1}})
