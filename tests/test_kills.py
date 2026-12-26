"""Kills: what is read from the feed, what is left out, and what the player table and heat map count."""

import pytest

from c9hack.analysis import economy, kills, record
from c9hack.analysis.filters import Filters
from c9hack.pipeline.match import Match, build
from tests.feed import BLUE, RED, Feed
from tests.test_record import BLUE as SKY
from tests.test_record import C9, Season, won


def one_round(*steps) -> Match:
    """Round 1, live at 30 s and won by Red at 90 s, with these steps in it."""
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30)
    for step in steps:
        step(feed)
    feed.won(1, RED, 90)
    return build("s", feed.lines, {})


def test_a_kill_keeps_its_time_weapon_and_both_places():
    [kill] = one_round(lambda f: f.killed("1", "2", 42.5)).rounds[0].kills
    assert (kill.killer_id, kill.victim_id, kill.weapon, kill.seconds, kill.first, kill.phase) == ("1", "2", "vandal", 12.5, True, "live")
    assert (kill.killer_at, kill.victim_at) == ((1.0, 2.0), (3.0, 4.0))


def test_only_the_earliest_kill_that_stands_is_the_first():
    taken_back = {}

    def early(f):
        taken_back["corr"] = f.killed("1", "2", 40)
        f.undo("player-killed-player", "1", "2", taken_back["corr"], 41)
        f.killed("2", "1", 45), f.killed("1", "2", 50)

    found = one_round(early).rounds[0].kills
    assert [(k.killer_id, k.seconds, k.first) for k in found] == [("2", 15.0, True), ("1", 20.0, False)]


def test_self_and_team_kills_are_counted_apart_and_never_take_the_first_kill():
    match = one_round(lambda f: f.killed("1", "1", 35, kind="player-selfkilled-player"), lambda f: f.killed("2", "2", 36, kind="player-teamkilled-player"),
                      lambda f: f.killed("1", "2", 40))
    assert match.rounds[0].other_deaths == [("1", "self"), ("2", "team")]
    assert [k.first for k in match.rounds[0].kills] == [True]


def test_a_kill_of_a_team_mate_is_never_a_kill_whatever_the_feed_calls_it():
    match = one_round(lambda f: f.killed("1", "1", 35))
    assert match.rounds[0].kills == [] and match.rounds[0].other_deaths == [("1", "team")]


def test_a_missing_weapon_or_place_stays_missing():
    [kill] = one_round(lambda f: f.killed("1", "2", 40, gun=None, spots=((1.0, 2.0), (-50000.0, 3.0)))).rounds[0].kills
    assert (kill.weapon, kill.killer_at, kill.victim_at) == (None, (1.0, 2.0), None)


def test_a_kill_after_the_win_counts_and_says_so():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30), feed.won(1, RED, 60), feed.killed("1", "2", 63)
    [kill] = build("s", feed.lines, {}).rounds[0].kills
    assert (kill.phase, kill.first) == ("after", True)


def test_kills_of_a_replayed_round_are_not_kept():
    feed = Feed()
    for at in (0, 100):
        start, live = feed.start(1, at), feed.live(1, at + 30)
        kill, win = feed.killed("1", "2", at + 40), feed.won(1, RED, at + 60)
        if at == 0:
            feed.undo("team-won-round", RED, "round-1", win, 70), feed.undo("player-killed-player", "1", "2", kill, 71)
            feed.undo("round-ended-freezetime", "round-1", "freezetime-1", live, 72), feed.undo("game-started-round", "g1", "round-1", start, 73)
    match = build("s", feed.lines, {})
    assert [len(r.kills) for r in match.rounds] == [1]


@pytest.fixture
def season():
    """Cloud9 beats Blue on Haven, then Blue wins the rematch. Cloud9 attacks in rounds 1 and 3 of the first match."""
    s = Season()
    s.match("m1", 1, C9, SKY, [("haven", won(C9, SKY)), ("lotus", won(C9, SKY))])
    s.match("m2", 2, SKY, C9, [("haven", won(SKY, C9))])
    kill(s, "m1-1", 1, 10, C9), kill(s, "m1-1", 1, 20, SKY, first=False), kill(s, "m1-1", 1, 30, C9, first=False)
    kill(s, "m1-1", 2, 10, C9), kill(s, "m1-1", 3, 10, SKY), kill(s, "m1-2", 1, 10, C9), kill(s, "m2-1", 1, 5, SKY)
    s.add("other_deaths", "m1", "m1-1", 2, f"{C9}-1", C9, "self")
    return s


def kill(s, game, number, seconds, team, first=True, x=100.0):
    other = SKY if team == C9 else C9
    s.add("kills", game.split("-")[0], game, number, f"{game}-{number}-{seconds}", seconds, "live", f"{team}-1", team, f"{other}-1", other, "vandal", first, x, 0.0, -x, 0.0)


def test_the_player_table_counts_each_map_apart_and_lists_everyone(season):
    games = record.match(season.db, "m1")["games"]
    [mine], [theirs] = (games[0]["teams"][t]["players"] for t in (C9, SKY))
    assert (mine["kills"], mine["deaths"], mine["kd"], mine["first"]) == (3, 2, 1.5, 2)
    assert (theirs["kills"], theirs["deaths"], theirs["kd"], theirs["first"]) == (2, 3, 0.67, 1)
    assert games[0]["not_counted"] == {"self": 1, "team": 0} and games[1]["not_counted"] == {"self": 0, "team": 0}
    lotus = games[1]["teams"][C9]["players"][0]
    assert (lotus["kills"], lotus["deaths"], lotus["kd"]) == (1, 0, None)  # nobody died, so there is no ratio to show


