"""Counting rules for tells, on a small made-up league. No real match data."""

from datetime import UTC, datetime, timedelta

import duckdb
import pytest

from c9hack.analysis import tells
from c9hack.analysis.league import league as league_check
from c9hack.analysis.league import to_markdown
from c9hack.analysis.wording import evidence, notes, subject
from c9hack.pipeline.store import TABLES

ZONES = {"testmap": {(0, 0): 1, (10, 0): 2}, "other": {(0, 0): 1}}
IN_1, IN_2 = (10, 10), (1510, 10)
US, THEM, THIRD = "us", "them", "third"


class League:
    """Adds matches to an empty database. Each round lists what one team did on defense."""

    def __init__(self):
        self.db, self.n = duckdb.connect(), 0
        self.db.execute("SET TimeZone = 'UTC'")  # as open_store does, so dates do not depend on the computer
        for name, columns in TABLES.items():
            self.db.execute(f"CREATE TABLE {name} ({columns})")

    def add(self, table, *row):
        self.db.execute(f"INSERT INTO {table} VALUES ({', '.join('?' * len(row))})", row)

    def match(self, series, day, team, rounds, map_name="testmap", agent="cypher", side="defender", player=None,
              items=(), loadout=25000):
        """`rounds` is a list of cast lists. A cast is (ability, seconds, place)."""
        at = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=day)
        player = player or f"{team}-1"
        self.add("matches", series, "e", "s", at, series, True, "f")
        self.add("games", series, series, 1, map_name, "1", at, 0, 0, 3000, 3000)
        for number, casts in enumerate(rounds, 1):
            key = series, series, number
            self.add("rounds", *key, team, "x", False, None, None, 60.0)
            self.add("round_teams", *key, team, side, loadout, 0, 0)
            self.add("round_players", *key, team, player, player, agent, list(items))
            for ability, seconds, (x, y) in casts:
                self.n += 1
                self.add("casts", *key, f"c{self.n}", team, side, player, agent, ability, seconds,
                         "setup" if seconds < 0 else "live", x, y, "grid")
        return self

    def ready(self):
        tells.prepare(self.db, ZONES)
        return self.db


WIRE = [("trapwire", -10, IN_1)]


def others(league, rounds=15, casts=()):
    """Two other teams that do nothing unusual, early on."""
    return league.match("o1", 0, THEM, [list(casts)] * rounds).match("o2", 0, THIRD, [list(casts)] * rounds)


def find(league, side="defender", map_name="testmap", check=None):
    db = league.ready()
    return tells.find(db, tells.split(db, US, side, map_name, check))


def only(found, action="trapwire", window="setup"):
    [tell] = [t for t in found if (t.habit.action, t.habit.window) == (action, window)]
    return tell


def test_wilson_low_end():
    assert round(tells.wilson_low(14, 19), 3) == 0.512
    assert round(tells.wilson_low(5, 5), 3) == 0.566
    assert tells.wilson_low(40, 45) > tells.wilson_low(5, 5)


@pytest.mark.parametrize(
    ("counts", "label"),
    [
        ((8, 9, 0, 20, 10, 10), "thin evidence"),
        ((8, 10, 0, 20, 9, 9), "not tested yet"),
        ((10, 10, 0, 20, 7, 10), "held up"),  # exactly 70% of the earlier rate
        ((10, 10, 0, 20, 6, 10), "faded"),
        ((10, 10, 14, 20, 7, 10), "faded"),  # equal to the baseline is not above it
        ((10, 10, 13, 20, 7, 10), "held up"),
        ((9, 30, 0, 20, 21, 100), "held up"),  # 0.21 is exactly 70% of 0.3
    ],
)
def test_verdicts(counts, label):
    assert tells.verdict(*counts) == label


