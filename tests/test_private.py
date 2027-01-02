"""What a coach types: marks and notes. Who can read them, where they go, and what they may change. No real match data."""

import json
import re

import pytest

from c9hack import ai, private, server
from c9hack.analysis import marks, report
from tests.test_report import FACTS, NAMES, bullet
from tests.test_signin import GOOD, ask, gate, kept, quick  # noqa: F401 (fixtures)

CELLS = {(x, y): 1 if x < 5 else 2 for x in range(10) for y in range(10)}
HABIT = {"kind": "map", "needs": "viper", "action": "toxic-screen", "window": "setup", "who": ""}
NOTE = "Our secret wall break"
SAID = {"league": "gc-na-2026", "team": "7", "side": "defense", "map": "haven", "habit": {**HABIT, "zone": 1}, "call": "plan", "note": NOTE}


def tell(number, zone=1, verdict="held up", rounds=8, **more):
    return {"number": number, "first": number == 1, "key": HABIT, "zone": zone, "verdict": verdict, "doubt": None, "later": {"rounds": rounds, "of": 10}, **more}


def laid(tells, *said, cells=CELLS):
    return marks.lay_on(tells, [marks.made(SAID | x, CELLS) for x in said], cells)


def on(zone, **more):
    return {"habit": {**HABIT, "zone": zone}, **more}


# ---- who can read it

@pytest.fixture
def page(ask, gate, monkeypatch):  # noqa: F811
    """Post a mark and read back what Prep would be given, for one cookie."""
    monkeypatch.setattr(server.Answers, "ready", lambda self: self.zones.update(haven=CELLS))
    monkeypatch.setattr(server.Answers, "prep", lambda self, asked, mine=(): {"marks": mine})

    def read(cookie):
        return [m["note"] for m in ask("/api/prep?team=7&map=haven&side=defense", cookie=cookie)[1]["marks"]]
    return read


def test_the_account_keeps_its_marks_and_the_demo_never_sees_them(ask, gate, page, tmp_path):  # noqa: F811
    coach = kept(ask("/sign-up", "POST", GOOD)[2])
    assert ask("/api/mark", "POST", SAID, cookie=coach)[:2] == (200, {"mark": {"call": "plan", "note": NOTE}})
    demo = kept(ask("/demo", "POST")[2])
    assert (page(coach), page(demo)) == ([NOTE], [])
    assert ask("/api/mark", "POST", SAID | {"note": "Mine"}, cookie=demo)[0] == 200
    assert (page(coach), page(demo)) == ([NOTE], ["Mine"])
    assert "Mine" not in (tmp_path / private.FILE).read_text()
    assert ask("/api/delete-mine", "POST", cookie=demo)[0] == 200 and page(coach) == [NOTE]  # the demo cannot delete it either
    ask("/sign-out", "POST", cookie=coach)
    assert page(kept(ask("/sign-in", "POST", GOOD)[2])) == [NOTE]


def test_two_demos_never_see_each_other_and_signing_out_forgets(ask, page):  # noqa: F811
    one, two = (kept(ask("/demo", "POST")[2]) for _ in range(2))
    ask("/api/mark", "POST", SAID, cookie=one)
    assert (page(one), page(two)) == ([NOTE], [])
    ask("/sign-out", "POST", cookie=one)
    assert page(kept(ask("/demo", "POST")[2])) == []


@pytest.mark.parametrize("path", server.MINE)
def test_only_a_session_on_our_own_page_can_change_anything(ask, page, path):  # noqa: F811
    demo = kept(ask("/demo", "POST")[2])
    ask("/api/mark", "POST", SAID, cookie=demo)
    assert ask(path, "POST", SAID)[0] == 401
    assert ask(path, "POST", SAID | {"note": "x"}, cookie=demo, Origin="https://evil.example")[0] == 403
    assert ask(path, cookie=demo)[0] == 404 and page(demo) == [NOTE]


def test_the_file_is_for_this_computer_user_only_and_goes_when_deleted(ask, page, tmp_path):  # noqa: F811
    coach = kept(ask("/sign-up", "POST", GOOD)[2])
    ask("/api/mark", "POST", SAID, cookie=coach)
    file = tmp_path / private.FILE
    assert file.stat().st_mode & 0o077 == 0 and not file.with_suffix(".part").exists()
    assert ask("/api/delete-mine", "POST", cookie=coach)[1] == {"marked": 0, "rostered": 0} and not file.exists() and page(coach) == []


