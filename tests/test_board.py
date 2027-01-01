"""The What If board: which rounds match, what is dropped first, and what is counted. On a small made-up league."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from random import Random

import pytest

from c9hack.analysis import board, board_test, tells, whatif
from c9hack.analysis.board import Count, Piece, Similar
from tests.test_tells import IN_1, IN_2, THEM, THIRD, US, League

ZONES = {"testmap": {(0, 0): 1, (10, 0): 2}}
SCREEN = Piece(True, "cast", "viper", "toxic-screen", 1)
KJ, SOVA = Piece(True, "seen", "killjoy", zone=1), Piece(False, "seen", "sova", zone=2)
FULL, GUN = Piece(True, "buy", buy="Full buy"), Piece(True, "operator", "killjoy")


class Board(League):
    """A league where each round has both sides. `them` defends and `us` attacks unless told otherwise."""

    def play(self, series, day, rounds, them=THEM, us=US):
        at = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=day)
        self.add("matches", series, "e", "s", at, series, True, "f")
        self.add("games", series, series, 1, "testmap", "1", at, 0, 0, 3000, 3000)
        for number, r in enumerate(rounds, 1):
            key = series, series, number
            x, y = r.get("plant") or (None, None)
            self.add("rounds", *key, us if r.get("we_win") else them, "x", bool(r.get("plant")), x, y, r.get("ended", 60.0))
            for team, side, loadout in ((them, "defender", r.get("their_buy", 25000)), (us, "attacker", r.get("our_buy", 25000))):
                self.add("round_teams", *key, team, side, loadout, 0, 0)
                for agent in r.get("agents", {}).get(side, ("viper", "killjoy") if side == "defender" else ("sova",)):
                    player = f"{team}-{agent}"
                    self.add("round_players", *key, team, player, player, agent, ["operator"] if agent == r.get("gun") else [])
                    for part, (cx, cy) in r.get("seen", {}).get(agent, ()):
                        self.add("seen", *key, player, part, cx, cy)
            for side, agent, ability, seconds, (x, y) in r.get("casts", ()):
                self.n += 1
                team = them if side == "defender" else us
                self.add("casts", *key, f"c{self.n}", team, side, f"{team}-{agent}", agent, ability, seconds, "setup" if seconds < 0 else "live", x, y, "grid")
            for i, (seconds, side, *who) in enumerate(r.get("kills", ())):
                self.kill(key, seconds, them if side == "defender" else us, side, us if side == "defender" else them, i == 0, *who)
        return self

    def kill(self, key, seconds, killer, side, victim, first, by=None, died=None):
        columns = [c[0] for c in self.db.execute("SELECT * FROM kills LIMIT 0").description]
        row = dict.fromkeys(columns) | dict(zip(("series_id", "game_id", "round"), key, strict=True)) | {
            "seconds": seconds, "phase": "live", "first": first, "killer_team": killer, "victim_team": victim, "killer_side": side,
            "killer_id": by and f"{killer}-{by}", "victim_id": died and f"{victim}-{died}"}
        self.add("kills", *(row[c] for c in columns))

    def load(self, area=None, into=None):
        tells.prepare(self.db, ZONES)
        return board.load(self.db, "testmap", area, into)


WALL = ("defender", "viper", "toxic-screen", -5, IN_1)
WALL_2 = ("defender", "viper", "toxic-screen", -5, IN_2)


def bits(*numbers):
    return sum(1 << n for n in numbers)


def ask(r, *pieces, part="setup", team=THEM, **more):
    return board.similar(r, "defender", team, list(pieces), part, **more)


# ---- who was in the first fight

def test_the_first_fight_names_who_got_the_kill_and_who_died_from_each_part_on():
    kills = [(5, "defender", "viper", "sova"), (25, "attacker", "sova", "killjoy")]
    r = Board().play("a", 1, [{"kills": kills}, {}]).load()
    for side, agent, parts in (("defender", "viper", ("setup", "0-20s")), ("attacker", "sova", ("setup", "0-20s", "20-40s")), ("defender", "killjoy", ("20-40s",))):
        assert [p for p in board.PARTS if r.has.get((side, "fought", agent, p))] == list(parts), agent
    assert r.has["attacker", "fought", "sova", "setup"] == bits(0)
    assert r.has["attacker", "kill", "20-40s"] == bits(0) and not r.has.get(("attacker", "kill", "setup"))


# ---- which rounds match

def test_a_piece_is_a_condition_on_its_own_side():
    r = Board().play("a", 1, [{"casts": [WALL]}, {"casts": [WALL_2]}, {"casts": [("attacker", "viper", "toxic-screen", -5, IN_1)]}, {}]).load()
    assert r.has["defender", "cast", "viper", "toxic-screen", "setup", 1] == bits(0)
    assert r.has["defender", "did", "viper", "toxic-screen", "setup"] == bits(0, 1)
    assert r.has["defender", "played", "sova"] == 0
    assert r.has["attacker", "played", "sova"] == bits(0, 1, 2, 3)


def test_this_opponent_comes_before_the_whole_league():
    r = Board().play("a", 1, [{"casts": [WALL]}] * 20).play("b", 2, [{"casts": [WALL]}] * 30, them=THIRD).load()
    assert (ask(r, SCREEN).scope, ask(r, SCREEN).rounds) == ("opponent", bits(*range(20)))
    r = Board().play("a", 1, [{"casts": [WALL]}] * 19).play("b", 2, [{"casts": [WALL]}] * 30, them=THIRD).load()
    found = ask(r, SCREEN)
    assert (found.scope, found.rounds.bit_count(), found.steps, found.exact) == ("league", 49, (0,), (19, 49))


def test_conditions_are_dropped_in_the_written_order():
    order = list(board.loosened([SCREEN, KJ, SOVA, FULL, GUN]))
    # where agents were seen (last placed first), buy, Operator, where it was cast from, that it was cast, then the agents
    assert order[:8] == [(0, 0, 0, 0, 0), (0, 0, 1, 0, 0), (0, 1, 1, 0, 0), (0, 1, 1, 1, 0), (0, 1, 1, 1, 1), (1, 1, 1, 1, 1), (2, 1, 1, 1, 1), (2, 1, 1, 1, 2)]
    assert order[-1] == (3, 2, 2, 1, 2)
    assert all(sum(b) == sum(a) + 1 for a, b in zip(order, order[1:], strict=False)), "one condition at a time"


def test_an_agent_seen_elsewhere_must_still_be_played():
    seen = {"killjoy": [("setup", (0, 0))]}
    rounds = [{"casts": [WALL], "seen": seen}] * 5 + [{"casts": [WALL]}] * 15 + [{"casts": [WALL], "agents": {"defender": ("viper", "cypher")}}] * 9
    found = ask(Board().play("a", 1, rounds).load(), SCREEN, KJ)
    assert (found.steps, found.rounds.bit_count(), found.exact) == ((0, 1), 20, (5, 5))


def test_a_round_that_was_over_cannot_match_a_later_part():
    r = Board().play("a", 1, [{"ended": 15.0}, {"ended": 20.0}, {"ended": 20.5}, {"ended": 41.0}]).load()
    assert [r.reached[p].bit_count() for p in board.PARTS] == [4, 4, 2, 1]


def test_operator_pieces():
    r = Board().play("a", 1, [{"gun": "killjoy"}, {"gun": "viper"}, {"gun": "sova"}, {}]).load()
    assert r.has["defender", "operator", "killjoy"] == bits(0)
    assert r.has["defender", "operator", ""] == bits(0, 1)
    assert board.needs(Piece(True, "operator"), "setup") == [("operator", ""), None]


def test_a_cast_from_anywhere_starts_one_step_down():
    anywhere = Piece(True, "cast", "viper", "toxic-screen")
    assert next(iter(board.loosened([anywhere]))) == (1,)
    r = Board().play("a", 1, [{"casts": [WALL]}] * 10 + [{"casts": [WALL_2]}] * 10).load()
    assert ask(r, anywhere).rounds.bit_count() == 20


# ---- what is counted

def test_events_count_only_rounds_that_could_have_them():
    site = lambda x, y: "A" if (x, y) == IN_1 else "B"  # noqa: E731
    r = Board().play("a", 1, [
        {"we_win": True, "plant": IN_1, "kills": [(5, "attacker"), (30, "defender")]}, {"we_win": True, "plant": IN_2, "kills": [(25, "attacker")]}, {"kills": [(3, "defender")]}, {}]).load(site)
    found = board.events(r, "defender", "setup", r.all)
    assert (found["win"].k, found["win"].n) == (2, 4)
    assert (found["plant"].k, found["plant"].n) == (2, 4)
    assert {s: (c.k, c.n) for s, c in found["site"].items()} == {"A": (1, 2), "B": (1, 2)}
    assert (found["kill"].k, found["kill"].n) == (2, 3)  # nobody was killed in the last round
    later = board.events(r, "defender", "20-40s", r.all)["kill"]
    assert (later.k, later.n) == (1, 2)  # the next kill from 20 seconds on


def test_next_casts_are_of_rounds_with_the_agent_that_got_there():
    smoke = ("defender", "viper", "poison-cloud", 5, IN_1)
    rounds = [{"casts": [smoke]}] * 6 + [{}] * 4 + [{"agents": {"defender": ("killjoy",)}}] * 5
    r = Board().play("a", 1, rounds).load()
    [(key, found)] = board.next_casts(r, "defender", "setup", r.all).items()
    assert (key, found.k, found.n) == (("viper", "poison-cloud", 1), 6, 10)
    assert board.next_casts(r, "defender", "40s+", r.all) == {}, "nothing comes after the last part"


def test_pull_and_range():
    assert board.pull(10, 20, 0.2, 0) == 0.5
    assert board.pull(10, 20, 0.2, 20) == pytest.approx(0.35)
    assert board.pull(0, 0, 0.4, 0) == 0.4
    low, high = board.likely(10, 20, 0.5, 0)
    assert (round(low, 3), round(high, 3)) == (0.299, 0.701)  # the usual 95% Wilson range of 10/20
    tight = board.likely(10, 20, 0.5, 80)
    assert low < tight[0] < 0.5 < tight[1] < high


# ---- what the page shows

HELPS = whatif.Tested({"strength": dict.fromkeys(board.EVENTS, 20), "test_from": "2026-05-30", "events": {"win": {"setup": {"helped": True, "matches": 5}}}})


def test_no_percentage_under_ten_rounds():
    for tested in (HELPS, whatif.Tested(None)):
        found = whatif.shown(Count(5, 9, 50, 100, 0), "win", "setup", tested, lambda _: 1)
        assert found["uses"] == "too few"
        assert not {"rate", "low", "high"} & set(found)


def test_the_boards_own_rate_is_shown_only_where_the_test_helped():
    c = Count(15, 20, 50, 100, 0)
    helped = whatif.shown(c, "win", "setup", HELPS, lambda _: 3)
    assert (helped["uses"], helped["rate"], helped["k"], helped["n"], helped["matches"]) == ("board", 62, 15, 20, 3)
    assert helped["low"] < 62 < helped["high"]
    for event, part, tested in (("win", "0-20s", HELPS), ("plant", "setup", HELPS), ("win", "setup", whatif.Tested(None))):
        found = whatif.shown(c, event, part, tested, lambda _: 3)
        assert (found["uses"], found["normal"]["rate"], "rate" in found) == ("normal" if tested.found else "untested", 50, False)


def test_only_boards_like_those_in_the_test_are_called_tested():
    """Not a buy level, an Operator, a piece with no place, our abilities, only our pieces, more pieces, or an empty board."""
    covers, ours = whatif.Tested.covers, Piece(False, "cast", "sova", "recon-bolt", 2)
    assert all(covers(b) for b in ([SCREEN], [KJ, SCREEN], [KJ, SOVA], [SCREEN, KJ, SOVA]))
    assert not any(covers(b) for b in ([ours], [SOVA], [KJ], [SCREEN, ours], [SCREEN, SOVA, replace(SOVA, agent="omen")], [SCREEN, KJ, replace(KJ, agent="omen"), SOVA]))
    both = whatif.Tested(HELPS.found, {"strength": {"win": 5}, "events": {}, "by_vote": False})
    assert both.of([SCREEN]).found is HELPS.found and both.of([FULL]).found is both.of([FULL, replace(FULL, theirs=False)]).found is both.buys
    for never in ([], [SCREEN, FULL], [KJ, SOVA, FULL], [GUN]):
        assert both.of(never).found is None
    assert HELPS.of([FULL]).found is None  # with last season added, buy levels were not tested
    for never in ([], [FULL], [SCREEN, FULL], [GUN], [Piece(True, "operator")], [Piece(True, "hold", zone=1)], [Piece(True, "agent", "viper")], [Piece(True, "cast", "viper", "toxic-screen")]):
        assert not covers(never)
    assert [whatif.shown(Count(15, 20, 50, 100, 0), event, "setup", both.of([FULL]), lambda _: 3)["uses"] for event in ("win", "casts")] == ["normal", "untested"]


def test_every_board_the_test_makes_is_called_tested():
    did = {(0, side, "setup", what): [("viper", *(["toxic-screen"] if what == "cast" else []), 1), ("omen", *(["paranoia"] if what == "cast" else []), 2)]
           for side in ("attacker", "defender") for what in ("cast", "seen")}
    made = [b for seed in range(200) for b in board_test.boards(did, 0, "defender", "setup", Random(seed))]
    assert len(made) == 600 and all(whatif.Tested.covers(b) for b in made)


def test_words_never_say_an_agent_was_both_matched_and_ignored():
    place = {1: "B Site", 2: "C Lobby"}.__getitem__
    omen, cloud = Piece(True, "seen", "omen", zone=1), Piece(True, "cast", "omen", "paranoia", 2)
    assert whatif.in_words([omen, cloud], (1, 3), place) == {"matched": ["their Omen being played"], "ignored": ["their Omen's spot", "their Omen Paranoia"]}
    assert whatif.in_words([omen, cloud], (2, 3), place) == {"matched": [], "ignored": ["their Omen"]}
    # The Operator says more than "being played", so that is not repeated.
    assert whatif.in_words([Piece(True, "seen", "killjoy", zone=1), GUN], (1, 0), place) == {"matched": ["their Killjoy with an Operator"], "ignored": ["their Killjoy's spot"]}


def test_what_was_too_rare_is_told_apart_for_each_piece():
    hold, gun, agent, anywhere = Piece(True, "hold", zone=1), Piece(True, "operator"), Piece(True, "agent", "sova"), Piece(True, "cast", "viper", "toxic-screen")
    assert [whatif.dropped(SCREEN, step) for step in range(4)] == ["", "where", "all", "all"]
    assert [whatif.dropped(KJ, step) for step in range(3)] == [whatif.dropped(hold, step) for step in range(3)] == ["", "where", "all"]
    assert [whatif.dropped(p, step) for p in (FULL, gun, agent) for step in range(2)] == ["", "all"] * 3
    assert [whatif.dropped(anywhere, step) for step in (1, 2, 3)] == ["", "all", "all"]  # it never had a place, so it starts at 1


def test_what_was_matched_and_ignored_in_words():
    place = {1: "B Site", 2: "C Lobby"}.__getitem__
    words = whatif.in_words([SCREEN, KJ, SOVA, FULL], (1, 0, 1, 1), place)
    assert words == {"matched": ["their Viper Toxic screen, from anywhere", "their Killjoy seen at B Site", "our Sova being played"],
                     "ignored": ["their Viper Toxic screen's spot", "our Sova's spot", "their buy level: full buy"]}
    hold = Piece(True, "hold", zone=1)
    assert whatif.in_words([hold], (0,), place) == {"matched": ["their Operator seen at B Site"], "ignored": []}
    assert whatif.in_words([hold], (1,), place) == {"matched": ["their side having an Operator"], "ignored": ["their Operator's spot"]}
    assert whatif.in_words([hold], (2,), place) == {"matched": [], "ignored": ["their Operator"]}
    anywhere = whatif.in_words([Piece(True, "cast", "viper", "toxic-screen")], (1,), place)
    assert anywhere == {"matched": ["their Viper Toxic screen, from anywhere"], "ignored": []}
    anyone = whatif.in_words([Piece(True, "operator"), Piece(True, "operator", "viper"), Piece(False, "agent", "sova")], (0, 0, 0), place)
    assert anyone == {"matched": ["their side having an Operator", "their Viper with an Operator", "our Sova being played"], "ignored": []}
    everything = whatif.in_words([SCREEN, GUN], (3, 2), place)
    assert everything == {"matched": [], "ignored": ["their Viper", "their Killjoy"]}


KITS = {"viper": ["toxic-screen"], "sova": ["recon-bolt"], "omen": [], "jett": [], "raze": [], "sage": [], "kay/o": []}


def test_reading_a_board_from_the_address():
    read = whatif.read("t:c:viper:toxic-screen:1:500:-20;o:s:sova::2;t:b:Full buy;t:o:viper;o:h:::1;t:c:viper:toxic-screen:0", {1, 2}, KITS)
    assert read == [SCREEN, SOVA, FULL, Piece(True, "operator", "viper"), Piece(False, "hold", zone=1), Piece(True, "cast", "viper", "toxic-screen")]
    assert whatif.read("", {1}, KITS) == []


@pytest.mark.parametrize("wrong", [
    "x:s:sova::1", "t:z:sova::1", "t:s:nobody::1", "t:s:sova::9", "t:s:sova::", "t:c:sova:toxic-screen:1", "t:b:Lots", "t:h:sova::1", "t",
    "t:s:sova::1;t:s:sova::2", "t:b:Eco;t:b:Full buy", ";".join(f"t:s:{a}::1" for a in ("viper", "sova", "omen", "jett", "raze", "sage")),
    "t:s:sova::-1", "t:s:sova::1 OR 1"])
def test_a_bad_board_is_refused(wrong):
    with pytest.raises(whatif.BadBoard):
        whatif.read(wrong, {1, 2}, KITS)


# ---- the test itself

def busy(day, helps, rounds=20):
    """A match where the wall goes up in half the rounds. `helps` makes those the rounds we lose."""
    pick = Random(day)
    return [{"casts": [WALL] if i % 2 else [], "seen": {"killjoy": [("setup", (0, 0))]}, "we_win": (not i % 2) if helps else pick.random() < 0.5} for i in range(rounds)]


def league(helps):
    made = Board()
    for day in range(20):
        made.play(f"m{day:02}", day, busy(day, helps))
    return made


def test_the_test_finds_a_real_effect_and_not_a_coin_flip():
    for helps in (True, False):
        made = league(helps)
        found = board_test.run({"testmap": made.load()}, *board_test.cuts(made.db))
        assert found["events"]["win"]["setup"]["helped"] is helps, found["events"]["win"]


def test_only_older_matches_build_and_choose():
    """Whatever the newest matches hold, the strengths and every guess are the same."""
    made, changed = league(True), league(True)
    changed.db.execute("UPDATE rounds SET winner = 'them' WHERE series_id >= 'm16'")
    changed.db.execute("DELETE FROM casts WHERE series_id >= 'm16'")
    a, b = made.load(), changed.load()
    cuts = board_test.cuts(made.db)
    build = a.before(cuts[1])
    assert build == b.before(cuts[1]) == bits(*range(16 * 20))
    for part in board.PARTS[:3]:
        one, two = ask(a, SCREEN, KJ, part=part, within=build), ask(b, SCREEN, KJ, part=part, within=build)
        assert one == two
        assert one.rounds & ~build == 0
        assert board.events(a, "defender", part, one.rounds, build) == board.events(b, "defender", part, two.rounds, build)
        assert board.next_casts(a, "defender", part, one.rounds, build) == board.next_casts(b, "defender", part, two.rounds, build)
    assert board_test.run({"testmap": a}, *cuts)["strength"] == board_test.run({"testmap": b}, *cuts)["strength"]


def test_an_earlier_season_never_counts_as_this_opponent():
    now, old = Board().play("a", 100, [{"casts": [WALL]}] * 5), Board().play("z", 1, [{"casts": [WALL]}] * 30)
    r = board_test.with_older(now.load(), _ready(old), "testmap", None)
    assert ask(r, SCREEN) == Similar(bits(*range(35)), "league", (0,), (5, 35))


def _ready(made):
    tells.prepare(made.db, ZONES)
    return made.db


# ---- buy levels, a later test with its own method

def bought(helps, matches=20):
    """Matches where one team saves in every round, in turns. `helps` makes the team that saves lose."""
    made = Board()
    for day in range(matches):
        pick = Random(day)
        made.play(f"m{day:02}", day, [{"their_buy": 25000 if i % 2 else 5000, "our_buy": 5000 if i % 2 else 25000, "we_win": (not i % 2) if helps else pick.random() < 0.5} for i in range(20)])
    return made


def test_a_buy_board_holds_the_levels_both_teams_had():
    r = Board().play("a", 1, [{}, {"our_buy": 5000}]).load()
    theirs, ours = Piece(True, "buy", buy="Full buy"), Piece(False, "buy", buy="Save")
    assert board_test.buy_boards(r)(1, "defender", "setup") == [[theirs], [ours], [theirs, ours]]
    assert board_test.buy_boards(r)(1, "attacker", "setup") == [[replace(ours, theirs=True)], [replace(theirs, theirs=False)], [replace(ours, theirs=True), replace(theirs, theirs=False)]]


def test_the_buy_test_finds_a_real_effect_and_not_a_coin_flip():
    for helps in (True, False):
        made = bought(helps)
        found = board_test.run({"testmap": made.load()}, *board_test.cuts(made.db), buys=True)
        assert found["events"]["win"]["setup"]["helped"] is helps, found["events"]["win"]
        assert "casts" not in found["strength"] and set(found["events"]["win"]["setup"]["each"]) == {"theirs", "ours", "ours and theirs"}


def test_the_buy_test_chooses_with_older_matches_only():
    made, changed = bought(True), bought(True)
    changed.db.execute("UPDATE rounds SET winner = 'them' WHERE series_id >= 'm16'")
    one, two = made.load(), changed.load()
    a, b = (board_test.run({"testmap": r}, *board_test.cuts(made.db), buys=True) for r in (one, two))
    assert a["strength"] == b["strength"] and a["events"]["win"] != b["events"]["win"]


def test_the_other_leagues_decide_for_the_league_that_was_seen_before():
    own = {"strength": {}, "events": {"win": {"setup": {"helped": False}, "40s+": {"helped": True}}, "plant": {"setup": {"helped": True}}}}
    found = board_test.by_vote("gc-na-2026", own)["events"]
    assert [found["win"]["setup"]["helped"], found["win"]["40s+"]["helped"], found["plant"]["setup"]["helped"]] == [True, False, False]
    assert found["win"]["40s+"]["passed"] is True  # its own result is kept, and decides nothing
    assert board_test.by_vote("gc-kr-2026", own)["events"] == own["events"]


def test_scores_from_before_the_buy_test_are_not_used(tmp_path):
    (tmp_path / "matches.duckdb").write_text("")
    (tmp_path / board_test.FILE).write_text('{"usual": {}, "wider": null}')
    assert board_test.saved(tmp_path) == {}
    board_test.save(tmp_path, {"a": 1}, None, {"b": 2}, {"c": 3})
    assert board_test.saved(tmp_path) == {"usual": {"a": 1}, "wider": None, "buys": {"b": 2}, "risk": {"c": 3}}
