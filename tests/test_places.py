from pathlib import Path

import pytest

from c9hack import server
from c9hack.analysis import places


def strip(x0, x1, number):
    return {(x, y): number for x in range(x0, x1) for y in range(4)}


def label(zones, listed, casts=None):
    return places.label(zones, listed, places.nearest(set(zones), places.on_floor(listed, set(zones))), casts)


def place(name, cell, area="A"):
    return {"name": name, "area": area, "x": cell[0] * 150 + 75, "y": cell[1] * 150 + 75}


def test_a_zone_takes_the_name_of_the_place_that_covers_most_of_it():
    zones = strip(0, 10, 1) | strip(10, 20, 2)
    names, area = label(zones, [place("A Long", (4, 1)), place("Mid Top", (15, 1), "Mid")])
    assert names == {1: "A Long", 2: "Mid Top"} and area == {1: "A", 2: "Mid"}


def test_a_zone_split_between_two_places_names_both():
    names, _ = label(strip(0, 20, 1), [place("A Long", (4, 1)), place("A Site", (15, 1))])
    assert names == {1: "A Long / A Site"} or names == {1: "A Site / A Long"}


def test_two_zones_of_one_place_are_told_apart_by_where_they_look_on_screen():
    # x goes up the screen, so the zone with the larger x is the upper one
    names, _ = label(strip(0, 10, 1) | strip(10, 20, 2), [place("A Site", (10, 1))])
    assert names == {1: "A Site (map bottom)", 2: "A Site (map top)"}
    assert places.apart([(0, 0), (0, 9)]) == ["map left", "map right"]
    assert places.apart([(9, 0), (0, 0), (0, 9)]) == ["map top left", "map bottom left", "map bottom right"]


def test_names_go_by_walking_so_a_wall_keeps_places_apart():
    # Two rooms side by side, joined only at the far end. The square beside the wall belongs to its own room.
    floor = {(x, y) for x in range(20) for y in (0, 1, 3, 4)} | {(19, 2)}
    owner = places.nearest(floor, {"A Hall": (2, 0), "A Cave": (12, 4)})
    assert owner[8, 1] == "A Hall" and owner[8, 3] == "A Cave"


def test_a_place_that_misses_the_floor_is_left_out_and_a_spawn_uses_the_real_start():
    floor = set(strip(0, 10, 1))
    far, spawn = place("A Cave", (40, 1)), place("Attacker Spawn", (90, 1), "Attacker")
    assert places.on_map([far, spawn], floor, {}) == []
    assert places.on_map([far, spawn], floor, {"attack": [300, 300]}) == [spawn | {"x": 300, "y": 300}]


def test_a_map_without_a_list_keeps_its_zone_numbers():
    assert label(strip(0, 10, 1), []) == ({}, {})


@pytest.mark.parametrize("map_name", sorted(places.listed()))
def test_every_listed_place_is_complete_and_named_once(map_name):
    found = places.listed()[map_name]
    assert len({p["name"] for p in found}) == len(found)
    assert all(p["area"] in {"A", "B", "C", "Mid", "Attacker", "Defender"} and p["name"].startswith(p["area"]) for p in found)


def test_a_sentence_uses_the_place_name_and_keeps_a_number_it_does_not_know():
    assert places.named("cast from zone 2, not Zone 22", {2: "A Long"}) == "cast from A Long, not Zone 22"


def test_a_zone_is_named_for_where_casts_come_from_and_not_for_most_of_its_floor():
    # Most of the floor is A Ramps, but every cast came from the Mid Vent end.
    zones, listed = strip(0, 20, 1), [place("A Ramps", (8, 1)), place("Mid Vent", (19, 1), "Mid")]
    assert label(zones, listed)[0] == {1: "A Ramps"}
    names, area = label(zones, listed, {(19, 1): 50})
    assert names == {1: "Mid Vent"} and area == {1: "A"}


def test_a_habit_is_named_from_its_own_casts():
    owner = {(0, 0): "A Ramps", (1, 0): "A Ramps", (2, 0): "Mid Vent"}
    assert places.of_spots(owner, [[310, 10]] * 3 + [[10, 10]]) == "Mid Vent"
    assert places.of_spots(owner, [[310, 10]] * 3 + [[10, 10]] * 2) == "Mid Vent / A Ramps"
    assert places.of_spots(owner, [[900, 10]]) == "Mid Vent"  # just off the floor
    assert places.of_spots(owner, []) is None


