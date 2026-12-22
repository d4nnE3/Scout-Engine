"""Counting for the Utility and Operator views, on the small made-up league from test_tells."""

import json

import pytest
from tests.test_screen import add_names
from tests.test_tells import IN_1, IN_2, THEM, US, WIRE, League

from c9hack.analysis.filters import Filters, options, usual_five
from c9hack.analysis.operator import operator
from c9hack.analysis.utility import utility

ALL = Filters()


def hold(league, series, number, player=f"{US}-1", until=100.0, samples=((5, IN_1),), team=US, weapon="operator"):
    """`samples` are (seconds, place). The holder also carries the weapon in the round's snapshot."""
    league.add("holds", series, series, number, team, player, weapon, until, "round won")
    league.db.execute("UPDATE round_players SET items = list_append(items, ?) WHERE (series_id, round, player_id) = (?, ?, ?)",
                      [weapon, series, number, player])
    for seconds, (x, y) in samples:
        league.add("hold_positions", series, series, number, player, weapon, seconds, x, y)


def look(league, f=ALL, weapon="operator"):
    return operator(add_names(league), US, "defender", "testmap", weapon, f)


def test_every_round_is_seen_unsampled_or_gone():
    league = League().match("a", 1, US, [[]] * 6)
    hold(league, "a", 1, samples=((5, IN_1), (25, IN_1), (50, IN_2)))
    hold(league, "a", 2, until=15)  # gone before 20 s
    hold(league, "a", 3, until=90)  # still held, but nobody saw it after 5 s
    found = look(league)
    assert (found["held"], found["rounds"]) == (3, 6)
    assert [(w["seen"], w["no_sample"], w["gone"]) for w in found["windows"]] == [(3, 0, 0), (1, 1, 1), (1, 1, 1)]
    assert found["windows"][2]["zones"] == [{"zone": 2, "rounds": 1}]


def test_two_operators_in_one_round_count_once_but_both_holders_are_named():
    league = League().match("a", 1, US, [[]] * 4)
    league.add("round_players", "a", "a", 1, US, "us-2", "us-2", "jett", [])
    hold(league, "a", 1)
    hold(league, "a", 1, player="us-2", samples=((3, IN_2), (4, IN_2)))
    found = look(league)
    assert found["held"] == 1 and found["windows"][0]["seen"] == 1
    [match] = found["matches"]
    assert (match["rounds"], match["of"], len(match["holders"])) == (1, 4, 2)
    assert found["windows"][0]["spots"][0][:2] == list(IN_2)  # the holder with more samples


def test_a_spot_is_a_real_sample_and_zones_count_only_spots():
    league = League().match("a", 1, US, [[]])
    hold(league, "a", 1, samples=((2, IN_1), (4, IN_1), (6, IN_2)))
    [early, *_] = look(league)["windows"]
    assert early["spots"][0][:2] == list(IN_1) and early["zones"] == [{"zone": 1, "rounds": 1}]


def test_the_other_side_is_counted_too():
    league = League().match("a", 1, US, [[]] * 3).match("b", 2, US, [[]] * 5, side="attacker")
    hold(league, "b", 2)
    assert look(league)["other_side"] == {"rounds": 1, "of": 5}


def test_bands_add_up_and_other_teams_are_kept_apart():
    league = League().match("a", 1, US, [[]] * 5).match("b", 2, US, [[]] * 3, loadout=4000).match("o", 1, THEM, [[]] * 7)
    hold(league, "a", 2)
    hold(league, "o", 1, player="them-1", team=THEM)
    bands = {b["band"]: (b["rounds"], b["of"], b["others"]["rounds"], b["others"]["of"]) for b in look(league)["bands"]}
    assert bands == {"under 5k": (0, 3, 0, 0), "5k to 10k": (0, 0, 0, 0), "10k to 20k": (0, 0, 0, 0), "over 20k": (1, 5, 1, 7)}


