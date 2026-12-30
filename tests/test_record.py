"""Results, opponents and one match, on a small made-up league. No real match data."""

from datetime import UTC, datetime, timedelta

import duckdb
import pytest

from c9hack.analysis import economy, record
from c9hack.analysis.filters import Filters
from c9hack.pipeline.store import TABLES

C9, RED, BLUE = "3429", "red", "blue"
NAMES = {C9: "Cloud9 GC", RED: "Team Red", BLUE: "Blue GC"}


class Season:
    """Each map is (name, rounds), and each round is (winner, attacker)."""

    def __init__(self):
        self.db = duckdb.connect()
        self.db.execute("SET TimeZone = 'UTC'")
        for name, columns in TABLES.items():
            self.db.execute(f"CREATE TABLE {name} ({columns})")

    def add(self, table, *row):
        self.db.execute(f"INSERT INTO {table} VALUES ({', '.join('?' * len(row))})", row)

    def match(self, series, day, a, b, maps, names=NAMES, used=True, event="League NA - Split 1 2026"):
        at = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=day)
        self.add("matches", series, event, "Swiss", at, f"{names[a]} vs {names[b]}", used, "f")
        for number, (map_name, rounds) in enumerate(maps, 1):
            game = f"{series}-{number}"
            wins = {t: sum(w == t for w, _ in rounds) for t in (a, b)}
            self.add("games", series, game, number, map_name, "1", at, 0, 0, 1, 1)
            for t in (a, b):
                self.add("teams", series, game, t, names[t], wins[t], wins[t] == max(wins.values()))
            for n, (winner, attacker) in enumerate(rounds, 1):
                self.add("rounds", series, game, n, winner, "opponentEliminated", False, None, None, 60.0)
                for t in (a, b):
                    self.add("round_teams", series, game, n, t, "attacker" if t == attacker else "defender", 20000 if t == a else 4000, 0, 0)
                    self.add("round_players", series, game, n, t, f"{t}-1", f"{t} one", "jett", [])
        return self


def won(team, other, wins=2, losses=1):
    """The winner attacks first; sides switch after every round."""
    return [(team if n < wins else other, team if n % 2 == 0 else other) for n in range(wins + losses)]


@pytest.fixture
def season():
    s = Season()
    s.match("m1", 1, C9, RED, [("haven", won(C9, RED)), ("lotus", won(C9, RED))])
    s.match("m2", 2, BLUE, C9, [("haven", won(BLUE, C9)), ("lotus", won(C9, BLUE)), ("bind", won(BLUE, C9))])
    s.match("m3", 3, RED, BLUE, [("haven", won(RED, BLUE)), ("bind", won(RED, BLUE))], event="League NA - Split 2 2026")
    return s


def test_matches_maps_and_wins_are_counted_apart(season):
    found = record.opponent(season.db, C9)
    assert found["record"] == {"played": 2, "won": 1, "lost": 1, "maps_won": 3, "maps": 5}
    assert found["maps"] == [{"map": "lotus", "won": 2, "played": 2}, {"map": "haven", "won": 1, "played": 2}, {"map": "bind", "won": 0, "played": 1}]
    assert [m["id"] for m in found["matches"]] == ["m2", "m1"]  # newest first
    assert found["covers"] == {"events": "League NA 2026 (Split 1)", "from": "Jan 2, 2026", "to": "Jan 3, 2026"}


def test_sides_come_from_each_round(season):
    # In three maps Cloud9 won, it attacked rounds 1 and 3 and won 1 and 2. In two it lost, it attacked round 2 and won round 3.
    assert record.sides(season.db, C9) == {"attack": {"rounds": 3, "of": 8}, "defense": {"rounds": 5, "of": 7}}


def test_a_match_with_level_maps_is_neither_won_nor_lost():
    s = Season().match("m", 1, C9, RED, [("haven", won(C9, RED)), ("lotus", won(RED, C9))])
    assert record.results(s.db, C9)[0]["won"] is None
    assert record.tally(record.results(s.db, C9)) == {"played": 1, "won": 0, "lost": 0, "maps_won": 1, "maps": 2}


def test_teams_we_met_come_first_and_ours_is_not_an_opponent(season):
    season.match("m6", 9, RED, "far", [("haven", won(RED, "far"))], names={**NAMES, "far": "Faraway"})
    found = record.opponents(season.db)
    assert [t["id"] for t in found] == [BLUE, RED, "far"]  # newest meeting first, then never met
    assert found[1]["record"]["played"] == 3 and len(found[1]["met"]) == 1


def test_a_renamed_team_is_one_team(season):
    season.match("m7", 9, RED, BLUE, [("haven", won(RED, BLUE))], names={**NAMES, RED: "Crimson"})
    found = record.opponent(season.db, RED)
    assert (found["name"], found["was"], found["record"]["played"]) == ("Crimson", ["Team Red"], 3)