def test_a_damaged_file_is_explained_and_never_written_over(ask, page, tmp_path):  # noqa: F811
    coach, file = kept(ask("/sign-up", "POST", GOOD)[2]), tmp_path / private.FILE
    for text in ("{", "[]", '{"marks": 1}', '{"marks": ["secret words"]}'):
        file.write_text(text)
        for status, told, _ in (ask("/api/prep?team=7&map=haven&side=defense", cookie=coach), ask("/api/mark", "POST", SAID, cookie=coach)):
            assert status == 503 and private.FILE in told["fix"] and "secret" not in json.dumps(told)
        assert file.read_text() == text


def test_what_was_typed_is_in_no_log_and_no_error(ask, page, capfd):  # noqa: F811
    demo = kept(ask("/demo", "POST")[2])
    said = [SAID, SAID | {"note": NOTE * 30}, SAID | {"note": [NOTE]}, SAID | {"note": NOTE + "\ud800"}, SAID | {"call": NOTE}, SAID | {"map": NOTE}, SAID | {"team": [NOTE]}, SAID | {"league": NOTE},
            SAID | {"habit": NOTE}, SAID | on(99), SAID | on("1"), SAID | on(True), [NOTE], NOTE]
    answers = [ask("/api/mark", "POST", x, cookie=demo) for x in said] + [ask("/api/mark", "POST", '{"note": "' + NOTE, cookie=demo)]
    assert [a[0] for a in answers] == [200] + [400] * 6 + [404] + [400] * 7
    assert not any(NOTE in json.dumps(a[1]) for a in answers[1:]) and NOTE not in "".join(capfd.readouterr())


def test_marks_are_never_kept_with_the_shared_answers(ask, page, monkeypatch):  # noqa: F811
    leagues = []
    monkeypatch.setattr(server.Answers, "prep", lambda self, asked, mine=(): leagues.append(self) or {"marks": mine})
    demo = kept(ask("/demo", "POST")[2])
    ask("/api/mark", "POST", SAID, cookie=demo)
    assert page(demo) == [NOTE] and NOTE not in repr(leagues[0].kept)


def test_our_own_team_has_no_marks(ask, page):  # noqa: F811
    demo, ours = kept(ask("/demo", "POST")[2]), sorted(server.OUR_TEAMS)[0]
    assert ask("/api/mark", "POST", SAID | {"team": ours}, cookie=demo)[0] == 400


def test_a_league_and_its_copy_with_your_matches_share_marks(ask, page):  # noqa: F811
    demo = kept(ask("/demo", "POST")[2])
    ask("/api/mark", "POST", SAID | {"league": "gc-na-2026.mine"}, cookie=demo)
    assert page(demo) == [NOTE]


# ---- what a mark belongs to

def test_a_mark_survives_zones_being_numbered_again():
    again = {c: {1: 2, 2: 1}[z] for c, z in CELLS.items()}
    assert [t["mark"] for t in laid([tell(1, zone=1), tell(2, zone=2)], on(1))] == [{"call": "plan", "note": NOTE}, None]
    assert [t["mark"] for t in laid([tell(1, zone=1), tell(2, zone=2)], on(1), cells=again)] == [None, {"call": "plan", "note": NOTE}]


def test_a_mark_whose_place_is_gone_is_not_shown_on_another_habit():
    gone = {c: z for c, z in CELLS.items() if z == 2}
    assert [t["mark"] for t in laid([tell(1, zone=None), tell(2, zone=2)], on(1), cells=gone)] == [None, None]
    assert laid([tell(1, zone=None)], on(0), cells=gone)[0]["mark"]["call"] == "plan"  # a habit on any map has no place to lose


def test_the_point_kept_is_always_inside_its_zone():
    ring = {(x, y): 1 if x in (0, 8) or y in (0, 8) else 2 for x in range(9) for y in range(9)}
    assert all(marks.zone_of(ring, marks.point_in(ring, z)) == z for z in (1, 2))
    below = {(x, -3): 7 for x in range(-9, -4)}  # maps have negative positions too
    assert marks.zone_of(below, marks.point_in(below, 7)) == 7


def test_a_new_mark_takes_the_place_of_the_old_one_and_an_empty_one_removes_it():
    first, other = marks.made(SAID, CELLS), marks.made(SAID | on(2), CELLS)
    both = marks.put(marks.put([], first, CELLS), other, CELLS)
    changed = marks.put(both, marks.made(SAID | {"call": "skip"}, CELLS), CELLS)
    assert len(both) == 2 and [m["call"] for m in changed] == ["plan", "skip"]
    assert marks.put(changed, marks.made(SAID | {"call": "", "note": "  "}, CELLS), CELLS) == [other]
    assert len(marks.put([first], marks.made(SAID | {"map": "lotus"}, CELLS), CELLS)) == 2