@pytest.mark.parametrize(("side", "order"), [("defender", ["deep", "middle", "forward"]), ("attacker", ["forward", "middle", "deep"])])
def test_forward_means_towards_the_other_teams_start(side, order):
    league = League().match("a", 1, US, [[]] * 3, side=side).match("o", 1, THEM, [[]], side="attacker" if side == "defender" else "defender")
    league.db.execute("UPDATE round_teams SET start_x = 3000 WHERE side = 'attacker'")
    for number, x in enumerate((100, 1000, 2900), 1):
        hold(league, "a", number, samples=((5, (x, 0)),))
    found = operator(add_names(league), US, side, "testmap", "operator", ALL)["windows"][0]
    assert [depth for *_, depth in sorted(found["spots"])] == order
    assert found["compared"] == 3


def test_a_weapon_nobody_had_says_so_without_breaking():
    found = look(League().match("a", 1, US, [[]] * 4))
    assert found["held"] == 0 and found["matches"][0]["holders"] == []
    assert all(w["seen"] == w["gone"] == w["no_sample"] == w["compared"] == 0 for w in found["windows"])
    json.dumps(found)


def test_a_holder_filter_keeps_the_rounds_played():
    league = League().match("a", 1, US, [[]] * 4)
    hold(league, "a", 1)
    assert look(league, Filters(player="someone"))["rounds"] == 4
    assert operator(league.db, US, "defender", "testmap", "operator", Filters(player="someone"))["held"] == 0


def test_odin_and_operator_are_counted_apart():
    league = League().match("a", 1, US, [[]] * 4)
    hold(league, "a", 1, weapon="odin")
    assert look(league, weapon="odin")["held"] == 1
    assert operator(league.db, US, "defender", "testmap", "operator", ALL)["held"] == 0


def test_utility_counts_a_round_once_and_an_ability_only_with_its_agent():
    league = League().match("a", 1, US, [WIRE * 3] * 2 + [[]] * 2).match("b", 2, US, [[]] * 5, agent="jett")
    db = add_names(league)
    found = utility(db, US, "defender", "testmap", ALL)
    assert found["rounds"] == 9 and len(found["casts"]) == 6
    assert found["groups"][0] == {"group": "placeable", "abilities": [
        {"id": "trapwire", "ability": "Trapwire", "agent": "Cypher", "rounds": 2, "of": 4}]}
    assert utility(db, US, "defender", "testmap", Filters(ability="trapwire"))["rounds"] == 4


def test_utility_groups_keep_the_order_coaches_asked_for():
    found = utility(add_names(League().match("a", 1, US, [WIRE])), US, "defender", "testmap", ALL)
    assert [g["group"] for g in found["groups"]] == ["placeable", "recon", "smoke", "stall", "flash"]


def test_filters_narrow_the_rounds():
    league = League().match("a", 1, US, [WIRE] * 3).match("b", 2, US, [WIRE] * 2).match("c", 3, US, [[]] * 4, agent="jett")
    league.db.execute("UPDATE games SET patch = '2' WHERE series_id = 'b'")
    db = add_names(league)
    rounds = {name: utility(db, US, "defender", "testmap", f)["rounds"] for name, f in {
        "all": ALL, "patch": Filters(patch="2"), "agent": Filters(agent="jett"), "five": Filters(five=True),
        "both": Filters(player=f"{US}-1", agent="cypher"), "none": Filters(player="nobody")}.items()}
    assert rounds == {"all": 9, "patch": 2, "agent": 4, "five": 5, "both": 5, "none": 0}
    assert usual_five(db, US, "testmap") == {"agents": ["cypher"], "games": 2, "of": 3}
    assert [p["id"] for p in options(db, US, "defender", "testmap")["patches"]] == ["1", "2"]


def test_other_teams_are_compared_on_the_same_patch():
    league = League().match("a", 1, US, [[]] * 3).match("o", 1, THEM, [[]] * 7).match("p", 2, THEM, [[]] * 4)
    league.db.execute("UPDATE games SET patch = '2' WHERE series_id = 'p'")
    assert look(league)["bands"][3]["others"]["of"] == 11
    assert operator(league.db, US, "defender", "testmap", "operator", Filters(patch="1"))["bands"][3]["others"]["of"] == 7
