from collections import Counter

from c9hack.pipeline.match import NEEDED_TEXT, build, cast_position, stream
from tests.feed import BLUE, RED, Feed


def test_cast_time_is_measured_from_live_and_setup_is_negative():
    feed = Feed()
    feed.start(1, 0)
    feed.cast("2", "trapwire", 10)
    feed.live(1, 30)
    feed.cast("2", "cyber-cage", 42.5)
    feed.won(1, RED, 90)
    feed.cast("2", "cyber-cage", 91)
    match = build("s", feed.lines, {})
    assert [(c.seconds, c.phase) for c in match.casts] == [(-20, "setup"), (12.5, "live"), (61, "after")]
    assert (match.rounds[0].winner, match.rounds[0].win_type) == (RED, "bombDefused")


def test_side_comes_from_each_round():
    feed = Feed(red_side="attacker")
    feed.start(1, 0), feed.live(1, 30), feed.cast("1", "zero-point", 31), feed.won(1, RED, 60)
    feed.red_side = "defender"
    feed.start(2, 70), feed.live(2, 100), feed.cast("1", "zero-point", 101), feed.won(2, RED, 130)
    match = build("s", feed.lines, {})
    assert [c.side for c in match.casts] == ["attacker", "defender"]


def test_undo_removes_only_the_event_with_the_same_correlation():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30), feed.won(1, RED, 60)
    feed.cast("2", "cyber-cage", 35, "first")
    second = feed.cast("2", "cyber-cage", 40, "second")
    feed.undo("player-used-ability", "2", "cyber-cage", second, 41)
    match = build("s", feed.lines, {})
    assert [c.event_id for c in match.casts] == ["first"]
    assert match.undone["player-used-ability"] == 1 and not match.warnings


def test_replayed_round_counts_once():
    feed = Feed()
    start, live = feed.start(1, 0), feed.live(1, 30)
    cast = feed.cast("2", "cyber-cage", 35, "rolled-back")
    won = feed.won(1, RED, 60)
    feed.undo("team-won-round", RED, "round-1", won, 70)
    feed.undo("player-used-ability", "2", "cyber-cage", cast, 70)
    feed.undo("round-ended-freezetime", "round-1", "freezetime-1", live, 70)
    feed.undo("game-started-round", "g1", "round-1", start, 70)
    feed.start(1, 80), feed.live(1, 110), feed.cast("2", "cyber-cage", 115, "kept"), feed.won(1, BLUE, 140)
    match = build("s", feed.lines, {})
    assert [(r.number, r.winner) for r in match.rounds] == [(1, BLUE)]
    assert [(c.event_id, c.seconds) for c in match.casts] == [("kept", 5)]
    assert match.replayed == ["round 1"]


def test_abandoned_map_is_dropped():
    feed = Feed(game="bad")
    corr = feed.add("series-started-game", "s", "bad", 0)
    feed.start(1, 1), feed.live(1, 30), feed.cast("2", "trapwire", 31), feed.won(1, RED, 35)
    feed.undo("series-started-game", "s", "bad", corr, 40)
    feed.game = "good"
    feed.add("series-started-game", "s", "good", 50)
    feed.start(1, 51), feed.live(1, 80), feed.cast("2", "trapwire", 81), feed.won(1, RED, 99)
    match = build("s", feed.lines, {})
    assert {r.game_id for r in match.rounds} == {"good"} and len(match.casts) == 1


def test_bench_player_is_not_in_the_round_and_holder_is_read_at_round_start():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30), feed.won(1, RED, 60)
    rnd = build("s", feed.lines, {}).rounds[0]
    assert set(rnd.players) == {"1", "2"}
    assert [p.id for p in rnd.holders(RED, "operator")] == ["1"]
    assert rnd.holders(BLUE, "operator") == []


def frame(offset, x):
    return {"offset_ms": offset, "position": {"x": x, "y": 0}}


def test_interpolated_is_only_used_when_quality_is_ok():
    row = {
        "quality": "ok",
        "interpolated": {"position": {"x": 5, "y": 0}},
        "frame_before": frame(-50, 1),
        "frame_after": frame(9000, 99),
    }
    assert cast_position(row, None) == (5, 0, "interpolated")
    row["quality"] = "gap_exceeded"
    assert cast_position(row, None) == (1, 0, "nearest frame")


def test_far_frames_fall_back_to_the_grid_position():
    row = {"quality": "gap_exceeded", "frame_before": frame(-800, 1), "frame_after": frame(900, 2)}
    assert cast_position(row, {"x": 7, "y": 8}) == (7, 8, "grid")


