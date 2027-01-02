"""What `build` says at the start, and what it does when the app has a database open."""

import sys
from types import SimpleNamespace

import duckdb
import pytest

from c9hack import cli
from c9hack.pipeline.leagues import DEFAULT, LEAGUES

LOCKED = 'IO Error: Could not set lock on file "matches.duckdb": Conflicting lock is held in python'


@pytest.fixture
def building(tmp_path, monkeypatch):
    """Every league has one match, and the default league's database is open somewhere else."""
    def build_store(data, path, league):
        if league is DEFAULT:
            raise duckdb.IOException(LOCKED)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
        (path.parent / "held-up.json").write_text("{}")
        return []

    monkeypatch.setattr(cli, "DERIVED", tmp_path)
    monkeypatch.setattr(cli, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(cli, "read_sheet", lambda data, name: [{"event": f"{x.region} - Split 1 {x.year}"} for x in LEAGUES])
    monkeypatch.setattr(cli, "build_store", build_store)
    monkeypatch.setattr(cli, "report", lambda path, league: f"# {league.name}\n\nUsed 1 of 1 matches.\n\n## Fifty more lines\n")
    monkeypatch.setattr(cli, "saved", lambda folder: {"usual": {}, "risk": {}})
    monkeypatch.setattr(cli, "Answers", lambda folder, league: SimpleNamespace(test_board=lambda: tested.append((folder, league.id))))
    return tmp_path


tested = []  # the folder and league of each board test that was asked for


def test_building_every_league_goes_on_when_the_app_has_one_open(building, capsys):
    cli.build(SimpleNamespace(all=True))
    said = capsys.readouterr().out
    assert f"Skipped {DEFAULT.name}" in said and "delete" not in said
    assert all(f"{x.name}: reading 1 matches" in said for x in LEAGUES)
    assert said.count("Used 1 of 1 matches.") == len(LEAGUES) - 1 and "Fifty more lines" not in said


def test_a_board_test_from_before_the_slider_is_run_again_in_the_folder_being_built(building, monkeypatch):
    tested.clear()
    cli.build(SimpleNamespace(all=True))
    assert tested == []  # nothing new was read, and every league has its scores
    monkeypatch.setattr(cli, "saved", lambda folder: {"usual": {}})
    cli.build(SimpleNamespace(all=True))
    assert set(tested) == {(building, x.id) for x in LEAGUES if x is not DEFAULT}


def test_building_the_league_the_app_has_open_says_to_stop_the_app(building):
    with pytest.raises(SystemExit) as stopped:
        cli.build(SimpleNamespace(all=False, league=DEFAULT.id))
    assert "Stop the app" in str(stopped.value) and "delete" not in str(stopped.value)


@pytest.mark.skipif(sys.platform == "win32", reason="words differ there")
def test_our_words_for_a_lock_fit_what_duckdb_says(tmp_path):
    """The real message, from two programs opening one file."""
    import subprocess

    file = tmp_path / "x.duckdb"
    holder = duckdb.connect(str(file))
    other = subprocess.run([sys.executable, "-c", f"import duckdb; duckdb.connect({str(file)!r})"], capture_output=True, text=True)
    holder.close()
    assert "lock on file" in other.stderr
