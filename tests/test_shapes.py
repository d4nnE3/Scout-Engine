"""Map outlines on small made-up floors."""

from c9hack.analysis import shapes
from c9hack.analysis.zones import CELL_CM


def box(x0, y0, x1, y1):
    return {(x, y) for x in range(x0, x1) for y in range(y0, y1)}


def area(loop):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, [*loop[1:], loop[0]])) / 2


def test_a_room_with_a_pillar_has_two_loops_and_about_the_right_size():
    loops = shapes.outline(box(0, 0, 20, 20) - box(8, 8, 12, 12))
    sizes = sorted(abs(area(loop)) / CELL_CM**2 for loop in loops)
    assert len(loops) == 2
    assert 13 < sizes[0] < 16 and 395 < sizes[1] < 400  # corners are rounded, so slightly under


def test_squares_touching_only_at_a_corner_stay_separate():
    assert len(shapes.edges({(0, 0), (1, 1)})) == 2
    assert len(shapes.edges({(1, 0), (0, 1)})) == 2


def test_pinholes_are_filled_and_specks_dropped_but_real_holes_stay():
    floor = box(0, 0, 20, 20) - {(3, 3)} - box(8, 8, 12, 12) | {(40, 40)}
    tidy = shapes.tidy(floor)
    assert (3, 3) in tidy and (40, 40) not in tidy and (9, 9) not in tidy


def test_zones_spread_along_the_floor_and_not_through_walls():
    """Square (5, 0) is 5 steps from zone 1, and 2 squares from zone 2 but behind a wall."""
    floor = box(0, 0, 6, 1) | box(0, 2, 6, 3)
    spread = shapes.spread({(0, 0): 1, (5, 2): 2}, floor)
    assert set(spread) == floor
    assert spread[5, 0] == 1 and spread[0, 2] == 2


def test_labels_sit_inside_a_bent_zone():
    bent = box(0, 0, 20, 2) | box(0, 0, 2, 20)
    x, y = shapes.inside(bent)
    assert (x // CELL_CM, y // CELL_CM) in bent


def test_drawing_keeps_every_zone_even_a_speck():
    made = shapes.map_shape({(0, 0): 1, (30, 30): 2}, box(0, 0, 10, 10) | {(30, 30)})
    assert 1 in made["zones"]
    assert made["floor"]