def test_round_nobody_won_is_set_aside_not_counted():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30), feed.cast("2", "trapwire", 31), feed.won(1, RED, 60)
    feed.start(2, 70), feed.live(2, 71)  # voided: replaced before anyone won it
    feed.start(3, 80), feed.live(3, 110), feed.won(3, BLUE, 140)
    match = build("s", feed.lines, {})
    assert [r.number for r in match.rounds] == [1, 3]
    assert match.warnings == ["testmap round 2 had no winner and is not counted (0 casts in it)"]


def test_ground_ignores_positions_outside_the_map():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30), feed.won(1, RED, 60)
    lost = feed.full_game()
    lost["teams"][0]["players"][0]["position"] = {"x": -50000.0, "y": 0.0}
    feed.add("player-damaged-player", "1", "2", 40, game=lost)
    assert build("s", feed.lines, {}, with_ground=True).ground["g1"] == {(0, 0)}


# --- the real match -----------------------------------------------------------------------


def test_real_rounds_scores_and_sides(himmers_c9):
    wins = Counter((r.map, r.team_names[r.winner]) for r in himmers_c9.rounds)
    assert wins == {
        ("abyss", "HIMMERS"): 13,
        ("abyss", "Cloud9 GC"): 8,
        ("lotus", "HIMMERS"): 7,
        ("lotus", "Cloud9 GC"): 13,
        ("ascent", "HIMMERS"): 13,
        ("ascent", "Cloud9 GC"): 8,
    }
    sides = Counter((r.map, r.sides["57787"]) for r in himmers_c9.rounds)
    assert sides == {
        ("abyss", "defender"): 12,
        ("abyss", "attacker"): 9,
        ("lotus", "attacker"): 12,
        ("lotus", "defender"): 8,
        ("ascent", "defender"): 12,
        ("ascent", "attacker"): 9,
    }


def test_real_casts_phases_and_positions(himmers_c9):
    casts = himmers_c9.casts
    assert len(casts) == len({c.event_id for c in casts}) == 1976
    assert Counter(c.phase for c in casts) == {"setup": 454, "live": 1511, "after": 11}
    assert all((c.seconds < 0) == (c.phase == "setup") for c in casts)
    assert Counter(c.position_from for c in casts) == {
        "interpolated": 1961,
        "before a jump": 5,
        "nearest frame": 5,
        "grid": 5,
    }
    assert himmers_c9.warnings == []


def test_real_operator_rounds(himmers_c9):
    held = [r for r in himmers_c9.rounds if any(r.holders(t, "operator") for t in r.sides)]
    assert len(held) == 18


def test_skipping_unused_lines_changes_nothing(data):
    """2934525 has a rolled-back round, so undo events must survive the skipping too."""
    path = data / "val" / "events_2934525_grid.jsonl.zst"
    fast, full = (build("s", stream(path, words), {}) for words in (NEEDED_TEXT, ()))
    assert (fast.rounds, fast.casts, fast.undone) == (full.rounds, full.casts, full.undone)
    assert fast.undone["player-used-ability"] == 20


def test_a_teleport_uses_the_position_before_it():
    """Chamber's Rendezvous fires as he teleports: the midpoint is a place he never stood."""
    row = {
        "quality": "ok",
        "interpolated": {"position": {"x": 600, "y": 0}},
        "frame_before": frame(-100, 0),
        "frame_after": frame(100, 1200),
    }
    assert cast_position(row, None) == (0, 0, "before a jump")
    row["frame_after"] = frame(100, 130)  # running
    assert cast_position(row, None) == (600, 0, "interpolated")


def test_a_plant_after_the_round_was_won_is_not_counted():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30), feed.won(1, RED, 60), feed.add("player-completed-plantBomb", "1", "bomb", 61, {"game": {"position": {"x": 5, "y": 5}}})
    feed.add("team-completed-plantBomb", RED, "bomb", 61)
    assert [(r.planted, r.planted_at) for r in build("s", feed.lines, {}).rounds] == [(False, None)]


def test_a_plant_by_an_unnamed_player_still_counts_as_a_plant():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30), feed.add("team-completed-plantBomb", RED, "bomb", 50), feed.won(1, RED, 60)
    feed.start(2, 70), feed.live(2, 100), feed.won(2, RED, 130)
    rounds = build("s", feed.lines, {}).rounds
    assert [(r.planted, r.planted_at) for r in rounds] == [(True, None), (False, None)]
