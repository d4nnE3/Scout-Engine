"""Plants by site, on the small made-up league from test_tells."""

from c9hack.analysis.plants import plants
from tests.test_tells import THEM, US, League


def area(x, y):
    return "A" if x < 100 else "B"


def planted(league, series, *spots):
    """The first rounds of a match get a plant each. A spot of None is a plant with no position."""
    for number, spot in enumerate(spots, 1):
        x, y = spot or (None, None)
        league.db.execute("UPDATE rounds SET planted = true, plant_x = ?, plant_y = ? WHERE (series_id, round) = (?, ?)", [x, y, series, number])


def test_plants_are_counted_by_site_beside_other_teams_and_only_on_attack():
    league = League().match("a", 1, US, [[]] * 6, side="attacker").match("d", 2, US, [[]] * 3, side="defender").match("o", 1, THEM, [[]] * 4, side="attacker")
    planted(league, "a", (10, 0), (20, 0), (500, 0), None)
    planted(league, "d", (10, 0))
    planted(league, "o", (500, 0), (600, 0))
    found = plants(league.db, US, "testmap", area)
    assert (found["rounds"], found["planted"], found["unplaced"]) == (6, 4, 1)
    ours = [(s["site"], s["n"], s["of"]) for s in found["sites"]]
    assert ours == [("A", 2, 3), ("B", 1, 3)]
    assert [s["others"] for s in found["sites"]] == [{"rounds": 0, "of": 2}, {"rounds": 2, "of": 2}]


def test_no_plants_and_no_sites_say_so_without_breaking():
    league = League().match("a", 1, US, [[]] * 2, side="attacker")
    assert plants(league.db, US, "testmap", area) == {"rounds": 2, "planted": 0, "unplaced": 0, "sites": []}
    planted(league, "a", (10, 0))
    assert plants(league.db, US, "testmap", None) == {"rounds": 2, "planted": 1, "unplaced": 1, "sites": []}
