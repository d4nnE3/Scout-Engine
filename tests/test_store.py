"""The database: what goes in, what is left out and why, and what is read again."""

import csv
import json
from compression import zstd

import duckdb
import pytest

from c9hack.cli import main
from c9hack.pipeline import store
from tests.feed import BLUE, RED, Feed

GAME_COLUMNS = (
    "series_id game_id game_number map patch started_at winner_team_id team1_id team1_name team1_score "
    "team2_id team2_name team2_score session session_valid"
).split()


@pytest.fixture
def folder(tmp_path):
    """Two made-up matches, each one map that Red wins 1-0."""
    (tmp_path / "val").mkdir(), (tmp_path / "meta").mkdir()
    write_sheets(tmp_path, [game("a"), game("b")])
    for sid in "ab":
        write_feed(tmp_path, sid)
    return tmp_path


def game(sid, **changes):
    row = dict(zip(GAME_COLUMNS, (sid, f"g-{sid}", 1, "testmap", "11", "2026-01-01T00:00:00Z", RED, RED, "Red", 1,
                                  BLUE, "Blue", 0, 1, True), strict=True))
    return row | changes


def write_sheets(folder, games):
    series = [
        {"series_id": s, "event": "Game Changers NA - Split 1 2026", "stage": "Groups",
         "scheduled_start": "2026-01-01T00:00:00Z", "teams": "Red vs Blue", "file": f"val/{name(s)}",
         "ability_supplement": ""}
        for s in dict.fromkeys(g["series_id"] for g in games)
    ]
    for path, rows in (("val/series.csv", series), ("meta/games.csv", games)):
        with open(folder / path, "w", newline="") as f:
            out = csv.DictWriter(f, rows[0])
            out.writeheader(), out.writerows(rows)


def name(sid):
    return f"events_{sid}_grid.jsonl.zst"


def write_feed(folder, sid, casts=1):
    feed = Feed(game=f"g-{sid}")
    feed.start(1, 0), feed.live(1, 30)
    for i in range(casts):
        feed.cast("2", "trapwire", 31 + i)
    feed.won(1, RED, 60)
    with zstd.open(folder / "val" / name(sid), "wt") as f:
        f.writelines(json.dumps(line) + "\n" for line in feed.lines)


def ask(folder, sql):
    with duckdb.connect(folder / "db", read_only=True) as db:
        return db.execute(sql).fetchall()


def update(folder):
    return store.build_store(folder, folder / "db")


def everything(folder):
    return {t: ask(folder, f"SELECT * FROM {t} ORDER BY ALL") for t in store.TABLES}


def test_a_second_build_reads_nothing_and_changes_nothing(folder):
    assert update(folder) == ["a", "b"]
    before = everything(folder)
    assert update(folder) == [] and everything(folder) == before
    assert len(before["rounds"]) == len(before["casts"]) == 2 and all("no ability supplement" in why for *_, why in before["skipped"])


def test_a_league_reads_only_its_own_matches(folder, tmp_path):
    other = store.League("gc-br-2026", "Game Changers BR", "2026")
    assert store.build_store(folder, tmp_path / "br.duckdb", other) == []
    assert sorted(store.build_store(folder, tmp_path / "na.duckdb")) == ["a", "b"]


def test_only_a_changed_feed_is_read_again(folder):
    update(folder)
    write_feed(folder, "b", casts=3)
    assert update(folder) == ["b"]
    assert ask(folder, "SELECT series_id, count(*) FROM casts GROUP BY 1 ORDER BY 1") == [("a", 1), ("b", 3)]


def test_a_changed_sheet_row_or_new_code_is_read_again(folder, monkeypatch):
    update(folder)
    write_sheets(folder, [game("a", patch="12"), game("b")])
    assert update(folder) == ["a"]
    monkeypatch.setattr(store, "code_key", lambda: "new code")
    assert update(folder) == ["a", "b"]


def test_a_match_removed_from_the_sheets_is_removed_here(folder):
    update(folder)
    write_sheets(folder, [game("a")])
    assert update(folder) == []
    assert ask(folder, "SELECT DISTINCT series_id FROM casts") == [("a",)]


def test_invalid_match_is_reported_not_used(folder):
    write_sheets(folder, [game("a", session_valid=False), game("b")])
    update(folder)
    assert ask(folder, "SELECT DISTINCT series_id FROM rounds") == [("b",)]
    assert "- a Red vs Blue (2026-01-01): GRID marked all 1 maps invalid" in store.report(folder / "db")


def test_a_map_whose_score_disagrees_is_left_out_and_reported(folder):
    write_sheets(folder, [game("a", team2_score=1), game("b")])
    update(folder)
    assert ask(folder, "SELECT DISTINCT series_id FROM casts") == [("b",)]
    assert ask(folder, "SELECT what, game_id FROM skipped WHERE what = 'map'") == [("map", "g-a")]
    text = store.report(folder / "db")
    assert "Used 1 of 2 matches" in text and "games.csv says" in text and "see below" in text


def test_a_map_in_the_feed_but_not_in_the_sheet_is_reported(folder):
    """Renaming the sheet's row leaves the feed's own map unlisted."""
    write_sheets(folder, [game("a", game_id="other"), game("b")])
    update(folder)
    assert ("g-a", "1 rounds in the feed, but games.csv does not list this map") in ask(
        folder, "SELECT game_id, why FROM skipped")