def test_every_map_has_its_picture():
    art = Path(places.__file__).parents[1] / "static" / "riot"
    assert set(places.pictures()) == set(places.listed())
    for name, spot in places.pictures().items():
        assert (art / "maps" / f"{name}.png").read_bytes().startswith(b"\x89PNG")
        assert spot["width"] > 0 and spot["height"] > 0


def test_two_zones_in_one_place_keep_their_own_names():
    owner = {(0, 0): "C Lobby", (1, 0): "C Lobby", (9, 0): "A Site"}

    def habit(other):
        return {"tells": [{"zone": 10, "counter": "Go.", "answer": "Go.", "spots": [[10, 10, False]], "moved": [{"zone": 7, "spots": other}]}]}

    unique = {10: "C Lobby (map top)", 7: "C Lobby (map bottom)"}
    same, apart, typed = (server.name_habits(habit(spots), owner, named, unique)["tells"][0] for spots, named in
                          (([[160, 10]], {}), ([[1360, 10]], {}), ([[160, 10]], {7: "Cave"})))
    assert (same["place"], same["moved"][0]["place"]) == ("C Lobby (map top)", "C Lobby (map bottom)")
    assert (apart["place"], apart["moved"][0]["place"]) == ("C Lobby", "A Site")
    assert (typed["place"], typed["moved"][0]["place"]) == ("C Lobby", "Cave")


def test_two_habits_in_different_zones_never_share_a_name():
    owner = {(0, 0): "B Site", (1, 0): "B Site", (9, 0): "B Main"}

    def places_of(unique, *habits):
        tells = [{"zone": zone, "counter": "Go.", "answer": "Go.", "spots": [[x, 10, False]], "moved": []} for zone, x in habits]
        return [t["place"] for t in server.name_habits({"tells": tells}, owner, {}, unique)["tells"]]

    both = {1: "B Site (map bottom)", 2: "B Site (map top)"}
    assert places_of(both, (1, 10), (2, 160)) == ["B Site (map bottom)", "B Site (map top)"]
    assert places_of(both, (1, 10), (1, 160)) == ["B Site", "B Site"]  # one zone is one place
    assert places_of({1: "B Main", 2: "B Site (map top)"}, (1, 10), (2, 160)) == ["B Site", "B Site (map top)"]
    assert places_of({1: "B Main", 2: "B Link"}, (1, 10), (2, 160)) == ["B Site (map bottom)", "B Site (map top)"]  # told apart by their own casts


def test_a_plant_belongs_to_the_nearest_site_not_the_nearest_place():
    """On Lotus one corner of B Site is nearer to C Link, and 19 plants there were once counted as C."""
    lotus = places.site_of(places.listed()["lotus"])
    assert [lotus(x, y) for x, y in ((7000, -500), (6400, 700), (6700, -4300), (7700, 5600))] == ["B", "B", "C", "A"]
    assert places.site_of([]) is None


def test_every_map_lists_its_sites():
    for name, found in places.listed().items():
        assert {p["area"] for p in found if p["name"] == f"{p['area']} Site"} == set("ABC" if name in ("haven", "lotus") else "AB"), name


@pytest.mark.parametrize(("place", "said"), [("B Site", "Or hit A Site."), ("B Main", "Or hit A Site."), ("A Site", "Or hit B Site."), ("Mid Top", "Or hit another site."), (None, "Or hit another site."),
                                             ("A Site / B Site", "Or hit another site.")])
def test_a_counter_names_the_other_site_only_when_the_habits_own_site_is_known(place, said):
    known = [{"name": n, "area": n.split()[0]} for n in ("A Site", "B Site", "B Main", "Mid Top")]
    assert server.elsewhere("Or hit another site.", place, known) == said


def test_both_plans_name_the_other_site():
    known = [{"name": n, "area": n.split()[0]} for n in ("A Site", "B Site")]
    tell = {"zone": 1, "counter": "x", "answer": "x", "plans": {"safe": "Hit another site.", "risky": "Flash in, or hit another site."}, "spots": [[10, 10, False]], "moved": []}
    [named] = server.name_habits({"tells": [tell]}, {(0, 0): "A Site"}, {}, {}, known)["tells"]
    assert named["plans"] == {"safe": "Hit B Site.", "risky": "Flash in, or hit B Site."}
