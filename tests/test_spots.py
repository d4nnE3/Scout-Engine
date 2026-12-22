import re
from types import SimpleNamespace

import pytest

from c9hack.analysis.spot_map import evidence_note, render, when
from c9hack.analysis.spots import (
    Spot,
    busiest_per_square,
    find_spots,
    middle_half,
    rounds_with_neighbours,
    side_rounds,
    square_of,
    usable_casts,
)
from c9hack.cli import safe_name
from c9hack.pipeline.match import build, near_map, read_match
from tests.feed import BLUE, RED, Feed


def three_rounds():
    """Blue's Cypher: 3 casts in round 1, 1 in round 2, none in round 3."""
    feed = Feed()
    for n, casts in ((1, 3), (2, 1), (3, 0)):
        t = n * 100
        feed.start(n, t), feed.live(n, t + 30)
        for i in range(casts):
            feed.cast("2", "cyber-cage", t + 40 + i)
        feed.won(n, RED, t + 80)
        feed.cast("2", "cyber-cage", t + 81)  # after the round: never counted
    return build("s", feed.lines, {}, with_ground=True)


def spots_for(match):
    rounds = side_rounds(match.rounds, "testmap", BLUE, "defender")
    return find_spots(usable_casts(match.casts, "testmap", BLUE, "defender"), rounds, BLUE)


def test_a_round_counts_once_however_many_casts():
    (spot,) = spots_for(three_rounds())
    assert spot.rounds == (1, 2)
    assert len(spot.casts) == 4
    assert spot.eligible == (1, 2, 3)


def test_setup_and_live_casts_are_separate_spots():
    feed = Feed()
    for n, cast_at in ((1, 10), (2, 42)):  # live starts at 30
        feed.start(n, n * 100)
        if cast_at < 30:
            feed.cast("2", "trapwire", n * 100 + cast_at)
        feed.live(n, n * 100 + 30)
        if cast_at > 30:
            feed.cast("2", "trapwire", n * 100 + cast_at)
        feed.won(n, RED, n * 100 + 80)
    spots = spots_for(build("s", feed.lines, {}))
    assert [(s.phase, s.rounds) for s in spots] == [("live", (2,)), ("setup", (1,))]
    assert [when(s) for s in spots] == ["12s into the round", "20s before the round went live"]


def test_touching_squares_are_pooled_by_round_not_added():
    def spot(square, rounds, phase="live"):
        casts = tuple(SimpleNamespace(round=n) for n in rounds)
        return Spot("stars", "astra", square, phase, casts, tuple(range(1, 13)))

    a, b = spot((0, 0), (1, 2)), spot((1, 0), (2, 3))
    far, setup = spot((2, 0), (9,)), spot((0, 1), (8,), "setup")
    assert rounds_with_neighbours(a, [a, b, far, setup]) == (1, 2, 3)


def test_only_the_asked_side_is_counted():
    match = three_rounds()
    assert side_rounds(match.rounds, "testmap", BLUE, "attacker") == []
    assert usable_casts(match.casts, "testmap", BLUE, "attacker") == []


def test_different_abilities_in_one_square_are_not_added_together():
    feed = Feed()
    for n, ability in ((1, "trapwire"), (2, "trapwire"), (3, "spycam")):
        feed.start(n, n * 100), feed.live(n, n * 100 + 30), feed.cast("2", ability, n * 100 + 40)
        feed.won(n, RED, n * 100 + 80)
    spots = spots_for(build("s", feed.lines, {}))
    assert [(s.ability, len(s.rounds)) for s in spots] == [("trapwire", 2), ("spycam", 1)]
    assert [s.ability for s in busiest_per_square(spots).values()] == ["trapwire"]


def test_squares_work_below_zero():
    assert square_of(-1, 0) == (-1, 0) and square_of(799, 800) == (0, 1)


def test_time_labels():
    assert middle_half([5, 1]) == (1, 5)
    assert middle_half([0, 10, 20, 30, 40]) == (10, 30)


def test_thin_data_is_labelled():
    assert evidence_note(9)[0] == "Thin evidence"
    assert evidence_note(10)[0] == "One match only"