def test_many_casts_in_a_round_count_once_and_side_and_map_are_respected():
    league = others(League()).match("a", 1, US, [WIRE * 5] * 8 + [[]] * 2).match("z", 9, US, [WIRE] * 10)
    league.match("a2", 2, US, [WIRE] * 9, side="attacker").match("a3", 3, US, [WIRE] * 9, map_name="other")
    tell = only(find(league))
    assert (tell.rounds, tell.eligible, tell.matches) == (8, 10, 1)
    assert (tell.base_rounds, tell.base_eligible, tell.base_teams) == (0, 30, 2)
    assert (tell.late_rounds, tell.late_eligible, tell.verdict) == (10, 10, "held up")


def test_only_rounds_with_the_agent_are_eligible():
    league = others(League()).match("a", 1, US, [WIRE] * 8).match("b", 2, US, [[]] * 12, agent="sage")
    tell = only(find(league.match("z", 9, US, [WIRE] * 10)))
    assert (tell.rounds, tell.eligible) == (8, 8)


def test_what_everyone_does_is_not_a_tell():
    league = others(League(), casts=WIRE).match("a", 1, US, [WIRE] * 10).match("z", 9, US, [WIRE] * 10)
    assert find(league) == []


def test_no_fair_comparison_means_no_tell():
    league = League().match("o1", 0, THEM, [[]] * 30).match("a", 1, US, [WIRE] * 10).match("z", 9, US, [WIRE] * 10)
    assert find(league) == []


def test_later_matches_never_change_what_is_found():
    def base():
        return others(League()).match("a", 1, US, [WIRE] * 8 + [[]] * 2)

    def seen(tell):
        return tell.habit, tell.rounds, tell.eligible, tell.matches, tell.base_rounds, tell.base_eligible, tell.score

    kept = find(base().match("z", 9, US, [WIRE] * 10))
    stopped = find(base().match("z", 9, US, [[("trapwire", 50, IN_2)]] * 10).match("o3", 9, THEM, [WIRE] * 30)
                   .match("o4", 12, THIRD, [WIRE] * 30))
    assert [seen(t) for t in kept] == [seen(t) for t in stopped]
    assert [t.verdict for t in kept] == ["held up"] and [t.verdict for t in stopped] == ["faded"]


def test_a_chosen_match_ignores_everything_after_it():
    """Asking about match b: a habit that starts after b must not appear, and one before b keeps its counts."""
    late_habit = [("cyber-cage", -10, IN_1)]
    before = others(League()).match("a", 1, US, [WIRE] * 8 + [[]] * 2).match("b", 5, US, [WIRE] * 10)
    after = others(League()).match("a", 1, US, [WIRE] * 8 + [[]] * 2).match("b", 5, US, [WIRE] * 10)
    after.match("c", 7, US, [late_habit] * 20).match("o9", 7, THEM, [WIRE] * 40)
    assert find(before, check="b") == find(after, check="b") != []


def test_prep_does_not_use_later_matches_to_decide_who_plays_what():
    """us-1 first plays cypher on this map in the match we check, so it was not known before."""
    league = others(League()).match("a", 1, US, [[]] * 10, agent="sage").match("b", 2, US, [WIRE] * 10, map_name="other")
    league.match("o5", 0, THEM, [[]] * 15, agent="sage").match("o6", 0, THIRD, [[]] * 15, agent="sage")
    db = league.match("y", 8, US, [WIRE] * 10).match("z", 9, US, [WIRE] * 10).ready()
    assert "player" in {t.habit.kind for t in tells.find(db, tells.split(db, US, "defender", None, "y"))}
    assert "player" not in {t.habit.kind for t in tells.prep(db, US, "defender", "testmap", "y")}


def test_newest_matches_are_added_until_there_are_ten_rounds():
    db = (League().match("a", 1, US, [[]] * 12).match("b", 2, US, [[]] * 6).match("c", 3, US, [[]] * 5)).ready()
    assert tells.split(db, US, "defender", "testmap").late == ("c", "b")
    assert tells.split(db, US, "defender", "testmap", check="b").late == ("b",)
    assert tells.split(db, US, "attacker", "testmap") is None