# ---- what a mark may change

def test_a_mark_changes_what_leads_and_nothing_else():
    tells = [tell(1, zone=1), tell(2, zone=2, rounds=7), tell(3, zone=None, verdict="faded", rounds=1)]
    for said, first, order in (([on(3 - 3, call="plan")], [3], [3, 1, 2]), ([on(1, call="skip")], [2], [2, 3]), ([on(1, call="skip"), on(2, call="skip")], [], [3]),
                               ([on(1, call="", note="x")], [1], [1, 2, 3]), ([on(2), on(0)], [2, 3], [2, 3, 1])):
        found = laid(tells, *said)
        assert [t["number"] for t in found if t["first"]] == first and [t["number"] for t in marks.leading(found)] == order
        assert [{k: v for k, v in t.items() if k not in ("mark", "first")} for t in found] == [{k: v for k, v in t.items() if k != "first"} for t in tells]


REPORT_FACTS = [f | {"answer": "Break the wall, then hit another site.", "dependable": f["habit"] == 1} for f in FACTS]
SAID_BY_AI = {"evidence": [bullet()], "insight": [bullet("It may be planned.")],
              "recommendation": [bullet("Send two players in together.", ["e1", "e2"], "Hit it early"), bullet("Spend the time elsewhere.", ["e3"], "Less time on Prowler")]}


def plan(calls, by_ai=True):
    said = report.follow(SAID_BY_AI, REPORT_FACTS, "defense", calls, by_ai)
    assert report.check(said, REPORT_FACTS, NAMES) == [] and said["evidence"][:1] == SAID_BY_AI["evidence"]
    planned, counted = {n for n in calls if calls[n]["call"] == "plan"}, {f["habit"] for f in REPORT_FACTS for b in said["evidence"] if f["id"] in b["evidence"]}
    assert counted == {1} | planned  # a plan always has its counts in the evidence, once, and nothing else is added
    return report.with_calls(report.finish(said, REPORT_FACTS, NAMES, "T"), REPORT_FACTS, calls)[2]["bullets"]


def test_the_game_plan_starts_with_planned_habits_and_leaves_out_skipped_ones():
    told = plan({2: {"call": "plan", "note": "Ask Sam"}})
    assert [(b["label"], b["planned"], b["notes"]) for b in told] == [("Plan for leelee: Fade Prowler", True, ["Ask Sam"]), ("Hit it early", False, [])]
    assert told[0]["verdicts"] == ["faded"]  # the app still says what it thinks
    assert [b["label"] for b in plan({1: {"call": "skip", "note": "no"}})] == ["Less time on Prowler"]
    assert [b["label"] for b in plan({1: {"call": "plan", "note": ""}})][0] == "Hit it early"  # the AI's own words stay on a habit we would plan for too


def test_a_doubt_stays_beside_a_plan():
    doubted = [f | {"doubt": "Most teams do this too"} if f["habit"] == 2 else f for f in REPORT_FACTS]
    calls = {2: {"call": "plan", "note": ""}}
    said = report.finish(report.follow(SAID_BY_AI, doubted, "defense", calls, True), doubted, NAMES, "T")
    assert report.with_calls(said, doubted, calls)[2]["bullets"][0]["care"] == ["Most teams do this too"]


def test_the_ai_is_sent_the_same_words_with_marks_and_without(monkeypatch, tmp_path):
    sent = []
    monkeypatch.setenv("GEMINI_API_KEY", "a-key")
    monkeypatch.setattr(ai, "ask", lambda system, words, *_: sent.append(words) or SAID_BY_AI)
    app = server.Answers(tmp_path)
    app.zones = {"haven": CELLS}
    monkeypatch.setattr(app, "brief", lambda _: ({"team": "7", "map": "haven", "tells": [tell(1), tell(2, zone=2)]}, REPORT_FACTS, NAMES))
    monkeypatch.setattr(app, "about", lambda _: ("T", False))
    plain = app.ai_report({"side": "defense"})
    marked = app.ai_report({"side": "defense"}, [marks.made(SAID | on(2), CELLS)])
    assert len(sent) == 2 and sent[0] == sent[1] and NOTE not in json.dumps(marked["sent"]) + sent[1]
    assert NOTE in json.dumps(marked["sections"]) and plain["sections"] != marked["sections"]


def test_the_page_never_puts_what_was_typed_in_an_address():
    code = (server.STATIC / "marks.js").read_text()
    assert "URLSearchParams" not in code and "localStorage" not in code and not re.search(r"fetch\([^)]*note", code)