def test_a_missing_supplement_is_reported_and_a_damaged_one_is_named(folder):
    update(folder)
    assert "a Red vs Blue: no ability supplement" in store.report(folder / "db")
    (folder / "val-ability-supplements").mkdir()
    (folder / "val-ability-supplements" / "a.jsonl.zst").write_bytes(b"not zstd")
    store.build_store(folder, folder / "fresh")
    assert "could not read val-ability-supplements/a.jsonl.zst" in store.report(folder / "fresh")


def test_a_data_copy_without_meta_says_how_to_get_it(folder, monkeypatch):
    (folder / "meta" / "games.csv").unlink()
    monkeypatch.setenv("STL_DATA_DIR", str(folder))
    monkeypatch.setattr("sys.argv", ["c9hack", "build"])
    with pytest.raises(SystemExit, match="git sparse-checkout add meta"):
        main()


def test_a_damaged_database_says_what_to_do(folder, monkeypatch):
    (folder / "matches.duckdb").write_bytes(b"not a database" * 1000)
    monkeypatch.setattr("c9hack.cli.DERIVED", folder)
    monkeypatch.setenv("STL_DATA_DIR", str(folder))
    monkeypatch.setattr("sys.argv", ["c9hack", "build"])
    with pytest.raises(SystemExit, match="delete the file and build again"):
        main()


def test_missing_and_damaged_feeds_do_not_stop_the_others(folder):
    (folder / "val" / name("a")).unlink()
    update(folder)
    assert ask(folder, "SELECT series_id, why FROM skipped WHERE what = 'match'") == [("a", f"feed file missing: val/{name('a')}")]
    (folder / "val" / name("a")).write_bytes(b"not zstd")
    assert update(folder) == ["a"]
    assert ask(folder, "SELECT why FROM skipped WHERE what = 'match'")[0][0].startswith(f"could not read val/{name('a')}: ")
    assert update(folder) == ["a"]  # tried again each time until it works
    write_feed(folder, "a")
    assert update(folder) == ["a"] and ask(folder, "SELECT * FROM skipped WHERE what = 'match'") == []


def test_stopping_part_way_leaves_no_half_match(folder, monkeypatch):
    insert, calls = store._insert, []

    def stop_on_second(db, rows):
        insert(db, rows)
        calls.append(1)
        if len(calls) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(store, "_insert", stop_on_second)
    with pytest.raises(KeyboardInterrupt):
        update(folder)
    monkeypatch.undo()
    for table in ("matches", "rounds", "casts"):
        assert ask(folder, f"SELECT DISTINCT series_id FROM {table}") == [("a",)]
    assert update(folder) == ["b"]


# --- the real matches -------------------------------------------------------------------------


@pytest.fixture(scope="module")
def built(data, tmp_path_factory):
    """All of Game Changers NA 2026, about 12 seconds."""
    folder = tmp_path_factory.mktemp("built")
    store.build_store(data, folder / "db")
    return folder


def test_real_scope_and_skips(built):
    assert ask(built, "SELECT count(*), count(*) FILTER (used) FROM matches") == [(82, 76)]
    assert ask(built, "SELECT count(*) FROM games") == [(176,)] and ask(built, "SELECT count(*) FROM rounds") == [(3587,)]
    skipped = ask(built, "SELECT what, series_id FROM skipped WHERE what <> 'detail' ORDER BY 2")
    assert skipped == [("match", s) for s in ("2888824", "2888825", "2888834", "2888835", "2934532", "2934546")]


def test_real_unnamed_plants_and_taken_back_rounds_are_reported(built):
    assert ask(built, "SELECT series_id, count(*) FROM rounds WHERE planted AND plant_x IS NULL GROUP BY 1 ORDER BY 1") == [
        ("2934527", 18), ("2934544", 4)]
    text = store.report(built / "db")
    for sid in ("2934525", "2934571"):
        assert any(sid in line and "round 14 had been won" in line for line in text.splitlines())


def test_real_scores_equal_the_sheet(built, data):
    with open(data / "meta" / "games.csv", newline="") as f:
        sheet = {(g["game_id"], g[f"team{i}_id"]): int(g[f"team{i}_score"]) for g in csv.DictReader(f) for i in "12"}
    ours = ask(built, "SELECT t.game_id, t.team_id, count(r.round) FROM teams t LEFT JOIN rounds r "
                      "ON r.game_id = t.game_id AND r.winner = t.team_id GROUP BY ALL")
    assert len(ours) == 352 and all(sheet[game, team] == wins for game, team, wins in ours)


def test_real_match_sides_casts_and_operators(built):
    where = "WHERE series_id = '2972936'"
    assert ask(built, f"SELECT phase, count(*) FROM casts {where} GROUP BY 1 ORDER BY 1") == [
        ("after", 11), ("live", 1511), ("setup", 454)]
    assert ask(built, f"SELECT side, count(*) FROM round_teams JOIN games USING (series_id, game_id) {where} "
                      "AND map = 'abyss' AND team_id = '57787' GROUP BY 1 ORDER BY 1") == [("attacker", 9), ("defender", 12)]
    assert ask(built, f"SELECT count(*) FROM holds {where} AND weapon = 'operator'") == [(18,)]


def test_real_rounds_have_five_players_and_two_sides(built):
    assert ask(built, "SELECT DISTINCT count(*) FROM round_players GROUP BY game_id, round, team_id") == [(5,)]
    assert ask(built, "SELECT DISTINCT count(DISTINCT side) FROM round_teams GROUP BY game_id, round") == [(2,)]