def test_places_and_time_windows_are_separate_habits():
    casts = [("trapwire", -10, IN_1), ("trapwire", 0, IN_2), ("trapwire", 19.9, IN_2), ("trapwire", 20, IN_2),
             ("trapwire", 40, IN_1)]
    league = others(League()).match("a", 1, US, [casts] * 8).match("z", 9, US, [[]] * 10)
    assert {(t.habit.zone, t.habit.window, t.rounds) for t in find(league)} == {
        (1, "setup", 8), (2, "0-20s", 8), (2, "20-40s", 8), (1, "40s+", 8)}


def test_player_habits_pool_maps_and_agent_picks_are_not_team_habits():
    league = others(League()).match("a", 1, US, [WIRE] * 4).match("b", 2, US, [WIRE] * 4, map_name="other")
    league.match("c", 3, US, [[]] * 5, player="us-2").match("z", 9, US, [WIRE] * 10)
    found = {t.habit.kind: t for t in find(league, map_name=None)}
    assert set(found) == {"player"}  # "any placed utility" would only say that Cypher was picked
    player = found["player"]
    assert (player.habit.who, player.rounds, player.eligible) == ("us-1", 8, 8)


def test_operator_possession_is_compared_at_the_same_loadout():
    league = others(League()).match("a", 1, US, [[]] * 8, items=["operator"]).match("b", 2, US, [[]] * 6, loadout=3000)
    found = find(league.match("z", 9, US, [[]] * 10), map_name=None)
    [team] = [t for t in found if t.habit.kind == "team"]
    assert (team.habit.action, team.habit.needs, team.rounds, team.eligible) == ("operator", "over 20k", 8, 8)


def test_operator_habit_counts_only_rounds_where_the_holder_was_seen_in_that_window():
    league = others(League()).match("a", 1, US, [[]] * 10, items=["operator"]).match("z", 9, US, [[]] * 10)
    for sid, team in (("a", US), ("o1", THEM), ("o2", THIRD)):
        for n in range(1, 11 if team == US else 13):
            league.add("holds", sid, sid, n, team, f"{team}-1", "operator", 30, "died")
            place, second = (IN_1 if team == US else IN_2), (5 if n <= 8 or team != US else 25)
            league.add("hold_positions", sid, sid, n, f"{team}-1", "operator", second, *place)
    tell = only(find(league), "operator", "0-20s")
    assert (tell.habit.zone, tell.rounds, tell.eligible, tell.base_rounds, tell.base_eligible) == (1, 8, 8, 0, 24)


def test_a_list_shows_each_ability_once_strongest_first():
    casts = [("trapwire", -10, IN_1), ("trapwire", 25, IN_2), ("spycam", 5, IN_1)]
    league = others(League()).match("a", 1, US, [casts] * 8 + [casts[:1]] * 4).match("z", 9, US, [[]] * 10)
    shown = tells.best(find(league))
    assert [(t.habit.action, t.habit.window, t.rounds) for t in shown] == [("trapwire", "setup", 12), ("spycam", "0-20s", 8)]


def test_rounds_behind_a_count():
    league = others(League()).match("a", 1, US, [WIRE, [], WIRE, WIRE, WIRE, WIRE]).match("z", 9, US, [[], WIRE] * 5)
    db = league.ready()
    tell = only(tells.find(db, tells.split(db, US, "defender", "testmap")))
    assert [r[2] for r in tells.rounds_of(db, tell, "early")] == [1, 3, 4, 5, 6]
    assert [r[2] for r in tells.rounds_of(db, tell, "late")] == [2, 4, 6, 8, 10]


def test_a_check_match_the_team_did_not_play_gives_nothing():
    db = League().match("a", 1, US, [[]] * 12).ready()
    assert tells.split(db, US, "defender", "testmap", check="") is None
    assert tells.split(db, US, "defender", "testmap", check="nope") is None


def test_prep_leaves_out_an_agent_the_player_does_not_use_on_this_map():
    league = others(League()).match("a", 1, US, [[]] * 10, agent="sage").match("z", 9, US, [[]] * 10, agent="sage")
    league.match("o5", 0, THEM, [[]] * 15, agent="sage").match("o6", 0, THIRD, [[]] * 15, agent="sage")
    league.match("b", 2, US, [WIRE] * 10, map_name="other")
    db = league.ready()
    pooled = tells.find(db, tells.split(db, US, "defender", None))
    assert "player" in {t.habit.kind for t in pooled}
    assert "player" not in {t.habit.kind for t in tells.prep(db, US, "defender", "testmap")}


