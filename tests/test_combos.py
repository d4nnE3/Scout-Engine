"""Two abilities cast close together, on a small made-up league. No real match data."""

from datetime import UTC, datetime, timedelta

import pytest

from c9hack.analysis.combos import combos
from c9hack.analysis.filters import Filters
from tests.test_tells import IN_1, IN_2, THEM, THIRD, US, League

SMOKE, BITE = ("omen", "dark-cover"), ("viper", "snake-bite")
CLOSE = [(*SMOKE, 10.0, IN_1), (*BITE, 12.0, IN_2)]
APART = [(*SMOKE, 10.0, IN_1), (*BITE, 30.0, IN_2)]


class Pairs(League):
    def play(self, series, day, team, rounds, agents=("omen", "viper"), patch="1"):
        """`rounds` lists each round's casts: (agent, ability, seconds, place). Each agent has one player."""
        at = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=day)
        self.add("matches", series, "e", "s", at, series, True, "f")
        self.add("games", series, series, 1, "testmap", patch, at, 0, 0, 3000, 3000)
        for number, casts in enumerate(rounds, 1):
            key = series, series, number
            self.add("rounds", *key, team, "x", False, None, None, 60.0)
            self.add("round_teams", *key, team, "defender", 25000, 0, 0)
            for agent in agents:
                self.add("round_players", *key, team, f"{team}-{agent}", agent, agent, [])
            for agent, ability, seconds, (x, y) in casts:
                self.n += 1
                self.add("casts", *key, f"c{self.n}", team, "defender", f"{team}-{agent}", agent, ability, seconds, "setup" if seconds < 0 else "live", x, y, "grid")
        return self

    def found(self, f=None, others=APART):
        self.play("o1", 0, THEM, [others] * 12).play("o2", 0, THIRD, [others] * 12)
        return combos(self.ready(), US, "defender", "testmap", f or Filters())


def test_a_pair_is_counted_out_of_rounds_with_both_agents():
    league = Pairs().play("a", 1, US, [CLOSE] * 6 + [APART] * 2).play("b", 2, US, [CLOSE]).play("c", 3, US, [CLOSE[:1]] * 4, agents=("omen",))
    [pair] = league.found()
    assert pair["abilities"] == [{"ability": "Dark cover", "agent": "Omen"}, {"ability": "Snake bite", "agent": "Viper"}]
    assert (pair["rounds"], pair["of"], pair["matches"], pair["of_matches"], pair["others"]) == (7, 9, 2, 2, {"rounds": 0, "of": 24})
    assert len(pair["casts"]) == 14 and len(pair["links"]) == 7
    assert [pair["casts"][i][:3] + pair["casts"][i][4:] for i in pair["links"][0]] == [[*IN_1, 1, 0], [*IN_2, 1, 1]]


@pytest.mark.parametrize(("first", "second", "counts"), [
    (10.0, 13.0, True), (13.0, 10.0, True), (10.1, 13.1, True), (10.0, 13.01, False), (-1.0, 1.0, False), (-3.0, -2.0, False), (0.0, 0.0, True)])
def test_three_seconds_after_the_round_starts(first, second, counts):
    casts = [(*SMOKE, first, IN_1), (*BITE, second, IN_2)]
    assert bool(Pairs().play("a", 1, US, [casts] * 8).found()) == counts


def test_two_abilities_of_one_agent_are_not_a_pair():
    casts = [("omen", "dark-cover", 10.0, IN_1), ("omen", "paranoia", 11.0, IN_1)]
    assert Pairs().play("a", 1, US, [casts] * 8).found() == []


def test_a_cast_near_two_others_is_drawn_once_and_the_round_counts_once():
    casts = [*CLOSE, (*SMOKE, 11.0, IN_2)]
    [pair] = Pairs().play("a", 1, US, [casts] * 5).found()
    assert (pair["rounds"], len(pair["casts"]), len(pair["links"])) == (5, 15, 10)


def test_only_what_stands_out_is_listed():
    assert Pairs().play("a", 1, US, [CLOSE] * 4).found() == []  # too few rounds
    assert Pairs().play("a", 1, US, [CLOSE] * 8).found(others=CLOSE) == []  # everyone does it
    few = Pairs().play("a", 1, US, [CLOSE] * 8).play("o1", 0, THEM, [APART] * 30)
    assert combos(few.ready(), US, "defender", "testmap", Filters()) == []  # only one other team to compare with


def test_filters_narrow_this_team_and_only_the_patch_narrows_the_others():
    def league():
        return Pairs().play("a", 1, US, [CLOSE] * 6, patch="2").play("b", 2, US, [APART] * 4)

    counts = {name: [(p["rounds"], p["of"], p["others"]["of"]) for p in league().found(f)] for name, f in {
        "all": Filters(), "old patch": Filters(patch="1"), "new patch": Filters(patch="2"), "player": Filters(player=f"{US}-omen"), "agent": Filters(agent="viper"),
        "ability": Filters(ability="snake-bite"), "other ability": Filters(ability="paranoia"), "stranger": Filters(player="nobody")}.items()}
    assert counts == {"all": [(6, 10, 24)], "old patch": [], "new patch": [], "player": [(6, 10, 24)], "agent": [(6, 10, 24)], "ability": [(6, 10, 24)], "other ability": [], "stranger": []}


def test_a_player_counts_only_on_one_of_the_two_agents():
    league = Pairs().play("a", 1, US, [CLOSE] * 6).play("b", 2, US, [APART] * 5)
    league.db.execute("UPDATE round_players SET player_id = 'sub' WHERE series_id = 'b' AND agent = 'omen'")
    league.db.execute("UPDATE casts SET player_id = 'sub' WHERE series_id = 'b' AND agent = 'omen'")
    [pair] = league.found(Filters(player=f"{US}-omen"))
    assert (pair["rounds"], pair["of"]) == (6, 6)