def test_page_shows_counts_with_totals_and_careful_words():
    feed = Feed()
    for n in (1, 2, 3, 4):
        feed.start(n, n * 100), feed.live(n, n * 100 + 30)
        if n < 4:  # two casts a round, in three of four rounds
            feed.cast("2", "cyber-cage", n * 100 + 40), feed.cast("2", "cyber-cage", n * 100 + 41)
        feed.won(n, RED, n * 100 + 80)
    page = render(build("s", feed.lines, {}, with_ground=True), "testmap", BLUE, "defender")
    assert "<b>3/4</b> rounds, 6 casts" in page
    text = re.sub(r"<(style|script)>.*?</\1>|<[^>]+>", " ", page, flags=re.DOTALL).lower()
    assert not re.search(r"bought|landed|purchase|%", text)
    assert "http" not in page  # nothing is fetched or sent


def test_operator_is_described_as_held():
    page = render(three_rounds(), "testmap", RED, "attacker")
    assert "Operator held at round start: <b>3/3 rounds</b> (player1)" in page


def test_unknown_choice_is_refused():
    with pytest.raises(ValueError, match="No defense rounds"):
        render(three_rounds(), "testmap", "nobody", "defender")


def test_agent_ids_with_a_slash_are_safe_in_file_names():
    assert safe_name("2972936", "abyss", "kay/o") == "2972936-abyss-kay_o"


def test_page_names_rounds_it_did_not_count():
    feed = Feed()
    feed.start(1, 0), feed.live(1, 30), feed.won(1, RED, 60)
    feed.start(2, 70), feed.live(2, 100)
    page = render(build("s", feed.lines, {}, with_ground=True), "testmap", BLUE, "defender")
    assert "nobody won them: round 2." in page and "1 round, 1 map" in page


def test_every_badge_is_drawn_after_every_square_so_it_can_be_clicked():
    feed = Feed()
    for n in (1, 2, 3):
        feed.start(n, n * 100), feed.live(n, n * 100 + 30)
        feed.cast("2", "trapwire", n * 100 + 40), feed.cast("2", "spycam", n * 100 + 41)
        feed.won(n, RED, n * 100 + 80)
    page = render(build("s", feed.lines, {}, with_ground=True), "testmap", BLUE, "defender")
    svg = page[page.index("<svg") : page.index("</svg>")]
    assert svg.count('class="tag"') == 2
    assert svg.index('class="tag"') > svg.rindex("<rect")


def drawn_outside(page):
    """Shapes that fall outside the visible drawing."""
    svg = page[page.index("<svg") : page.index("</svg>")]
    width, height = (float(v) for v in re.search(r'viewBox="0 0 (\S+) (\S+)"', svg).groups())
    boxes = [
        (float(x), float(y), float(x) + float(w), float(y) + float(h))
        for x, y, w, h in re.findall(r'x="(\S+)" y="(\S+)" width="(\S+)" height="(\S+)"', svg)
    ]
    for x, y, r in re.findall(r'cx="(\S+)" cy="(\S+)" r="(\S+)"', svg):
        x, y, r = float(x), float(y), float(r)
        boxes.append((x - r, y - r, x + r, y + r))
    return [b for b in boxes if b[0] < 0 or b[1] < 0 or b[2] > width or b[3] > height]


@pytest.mark.parametrize(
    ("series", "map_name", "team", "side"),
    [
        ("2972893", "summit", "3429", "defender"),  # play goes past the feed's own bounds
        ("2813086", "pearl", "3686", "defender"),  # a top spot on the edge of the map
        ("2934538", "haven", "52324", "defender"),  # stray positions far away
    ],
)
def test_everything_drawn_is_visible(data, series, map_name, team, side):
    match = read_match(data, series, with_ground=True)
    page = render(match, map_name, team, side)
    assert drawn_outside(page) == []
    x0, y0, x1, y1 = next(r.bounds for r in match.rounds if r.map == map_name)
    width, height = (float(v) for v in re.search(r'viewBox="0 0 (\S+) (\S+)"', page).groups())
    assert width < 1.5 * (y1 - y0) and height < 1.5 * (x1 - x0)


def test_low_rate_data_is_labelled():
    page = render(three_rounds(), "testmap", BLUE, "defender", low_rate=True)
    assert "sampled once a second" in page
    assert "sampled once a second" not in render(three_rounds(), "testmap", BLUE, "defender")


def test_near_map_keeps_play_just_past_the_bounds_and_drops_strays():
    bounds = (-6000, -6000, 6000, 6000)
    assert near_map({(0, 0), (0, 53), (-334, 0)}, bounds) == {(0, 0), (0, 53)}
