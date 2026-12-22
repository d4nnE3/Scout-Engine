"""Zones on small made-up floors."""

import duckdb

from c9hack.analysis import zones
from c9hack.pipeline.store import TABLES


def box(x0, y0, x1, y1):
    return {(x, y) for x in range(x0, x1) for y in range(y0, y1)}


TWO_ROOMS = box(0, 0, 10, 10) | box(14, 0, 24, 10) | box(10, 4, 14, 6)  # joined by a corridor


def test_rooms_joined_by_a_corridor_are_cut_in_the_corridor():
    made = zones.make(set(), TWO_ROOMS)
    left, right = ({made[c] for c in room} for room in (box(0, 0, 10, 10), box(14, 0, 24, 10)))
    assert len(left) == len(right) == 1 and left != right


def test_a_wall_keeps_close_places_apart():
    """The lanes are 4 squares apart, but walking round takes far longer."""
    lanes = box(0, 0, 40, 5) | box(0, 9, 40, 14) | box(38, 0, 40, 14)
    made = zones.make(set(), lanes)
    assert made[5, 4] != made[5, 9]


def test_same_floor_gives_the_same_zones_and_none_is_too_wide():
    floor = box(0, 0, 50, 50)
    made = zones.make(set(), floor)
    assert made == zones.make(set(), set(sorted(floor, reverse=True))) and set(made) == floor
    for number in set(made.values()):
        assert zones.width({c for c, n in made.items() if n == number}) <= zones.LIMIT


def test_a_cast_just_off_the_floor_still_gets_a_zone():
    made = zones.make({(11, 5)}, box(0, 0, 10, 10))
    assert made[11, 5] == made[9, 5]


def database(day):
    db = duckdb.connect()
    for name, columns in TABLES.items():
        db.execute(f"CREATE TABLE {name} ({columns})")
    for n, series in enumerate(("early", "later")):
        db.execute("INSERT INTO matches VALUES (?, '', '', ?, '', true, '')", [series, f"2026-01-0{n + 1}"])
        db.execute("INSERT INTO games VALUES (?, ?, 1, 'testmap', '', NULL, 0, 0, 1, 1)", [series, series])
        for x in range(4 * day):
            db.execute("INSERT INTO casts VALUES (?, ?, 1, '', '', '', '', '', 'trapwire', 1, 'live', ?, ?, '')",
                       [series, series, x * 150 + n * 9000 + 1, 1])
    return db


def test_later_matches_can_be_left_out():
    db = database(1)
    assert zones.squares(db)["testmap"][1] == {(x, 0) for x in (0, 1, 2, 3, 60, 61, 62, 63)}
    assert zones.squares(db, "2026-01-02")["testmap"][1] == {(x, 0) for x in range(4)}


def test_saved_zones_are_reused_until_positions_change(tmp_path, monkeypatch):
    cache = tmp_path / "zones.json"
    first = zones.load_zones(database(1), cache)
    calls = []
    real = zones.make
    monkeypatch.setattr(zones, "make", lambda *parts: calls.append(1) or real(*parts))
    assert zones.load_zones(database(1), cache) == first and not calls
    zones.load_zones(database(2), cache)
    assert calls
