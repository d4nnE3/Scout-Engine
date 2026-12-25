"""The AI notes: general advice that ships with the app. They must fit every habit, and may never look like something we counted."""

import csv
import re

import pytest

from c9hack.analysis import library
from c9hack.analysis.abilities import GROUP_OF
from c9hack.analysis.report import claims

ACTIONS = [*GROUP_OF, *library.WEAPONS]
WINDOWS = ("setup", "0-20s", "20-40s", "40s+", "start")
SIDES = ("attack", "defense")


def words():
    found = library.notes()
    return [*found["ability"].values(), *(rule[part] for rule in found["when"] for part in ("watch", "practise"))]


@pytest.mark.parametrize("action", ACTIONS)
def test_every_habit_has_a_note(action):
    for side in SIDES:
        for window in WINDOWS[:4] if action in GROUP_OF else WINDOWS:
            assert set(library.note(action, window, side)) == {"about", "watch", "practise"}


def test_every_rule_is_used():
    used = {library.note(a, w, s)["watch"] for a in ACTIONS for w in (WINDOWS[:4] if a in GROUP_OF else WINDOWS) for s in SIDES}
    assert used == {rule["watch"] for rule in library.notes()["when"]}


@pytest.mark.parametrize("text", words())
def test_a_note_never_sounds_counted(text):
    """The report's own rules: no counts, in digits or words, and nothing the data cannot show, such as where an ability landed."""
    assert claims("recommendation", text) == []


def test_what_to_watch_for_is_a_reading_not_a_fact():
    for rule in library.notes()["when"]:
        assert re.search(r"\b(may|can|could)\b", rule["watch"]), rule["watch"]
        assert not re.search(r"\bThey (want|are|plan|think|need)\b", rule["watch"]), f"a motive told as a fact: {rule['watch']}"


def test_the_side_changes_the_advice():
    """We once gave the attackers' advice to defenders. The team with the habit attacks here, so the reader is defending."""
    for action in ACTIONS:
        window = "setup" if action in GROUP_OF else "start"
        mine, theirs = (library.note(action, window, side) for side in SIDES)
        assert mine["about"] == theirs["about"] and mine["watch"] != theirs["watch"] and mine["practise"] != theirs["practise"]


def test_advice_fits_the_ability_it_is_joined_to():
    """A critic found each of these: general advice that was wrong for one ability in its group."""
    said = lambda a, w, s: library.note(a, w, s)["practise"].lower()  # noqa: E731
    for window in WINDOWS[:4]:
        for side in SIDES:
            assert "wall" in said("barrier-orb", window, side) and "defus" not in said("barrier-orb", window, side)
    for hidden in ("cyber-cage", "nanoswarm", "razorvine", "shear"):  # their owner sets them off, or nobody can see them
        assert not re.search(r"\b(breaks?|sets? off|see)\b", said(hidden, "setup", "defense"))
    for harmful in ("wingman", "boom-bot", "trailblazer", "prowler"):
        assert "to it on purpose" not in said(harmful, "setup", "defense")
    for window in ("setup", "40s+"):  # turning away does not stop these two
        assert "mov" in said("paranoia", window, "attack") and "mov" in said("dizzy", window, "attack")
    for gas in ("poison-cloud", "toxic-screen", "blaze"):
        assert re.search("drains|hurts", library.note(gas, "setup", "defense")["about"]) and "defusing inside" not in said(gas, "40s+", "attack")


def test_a_missing_file_is_named(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "FOLDER", tmp_path)
    library.notes.cache_clear()
    with pytest.raises(ValueError, match="notes.toml is missing"):
        library.notes()


def test_no_note_names_a_team_or_a_player(data):
    said = " ".join(words())
    known = set()
    for sheet, columns in (("rosters.csv", ("team_name", "player_name")), ("games.csv", ("team1_name", "team2_name"))):
        with (data / "meta" / sheet).open(encoding="utf-8") as file:
            known |= {row[c] for row in csv.DictReader(file) for c in columns if row[c]}
    assert len(known) > 100  # the columns were found
    ordinary = {w for w in known if w.islower() and w.isalpha()} | {"Viper", "Fire"}  # players are called "angle", or like an agent
    assert not [n for n in known - ordinary if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", said)]


@pytest.mark.parametrize(("file", "why"), [
    ('[ability]\nhaunt = "They do it in 9 rounds."', "may not hold a number"), ('[ability]\nhaunt = ""', "one or two sentences"),
    ('[ability]\nhuant = "An eye."', "no ability called 'huant'"), (f'[ability]\nhaunt = "{"long " * 40}"', "up to 160"),
    ('[[when]]\nsied = ["attack"]\nwatch = "It may."\npractise = "A drill."', "unknown word 'sied'"), ('[[when]]\nwatch = "It may."', "has no practise"), ('[note]', "unknown word 'note'"),
])
def test_a_mistake_in_the_file_is_named(tmp_path, monkeypatch, file, why):
    (tmp_path / "notes.toml").write_text(file)
    monkeypatch.setattr(library, "FOLDER", tmp_path)
    library.notes.cache_clear()
    try:
        with pytest.raises(ValueError, match=why):
            library.notes()
    finally:
        library.notes.cache_clear()