def test_league_counts_and_the_comparison_with_other_teams():
    """Us: trapwire every round, before and after. The other two teams never do it, so they never pass."""
    league = others(League()).match("a", 1, US, [WIRE] * 10).match("z", 9, US, [WIRE] * 10)
    league.match("o3", 9, THEM, [[]] * 10).match("o4", 10, THIRD, [[]] * 9)
    records = league_check(league.ready())
    assert {kind: dict(r.all) for kind, r in records.items()} == {
        k: {"held up": 1} for k in ("map", "player", "The lists a coach sees")}
    assert dict(records["map"].others) == {"faded": 1}  # THIRD has 9 later rounds: too few to compare
    assert "| Map | 1 | 1/1 (100%) | 0/1 (0%) | 0 | 0 | 0 |" in to_markdown(records)
    assert "| **All** | 2 | 2/2 (100%) |" in to_markdown(records)  # the coach's list is not counted twice


def test_words_carry_counts_dates_and_warnings():
    league = others(League()).match("a", 1, US, [WIRE] * 5 + [[]] * 15)
    db = league.match("z", 9, US, [WIRE] * 2 + [[]] * 8, player="us-2").ready()
    left = "whoever did this was not in the team's newest match (Jan 10)"
    [tell] = tells.find(db, tells.split(db, US, "defender", "testmap"))
    assert subject(db, tell) == "Cypher Trapwire cast from zone 1 before the round starts"
    assert evidence(tell) == "5/20 rounds in 1 earlier match; other teams 0/30; in the Jan 10 match 2/10"
    assert notes(db, tell) == ["patch 1", "only 2 newer rounds, so this could be chance", "seen in one match only", left]
    [player] = tells.find(db, tells.split(db, US, "defender", None))
    assert left in notes(db, player)


def test_a_chosen_match_is_not_called_since():
    league = others(League()).match("a", 1, US, [WIRE] * 10).match("b", 5, US, [WIRE] * 10)
    db = league.match("z", 9, US, [[]] * 10).ready()
    [tell] = tells.find(db, tells.split(db, US, "defender", "testmap", check="b"))
    assert evidence(tell).endswith("; in the Jan 06 match 10/10")


def test_several_later_matches_say_how_many():
    league = others(League()).match("a", 1, US, [WIRE] * 10).match("y", 8, US, [WIRE] * 6).match("z", 9, US, [WIRE] * 6)
    assert evidence(only(find(league))).endswith("; in 2 matches since Jan 09 12/12")


def test_a_map_habit_warns_when_only_a_departed_player_did_it():
    """The newest match can be on another map. A player who only shared the agent does not count as doing it."""
    league = others(League()).match("a", 1, US, [WIRE] * 10).match("b", 2, US, [[]] * 5, player="us-2")
    league.match("y", 8, US, [WIRE] * 10).match("z", 9, US, [[]] * 10, map_name="other", player="us-2")
    db = league.ready()
    [tell] = tells.find(db, tells.split(db, US, "defender", "testmap"))
    assert "whoever did this was not in the team's newest match (Jan 10)" in notes(db, tell)


def test_notes_on_common_and_rare_habits():
    usual = others(League(), rounds=20).match("o3", 0, THEM, [WIRE] * 160)
    db = usual.match("a", 1, US, [WIRE] * 60).match("z", 9, US, [WIRE] * 10).ready()
    assert "most teams do this too" in notes(db, tells.find(db, tells.split(db, US, "defender", "testmap"))[0])
    seldom = others(League(), rounds=50).match("a", 1, US, [WIRE] * 6 + [[]] * 40)
    db = seldom.match("z", 9, US, [WIRE] * 10).ready()
    assert "does not happen often" in notes(db, tells.find(db, tells.split(db, US, "defender", "testmap"))[0])