def test_the_heat_map_covers_one_map_of_a_match_or_every_match(season):
    one, every = kills.heat(season.db, C9, "haven", "m1"), kills.heat(season.db, C9, "haven")
    assert (one["rounds"], one["maps"], one["total"]) == (3, 1, {"kills": 3, "deaths": 2, "first": 2, "kd": 1.5})
    assert (every["rounds"], every["maps"], every["total"]) == (6, 2, {"kills": 3, "deaths": 3, "first": 2, "kd": 1.0})
    assert one["numbers"] == [1, 2, 3] and every["numbers"] == []


@pytest.mark.parametrize(("choice", "rounds", "counts"), [
    ({"side": "attack"}, 2, (2, 2)), ({"side": "defense"}, 1, (1, 0)), ({"rounds": "won"}, 2, (3, 1)), ({"rounds": "lost"}, 1, (0, 1)),
    ({"rounds": "pistol"}, 2, (3, 1)), ({"rounds": "2"}, 1, (1, 0)), ({"side": "attack", "rounds": "lost"}, 1, (0, 1)), ({"who": f"{C9}-1"}, 3, (3, 2)), ({"who": "x"}, 0, (0, 0))])
def test_each_choice_narrows_the_rounds_first(season, choice, rounds, counts):
    found = kills.heat(season.db, C9, "haven", "m1", **choice)
    assert (found["rounds"], (found["total"]["kills"], found["total"]["deaths"])) == (rounds, counts)
    assert len(found["events"]) == sum(counts)


def test_a_kill_sits_at_the_killer_and_a_death_at_the_victim(season):
    found = kills.heat(season.db, C9, "haven", "m1")
    assert {(e["kind"], tuple(e["from"]), tuple(e["to"])) for e in found["events"]} == {("kill", (100, 0), (-100, 0)), ("death", (100, 0), (-100, 0))}
    places = kills.busiest(found["events"], lambda x, y: "right" if x > 0 else "left")
    assert places == {"kills": [{"place": "right", "n": 3}], "deaths": [{"place": "left", "n": 2}], "first": [{"place": "right", "n": 2}]}


def test_the_second_pistol_round_is_the_first_after_the_switch_whatever_its_number():
    s = Season()
    s.match("m", 1, C9, SKY, [("haven", [(C9, C9)] * 3 + [(SKY, SKY)] * 3 + [(C9, C9)])])  # sides switch after 3, then again in overtime
    for table in ("rounds", "round_teams", "round_players"):  # round 4 had no winner, so its number was skipped
        s.db.execute(f"UPDATE {table} SET round = round + 1 WHERE round > 3")
    assert kills.pistols(s.db) == {("m-1", 1), ("m-1", 5)}
    assert kills.rounds_for(s.db, C9, "haven", rounds="pistol") == [("m-1", 1), ("m-1", 5)]
    chart = economy.timeline(s.db, "m", "haven", C9, "operator", Filters())["rounds"]
    assert [r["round"] for r in chart if r["ours"]["level"] == "Pistol round"] == [1, 5]


def test_a_player_is_counted_only_in_rounds_they_played(season):
    season.db.execute("DELETE FROM round_players WHERE game_id = 'm1-1' AND round = 2 AND team_id = ?", [C9])  # someone else played it
    season.add("round_players", "m1", "m1-1", 2, C9, "sub", "sub", "sage", [])
    season.db.execute("UPDATE kills SET killer_id = 'sub' WHERE game_id = 'm1-1' AND round = 2")
    star, sub = (kills.heat(season.db, C9, "haven", "m1", who=w) for w in (f"{C9}-1", "sub"))
    assert [(x["rounds"], x["total"]["kills"]) for x in (star, sub)] == [(2, 2), (1, 1)]


def test_the_heat_of_some_rounds_follows_the_team_named_for_each(season):
    mine = [(game, number, C9) for game, number in kills.rounds_for(season.db, C9, "haven", "m1")]
    found, page = kills.spots([season.db], mine, lambda x, y: "right" if x > 0 else "left"), kills.heat(season.db, C9, "haven", "m1")
    assert (found["rounds"], *(found[k]["n"] for k in ("kills", "deaths", "first"))) == (page["rounds"], *(page["total"][k] for k in ("kills", "deaths", "first")))
    assert set(found["kills"]["spots"]) == {(100, 0)} and set(found["deaths"]["spots"]) == {(-100, 0)}
    assert found["deaths"]["places"] == [{"place": "left", "n": 2}]
    # In rounds taken from many teams, each round has its own team to follow.
    mixed = kills.spots([season.db], [("m1-1", 1, SKY), ("m1-1", 2, C9)])
    assert (mixed["kills"]["n"], mixed["deaths"]["n"], mixed["first"]["n"], mixed["kills"]["places"]) == (2, 2, 1, [])


def test_the_heat_of_some_rounds_can_follow_one_player_or_agent_and_keeps_kills_with_no_place(season):
    season.db.execute("UPDATE kills SET kx = NULL, ky = NULL WHERE game_id = 'm1-1' AND round = 2")
    mine = [(game, number, C9) for game, number in kills.rounds_for(season.db, C9, "haven", "m1")]
    found = kills.spots([season.db], mine, who=f"{C9}-1")
    assert (found["kills"]["n"], len(found["kills"]["spots"]), found["deaths"]["n"]) == (3, 2, 2)
    for nobody in ({"who": "x"}, {"agent": "x"}):
        assert kills.spots([season.db], mine, **nobody)["kills"] == {"n": 0, "spots": [], "places": []}
    assert kills.spots([season.db], [])["rounds"] == 0


@pytest.mark.parametrize("choice", [{"rounds": "best"}, {"side": "left"}])
def test_an_unknown_choice_is_refused_not_ignored(season, choice):
    with pytest.raises(ValueError):
        kills.heat(season.db, C9, "haven", **choice)