def test_a_match_we_could_not_use_is_listed_but_never_counted(season):
    season.match("bad", 5, RED, BLUE, [], used=False)
    season.add("skipped", "bad", None, "match", "GRID marked all 3 maps invalid")
    found = record.opponent(season.db, RED)
    assert found["record"]["played"] == 2
    assert found["left_out"] == [{"date": "Jan 6, 2026", "title": "Team Red vs Blue GC", "why": "GRID marked all 3 maps invalid"}]
    assert record.match(season.db, "bad") is None and record.opponent(season.db, "nobody") is None


def test_one_match_adds_up(season):
    found = record.match(season.db, "m2")
    assert {t["id"]: t["maps_won"] for t in found["teams"]} == {BLUE: 2, C9: 1}
    for game in found["games"]:
        for team, side in game["teams"].items():
            assert side["attack"]["rounds"] + side["defense"]["rounds"] == side["score"] == sum(r["winner"] == team for r in game["rounds"])
            assert side["attack"]["of"] + side["defense"]["of"] == len(game["rounds"])
            assert side["players"] == [{"id": f"{team}-1", "name": f"{team} one", "agent": "Jett", "kills": 0, "deaths": 0, "first": 0, "kd": None}]
    assert [r["attack"] for r in found["games"][0]["rounds"]] == [BLUE, C9, BLUE]


@pytest.mark.parametrize(("name", "short"), [
    ("Cloud9 GC", "C9"), ("FlyQuest Red", "FR"), ("Shopify Rebellion Gold", "SRG"), (":3", ":3"), ("100 Thieves GC", "100T"),
    ("Monarch-X GC", "MX"), ("Wadadaa", "WA"), ("GC", "GC"), ("???!", "??")])
def test_initials(name, short):
    assert record.initials(name) == short


def test_players_have_one_name_on_every_page(season):
    season.db.execute("UPDATE round_players SET player = 'newer' WHERE series_id = 'm3' AND player_id = 'blue-1'")
    assert record.match(season.db, "m2")["games"][0]["teams"][BLUE]["players"][0]["name"] == "newer"


def test_the_economy_marks_every_round_a_weapon_was_held(season):
    season.add("holds", "m2", "m2-1", 2, BLUE, "blue-1", "operator", 9.0, "died")
    season.add("holds", "m2", "m2-1", 3, C9, "3429-1", "operator", 9.0, "died")  # the other team's is not ours
    season.add("holds", "m2", "m2-1", 1, BLUE, "blue-1", "odin", 9.0, "died")
    found = economy.timeline(season.db, "m2", "haven", BLUE, "operator", Filters())
    assert [(r["round"], r["side"], r["won"], len(r["holders"])) for r in found["rounds"]] == [
        (1, "attack", True, 0), (2, "defense", True, 1), (3, "attack", False, 0)]
    assert found["rounds"][1]["holders"] == [{"id": "blue-1", "player": "blue one", "agent": "Jett", "chosen": True}]
    assert [[x["id"] for x in r["their_holders"]] for r in found["rounds"]] == [[], [], ["3429-1"]]  # so nobody says "nobody"
    assert found["brought"] == {"attack": {"full": {"rounds": 0, "of": 2}, "less": {"rounds": 0, "of": 0}},
                                "defense": {"full": {"rounds": 1, "of": 1}, "less": {"rounds": 0, "of": 0}}}
    assert (found["opponent"]["id"], found["opponent"]["initials"]) == (C9, "C9")
    # Round 2 is the first after the sides switch, so it is a pistol round whatever the loadouts. Round 3 is an ordinary one.
    assert found["rounds"][1]["ours"] == {"total": 20000, "each": 4000, "level": "Pistol round"}
    assert found["rounds"][1]["theirs"] == {"total": 4000, "each": 800, "level": "Pistol round"}
    assert found["rounds"][2]["ours"]["level"] == "Full buy"
    # A holder filter takes the mark away but still says who had it.
    for other in (Filters(player="x"), Filters(agent="sage")):
        filtered = economy.timeline(season.db, "m2", "haven", BLUE, "operator", other)
        assert [(x["id"], x["chosen"]) for x in filtered["rounds"][1]["holders"]] == [("blue-1", False)]
        assert filtered["brought"]["defense"]["full"] == {"rounds": 0, "of": 1}
    assert economy.timeline(season.db, "m2", "summit", BLUE, "operator", Filters()) is None


@pytest.mark.parametrize(("each", "pistol", "name"), [
    (3900, False, "Full buy"), (3899.8, False, "Half buy"), (2600, False, "Half buy"), (2599, False, "Eco"), (1500, False, "Eco"), (1499, False, "Save"),
    (850, True, "Pistol round"), (850, False, "Save")])
def test_buy_levels(each, pistol, name):
    assert economy.level(each, pistol) == name
