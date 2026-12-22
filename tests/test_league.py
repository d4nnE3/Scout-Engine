"""Reads all 82 Game Changers NA 2026 feeds, about 15 seconds."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from c9hack.config import data_dir
from c9hack.pipeline.match import read_match
from c9hack.pipeline.sheets import games_in_event, read_sheet


def _wins(series_id):
    match = read_match(data_dir(), series_id)
    numbers = Counter((r.game_id, r.number) for r in match.rounds)
    return Counter((r.game_id, r.winner) for r in match.rounds), max(numbers.values()), match.warnings


def test_scores_match_the_sheet_on_every_map(data):
    games = games_in_event(
        read_sheet(data, "meta/games.csv"), read_sheet(data, "val/series.csv"), "Game Changers NA", "2026"
    )
    expected = Counter()
    for g in games:
        for i in (1, 2):
            expected[g["game_id"], g[f"team{i}_id"]] = int(g[f"team{i}_score"])
    found = Counter()
    with ProcessPoolExecutor() as pool:
        for wins, repeats, warnings in pool.map(_wins, sorted({g["series_id"] for g in games})):
            assert repeats == 1 and warnings == []
            found += wins
    assert len(games) == 196
    assert found == +expected
