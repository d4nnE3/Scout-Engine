"""How teams play one agent, on a small made-up league whose plans were worked out by hand. No real match data."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from c9hack import server
from c9hack.analysis import agents
from tests.test_tells import IN_1, IN_2, THEM, THIRD, US, ZONES, League

NOWHERE = (29_000, 29_000)  # a square in no zone
SCREEN, CLOUD, BITE = "toxic-screen", "poison-cloud", "snake-bite"


class Rounds(League):
    def play(self, series, team, rounds, agent="viper", side="defender", map_name="testmap"):
        """Each round is a dict: `start`, `casts` as (ability, seconds, place), `later` as {part: [places]}, `ended` and `won`."""
        at = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=len(series))
        self.add("matches", series, "e", "s", at, series, True, "f")
        self.add("games", series, series, 1, map_name, "1", at, 0, 0, 3000, 3000)
        for number, r in enumerate(rounds, 1):
            key, player = (series, series, number), f"{team}-{agent}"
            self.add("rounds", *key, team if r.get("won") else "x", "x", False, None, None, r.get("ended", 60.0))
            self.add("round_teams", *key, team, side, 25000, 0, 0)
            self.add("round_players", *key, team, player, player, agent, [])
            for part, places in {"setup": [r.get("start", IN_1)], **r.get("later", {})}.items():
                for x, y in places:
                    self.add("seen", *key, player, part, x // 150, y // 150)
            for ability, seconds, (x, y) in r.get("casts", ()):
                self.n += 1
                self.add("casts", *key, f"c{self.n}", team, side, player, agent, ability, seconds, "setup" if seconds < 0 else "live", x, y, "grid")
        return self

    def found(self, agent="viper", us=(US,)):
        return agents.plans(self.ready(), "defender", "testmap", agent, us)


def test_a_plan_counts_its_start_its_steps_and_where_the_agent_goes():
    wall = (SCREEN, -10, IN_2)
    league = Rounds().play("a", US, [{"casts": [wall, (BITE, 45, IN_1)], "later": {"20-40s": [IN_1], "40s+": [IN_2, IN_1]}, "won": True}] * 4)
    league.play("bb", THEM, [{"casts": [wall]}] * 3 + [{"casts": [(BITE, 50, IN_1), (BITE, 51, IN_1)], "ended": 55.0, "later": {"40s+": [IN_2]}}] + [{"ended": 15.0}] * 2)
    league.play("ccc", THIRD, [{"start": IN_2}] * 4)
    found = league.found()
    assert (found["rounds"], found["teams"], found["won"], found["us"]) == (14, 3, 4, 4)
    [plan] = found["plans"]  # four rounds from zone 2 are too few
    assert (plan["zone"], plan["rounds"], plan["teams"], plan["won"], plan["us"]) == (1, 10, 2, 4, 4)
    assert plan["steps"] == [
        {"part": 0, "id": SCREEN, "ability": "Toxic screen", "rounds": 7, "of": 10, "zone": 2, "from": 7},
        {"part": 3, "id": BITE, "ability": "Snake bite", "rounds": 5, "of": 8, "zone": 1, "from": 5}]  # two rounds were over by 40 s
    assert plan["later"] == [{"part": 3, "zone": 2, "rounds": 5, "of": 5}]  # seen in zone 1 at 20 to 40 s by one team only
    assert len(plan["casts"]) == 13 and {(c[2], c[4]) for c in plan["casts"]} == {(0, 0), (3, 1)}


def test_plans_come_in_order_of_rounds_then_teams_then_zone():
    def order(one, two):
        league = Rounds()
        for i, (team, a, b) in enumerate(zip((US, THEM, THIRD), one, two, strict=True), 1):
            league.play("m" * i, team, [{"start": IN_1}] * a + [{"start": IN_2, "won": True}] * b)
        return [p["zone"] for p in league.found()["plans"]]

    assert order((3, 3, 0), (3, 4, 0)) == [2, 1]
    assert order((3, 3, 0), (2, 2, 2)) == [2, 1]  # as many rounds, from more teams
    assert order((3, 3, 0), (3, 3, 0)) == [1, 2]
    assert order((9, 9, 0), (6, 6, 6)) == [2, 1]
    assert order((9, 8, 0), (5, 5, 5)) == [1, 2]  # winning more does not move a plan up
    assert order((5, 0, 0), (4, 1, 0)) == [2]  # five rounds from one team are not a plan


def test_a_start_in_no_zone_stays_in_the_total():
    league = Rounds().play("a", US, [{}] * 5 + [{"start": NOWHERE}] * 3).play("bb", THEM, [{}] * 5)
    found = league.found()
    assert (found["rounds"], [p["rounds"] for p in found["plans"]]) == (13, [10])


@pytest.mark.parametrize(("ours", "theirs", "rest", "listed"), [(3, 2, 20, True), (3, 2, 21, False), (2, 2, 6, False), (5, 0, 6, False)])
def test_a_step_needs_five_rounds_two_teams_and_a_fifth(ours, theirs, rest, listed):
    cast = {"casts": [(CLOUD, 5, NOWHERE)]}
    league = Rounds().play("a", US, [cast] * ours + [{}] * (rest - 1)).play("bb", THEM, [cast] * theirs + [{}])
    [plan] = league.found()["plans"]
    assert bool(plan["steps"]) == listed
    assert not listed or (plan["steps"][0]["zone"], plan["steps"][0]["from"]) == (0, 0)  # cast off the floor: no place to name


def test_only_two_abilities_are_shown_for_one_part():
    casts = {"casts": [(SCREEN, -9, IN_1), (CLOUD, -8, IN_1), (BITE, -7, IN_1)]}
    league = Rounds().play("a", US, [casts] * 5).play("bb", THEM, [casts] * 5 + [{"casts": [(SCREEN, -9, IN_1)]}])
    [plan] = league.found()["plans"]
    assert [(s["id"], s["rounds"]) for s in plan["steps"]] == [(SCREEN, 11), (CLOUD, 10)]
    assert len(plan["casts"]) == 21


def test_an_agent_needs_twenty_rounds_from_two_teams_for_a_page():
    league = Rounds().play("a", US, [{}] * 10).play("bb", THEM, [{}] * 10)
    league.play("ccc", US, [{}] * 30, agent="sova").play("dddd", US, [{}] * 10, agent="omen").play("eeeee", THEM, [{}] * 9, agent="omen")
    league.play("ffffff", THIRD, [{}] * 40, side="attacker").play("ggggggg", THIRD, [{}] * 40, map_name="other")
    listed, every = agents.playable(league.ready(), "defender", "testmap")
    assert listed == [{"id": "viper", "name": "Viper", "rounds": 20}]
    assert every == {"viper": {"rounds": 20, "teams": 2}, "sova": {"rounds": 30, "teams": 1}, "omen": {"rounds": 19, "teams": 2}}


def test_the_answer_names_no_player():
    league = Rounds().play("a", US, [{"casts": [(SCREEN, -9, IN_1)]}] * 9).play("bb", THEM, [{}] * 9)
    assert "-viper" not in json.dumps(league.found())


@pytest.fixture
def ask(tmp_path, monkeypatch):
    """The page's own question, without a team in it."""
    made = Rounds().play("a", US, [{}] * 15).play("bb", THEM, [{}] * 15)
    made.play("ccc", US, [{}] * 15, agent="omen").play("dddd", THEM, [{}] * 16, agent="omen").play("eeeee", US, [{}] * 7, agent="jett")
    db, out = made.ready(), server.Answers(tmp_path)
    out.zones = ZONES
    monkeypatch.setattr(out, "ready", lambda: db)
    return lambda **asked: out.agents({"map": "testmap", "side": "defense", **asked})


def test_the_page_opens_on_the_most_played_agent(ask):
    assert [a["id"] for a in ask()["agents"]] == ["omen", "viper"]
    assert (ask()["hero"], ask()["rounds"], len(ask()["plans"])) == ({"id": "omen", "name": "Omen"}, 31, 1)
    assert (ask(hero="viper")["hero"]["id"], ask(hero="viper")["rounds"]) == ("viper", 30)


def test_an_agent_without_enough_rounds_is_explained_and_a_made_up_one_is_not_repeated(ask):
    few, made_up = ask(hero="jett"), ask(hero="<b>nobody")
    assert (few["hero"]["name"], few["rounds"], few["teams"], few["plans"], len(few["agents"])) == ("Jett", 7, 1, [], 2)
    assert "nobody" not in json.dumps(made_up) and (made_up["hero"]["id"], made_up["rounds"], made_up["plans"]) == ("", 0, [])


def test_a_side_nobody_played_has_no_agents_and_an_unknown_map_is_explained(ask):
    empty = ask(side="attack")
    assert (empty["agents"], empty["hero"]["id"], empty["plans"]) == ([], "", [])
    for wrong in ({"map": "nowhere"}, {"side": "x"}):
        with pytest.raises(server.Problem):
            ask(**wrong)
