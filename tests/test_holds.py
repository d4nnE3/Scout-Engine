"""Following a player who had an Operator at round start. Player 1 (Red) has one in the made-up feed."""

from c9hack.pipeline.match import build
from tests.feed import BLUE, RED, Feed

PLANT, ROUND_END = "player-completed-plantBomb", "game-ended-round"


def follow(feed):
    match = build("s", feed.lines, {}, with_holds=True)
    assert len(match.rounds[0].holds) == 1
    hold = match.rounds[0].holds[0]
    assert (hold.player_id, hold.team_id, hold.weapon) == ("1", RED, "operator")
    return hold.ended, hold.until, [(s, x) for s, x, _ in hold.seen]


def started():
    feed = Feed()
    feed.start(1, 0), feed.seen(20, 9.0), feed.live(1, 30)
    return feed


def test_followed_from_live_until_the_round_is_won():
    feed = started()
    feed.seen(40, 3.0), feed.seen(50, 4.0), feed.won(1, RED, 60), feed.seen(65, 5.0)
    assert follow(feed) == ("round won", 30, [(0, 1.0), (10, 3.0), (20, 4.0)])


def test_stops_when_the_holder_dies():
    feed = started()
    feed.seen(40, 3.0), feed.kill("1", 45), feed.seen(50, 4.0), feed.won(1, BLUE, 60)
    feed.seen(61, 0.0, items=[], kind=ROUND_END)
    assert follow(feed) == ("died", 15, [(0, 1.0), (10, 3.0), (15, 1.0)])


def test_another_players_death_changes_nothing():
    feed = started()
    feed.kill("2", 45), feed.seen(50, 4.0), feed.won(1, RED, 60)
    assert follow(feed)[0] == "round won"


def test_weapon_gone_at_the_plant_leaves_only_the_start():
    feed = started()
    feed.seen(40, 3.0), feed.seen(50, 4.0, items=["vandal"], kind=PLANT), feed.won(1, RED, 60)
    assert follow(feed) == ("weapon gone", 0, [(0, 1.0)])


def test_weapon_gone_at_round_end_keeps_positions_up_to_the_plant():
    feed = started()
    feed.seen(40, 3.0), feed.seen(45, 4.0, items=["operator"], kind=PLANT), feed.seen(50, 5.0)
    feed.won(1, RED, 60), feed.seen(61, 6.0, items=["vandal"], kind=ROUND_END)
    assert follow(feed) == ("weapon gone", 15, [(0, 1.0), (10, 3.0), (15, 4.0)])


def test_an_undone_death_does_not_stop_it():
    feed = started()
    corr = feed.kill("1", 40)
    feed.undo("player-killed-player", "2", "1", corr, 41)
    feed.seen(50, 4.0), feed.won(1, RED, 60)
    assert follow(feed) == ("round won", 30, [(0, 1.0), (10, 1.0), (20, 4.0)])


def test_a_rolled_back_next_round_does_not_count_as_this_one():
    feed = started()
    feed.seen(40, 3.0), feed.won(1, RED, 60), feed.seen(61, 6.0, items=["operator"], kind=ROUND_END)
    start = feed.start(2, 70)
    feed.seen(80, 7.0, items=["vandal"], kind=ROUND_END)
    feed.undo("game-started-round", "g1", "round-2", start, 90)
    assert follow(feed) == ("round won", 30, [(0, 1.0), (10, 3.0)])


def test_positions_far_off_the_map_are_ignored():
    feed = started()
    feed.seen(40, -50000.0), feed.won(1, RED, 60)
    assert follow(feed)[2] == [(0, 1.0)]


def test_a_big_loadout_drop_ends_it_at_the_last_event_before():
    feed = started()
    feed.seen(40, 3.0), feed.seen(45, 4.0, worth=3900), feed.seen(50, 5.0, worth=3900), feed.kill("1", 55)
    feed.won(1, BLUE, 60)
    assert follow(feed) == ("weapon gone", 10, [(0, 1.0), (10, 3.0)])


def test_broken_armor_is_not_a_swap():
    feed = started()
    feed.seen(40, 3.0), feed.seen(45, 4.0, worth=4700), feed.won(1, RED, 60)
    assert follow(feed) == ("round won", 30, [(0, 1.0), (10, 3.0), (15, 4.0)])


def test_a_hit_with_another_primary_goes_back_to_the_last_proof():
    feed = started()
    feed.seen(35, 2.0), feed.hit("operator", 40), feed.seen(45, 4.0), feed.hit("vandal", 50), feed.won(1, RED, 60)
    ended, until, seen = follow(feed)
    assert (ended, until) == ("weapon gone", 10) and seen[-1][0] == 10


def test_a_hit_with_a_sidearm_or_ability_is_not_a_swap():
    feed = started()
    feed.hit("classic", 40), feed.hit("hot-hands", 45), feed.won(1, RED, 60)
    assert follow(feed)[:2] == ("round won", 30)


def test_a_swap_after_the_win_changes_nothing():
    feed = started()
    feed.seen(50, 4.0), feed.won(1, RED, 60), feed.seen(62, 5.0, worth=3900)
    feed.seen(63, 6.0, items=["vandal"], kind=ROUND_END, worth=3900)
    assert follow(feed) == ("round won", 30, [(0, 1.0), (20, 4.0)])


# ---- where everyone was seen, for the What If board

def squares(feed, who="1"):
    [rnd] = build("s", feed.lines, {}, with_holds=True).rounds
    return rnd.ended, sorted((part, x) for player, part, x, _ in rnd.seen if player == who)


def test_where_players_were_seen_by_part_of_the_round():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30)
    feed.seen(49.9, -5.0), feed.seen(50, -5.0), feed.seen(70, -5.0), feed.won(1, RED, 80), feed.seen(81, 5.0)
    # Setup is where they stood as it went live. After the win nothing counts.
    assert squares(feed) == (50, [("0-20s", -1), ("0-20s", 0), ("20-40s", -1), ("40s+", -1), ("setup", 0)])


def test_a_dead_player_is_not_seen():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30)
    feed.seen(40, -5.0), feed.kill("1", 45), feed.seen(55, -5.0), feed.won(1, BLUE, 60)
    assert squares(feed)[1] == [("0-20s", -1), ("0-20s", 0), ("setup", 0)]
    assert ("20-40s", 0) in squares(feed, "2")[1]


def test_a_parked_player_is_not_seen_anywhere():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30), feed.seen(40, -50000.0), feed.won(1, RED, 60)
    assert all(x == 0 for _, x in squares(feed)[1])
