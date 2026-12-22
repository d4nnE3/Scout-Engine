import re

import pytest

from c9hack.config import DataMissing, data_dir
from c9hack.pipeline.sheets import (
    composition,
    games_in_event,
    lineups,
    read_sheet,
    valid_games,
)
from c9hack.pipeline.study import (
    common_comp_shares,
    run_study,
    team_map_counts,
    to_markdown,
)


def roster(game, team, player, agent, status="active"):
    return {
        "game_id": game,
        "session": "1",
        "team_id": team,
        "player_id": player,
        "character_id": agent,
        "participation_status": status,
    }


def test_substitutes_are_not_in_the_composition():
    rows = [roster("g", "t", "1", "kay/o"), roster("g", "t", "2", "jett", "inactive")]
    assert composition(lineups(rows)[("g", "1"), "t"]) == {"kay/o"}


def test_invalid_maps_are_dropped():
    games = [{"game_id": "a", "session_valid": "True"}, {"game_id": "b", "session_valid": "False"}]
    assert [g["game_id"] for g in valid_games(games)] == ["a"]


def test_event_filter_does_not_mix_regions_or_years():
    series = [
        {"series_id": "1", "event": "Game Changers NA - Split 1 2026"},
        {"series_id": "2", "event": "Game Changers NA - Split 1 2025"},
        {"series_id": "3", "event": "Game Changers LATAM - Split 1 2026"},
    ]
    games = [{"series_id": s} for s in "123"]
    assert games_in_event(games, series, "Game Changers NA", "2026") == [{"series_id": "1"}]


def test_team_map_counts_and_common_comp():
    games = [
        {"game_id": g, "session": "1", "map": "haven", "team1_id": "t", "team2_id": o}
        for g, o in (("a", "x"), ("b", "y"), ("c", "z"))
    ]
    assert team_map_counts(games)["t", "haven"] == 3
    rosters = [roster(g, "t", "1", agent) for g, agent in (("a", "jett"), ("b", "jett"), ("c", "raze"))]
    assert common_comp_shares(games, rosters) == [2 / 3]


def test_real_study_matches_the_build_prompt(data):
    findings = run_study(data)
    assert [f.label for f in findings if not f.matches] == []


def test_study_file_holds_totals_only(data):
    text = to_markdown(run_study(data))
    ids = {g["game_id"] for g in read_sheet(data, "meta/games.csv")}
    assert not ids & set(re.findall(r"[0-9a-f-]{36}", text))
    assert len(text.splitlines()) < 60


def test_missing_data_folder_says_how_to_fix_it(monkeypatch, tmp_path):
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path))
    with pytest.raises(DataMissing, match="git clone"):
        data_dir()
