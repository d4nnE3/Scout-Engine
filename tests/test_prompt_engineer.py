"""The prompt-engineer skill's vote counting must not depend on a model getting it right."""

import importlib.util
from pathlib import Path

import pytest

PATH = Path(__file__).parents[1] / ".claude/skills/prompt-engineer/pe.py"
spec = importlib.util.spec_from_file_location("pe", PATH)
pe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pe)


def verdict(*rows):
    return {"pairs": [{"x": x, "y": y, "winner": w} for x, y, w in rows]}


def test_labels_map_back_to_the_right_prompt_when_order_swaps():
    key = {"c1-1": {"A": "old", "B": "new"}, "c1-2": {"A": "new", "B": "old"}}
    wins, flips, total = pe.tally(
        key, {"c1-1": verdict(("A", "B", "B")), "c1-2": verdict(("A", "B", "A"))}
    )
    assert (wins, flips, total) == ({("new", "old"): 1}, 0, 1)


def test_judge_who_always_picks_the_first_answer_counts_as_a_tie():
    key = {"c1-1": {"A": "old", "B": "new"}, "c1-2": {"A": "new", "B": "old"}}
    first = verdict(("A", "B", "A"))
    assert pe.tally(key, {"c1-1": first, "c1-2": first}) == ({}, 1, 1)


@pytest.mark.parametrize(
    "rows",
    [[("A", "B", "A")], [("A", "B", "Z"), ("A", "C", "A"), ("B", "C", "B")],
     [("A", "B", "A"), ("B", "A", "A"), ("A", "C", "A"), ("B", "C", "B")]],
)
def test_incomplete_or_invalid_verdicts_are_refused(rows):
    with pytest.raises(ValueError):
        pe.read_votes({"A": "p1", "B": "p2", "C": "p3"}, verdict(*rows))


def test_checks_beat_votes():
    wins = {("pretty", "correct"): 5}
    winner, _ = pe.pick(["pretty", "correct"], wins, {"pretty": 1, "correct": 0}, {"pretty": 1, "correct": 9})
    assert winner == "correct"


def test_no_clear_winner_keeps_the_current_prompt():
    winner, _ = pe.pick(["current", "p1"], {}, {"current": 0, "p1": 0}, {"current": 99, "p1": 1})
    assert winner == "current"


def test_fill_needs_every_slot_and_leaves_slots_inside_values_alone():
    assert pe.fill("{{A}}-{{B}}", {"A": "{{B}}", "B": "x"}) == "{{B}}-x"
    with pytest.raises(ValueError):
        pe.fill("no slot", {"A": "x"})
