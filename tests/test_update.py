"""Getting newer data: it asks first, it only adds, and it stops when the person's own copy differs."""

import subprocess

import pytest

from c9hack import cli
from c9hack.pipeline import update


def git(folder, *words):
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *words], check=True, capture_output=True)


def publish(folder, name, text):
    (folder / name).parent.mkdir(exist_ok=True)
    (folder / name).write_text(text)
    git(folder, "add", name), git(folder, "commit", "-m", name)


@pytest.fixture
def copies(tmp_path):
    """The organizers' folder, and the person's copy of it."""
    theirs, ours = tmp_path / "theirs", tmp_path / "ours"
    theirs.mkdir()
    git(theirs, "init", "-b", "main")
    publish(theirs, "val/series.csv", "a"), publish(theirs, "val/one.zst", "12345678"), publish(theirs, "meta/games.csv", "a")
    git(tmp_path, "clone", str(theirs), str(ours))
    return theirs, ours


def test_nothing_new(copies):
    assert update.look(copies[1]) == []


def test_looking_changes_nothing_and_taking_adds_the_files(copies):
    theirs, ours = copies
    publish(theirs, "val/two.zst", "x"), publish(theirs, "README.md", "x"), publish(theirs, "meta/games.csv", "b")
    files = update.look(ours)
    assert sorted(files) == ["meta/games.csv", "val/two.zst"] and not (ours / "val/two.zst").exists()
    assert update.size(ours, files) == 8  # one new feed, as big as the one already here
    update.take(ours)
    assert (ours / "val/two.zst").read_text() == "x" and update.look(ours) == []


def test_an_edited_file_is_never_overwritten(copies):
    theirs, ours = copies
    publish(theirs, "meta/games.csv", "new")
    (ours / "meta/games.csv").write_text("mine")
    update.look(ours)
    with pytest.raises(update.CannotUpdate, match="did not work"):
        update.take(ours)
    assert (ours / "meta/games.csv").read_text() == "mine"


def test_a_copy_with_its_own_commits_is_left_alone(copies):
    theirs, ours = copies
    publish(theirs, "val/two.zst", "x"), publish(ours, "val/mine.zst", "x")
    with pytest.raises(update.CannotUpdate, match="its own commits"):
        update.look(ours)


def test_a_folder_not_made_with_git_is_explained(tmp_path):
    with pytest.raises(update.CannotUpdate, match="not copied with git"):
        update.look(tmp_path)


@pytest.mark.parametrize("answers", [[], ["n"], ["y", "n"]])
def test_nothing_is_downloaded_without_a_yes(copies, monkeypatch, answers):
    theirs, ours = copies
    publish(theirs, "val/two.zst", "x")
    said = iter(answers)

    def answer(_):
        try:
            return next(said)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", answer)
    monkeypatch.setattr(cli, "data_dir", lambda: ours)
    monkeypatch.setattr("sys.argv", ["c9hack", "update"])
    with pytest.raises(SystemExit, match="Nothing was"):
        cli.main()
    assert not (ours / "val/two.zst").exists()
