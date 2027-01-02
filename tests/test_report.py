"""The coaching report: nothing on it may be a number we did not count, whoever wrote the words."""

import io
import json
from copy import deepcopy
from urllib.error import HTTPError, URLError

import pytest

from c9hack import ai, server
from c9hack.analysis import report
from tests.test_record import BLUE, C9, RED, Season, won


def fact(number, about="Killjoy Alarmbot", **more):
    return {"id": f"e{number}", "about": about, "says": "in earlier matches", "n": 14, "of": 19, "basis": "rounds with Killjoy", "verdict": "held up", "habit": 1,
            "part": "earlier", "name": about, "place": "B Site", "came": "It came from", "where": "from B Site", "when": "in the first 20 seconds", "doubt": None, "counter": "Break it.", "dependable": True, **more}


FACTS = [fact(1), fact(2, n=8, of=12, says="in the newest matches", part="later"), fact(3, "Player 1: Fade Prowler", verdict="faded", habit=2, basis="rounds on Fade"),
         fact(4, "Player 1: Fade Prowler", verdict="faded", habit=2, basis="rounds on Fade", n=1, says="in the newest matches", part="later")]
NAMES = {"Player 1": "leelee"}


def bullet(text="They cast it in {e1}.", evidence=("e1",), label="The Alarmbot"):
    return {"label": label, "text": text, "evidence": list(evidence)}


GOOD = {"evidence": [bullet()], "insight": [bullet("It may be planned.")], "recommendation": [bullet("Send two players in together.", ["e1", "e2"])]}


def changed(section="insight", **change):
    out = deepcopy(GOOD)
    out[section][0] |= change
    return out


def test_a_good_report_passes():
    assert report.check(GOOD, FACTS, NAMES) == []
    assert report.check(changed(text="Player 1 may do it in the first 20 seconds, as in {e3}."), FACTS, NAMES) == []  # words it was given


@pytest.mark.parametrize("words", [
    "It may be one of their most reliable habits.", "A third player may be near.", "It may come in the first half.", "Once the smoke fades, they may push.",
    "They may play for the second half.", "They may buy time with it."])
def test_normal_coaching_english_passes(words):
    assert report.check(changed(text=words), FACTS, NAMES) == []


@pytest.mark.parametrize("words", [
    "Double up on that angle.", "Always have a trade ready.", "Do not always take the same path.", "Send a third player in once the Alarmbot is gone.",
    "Buy time with a smoke.", "Check that corner every round.", "Send two players in, one at a time.", "Try it on a half buy.", "Smoke it off against an Operator.",
    "If they go quiet, always keep one player on the flank.", "They may leave mid open, so always check it.", "Wait it out once, then hit the other site.",
    "Try it for one map in practice.", "Buy a rifle round.", "Do not peek the same angle twice."])
def test_normal_advice_passes(words):
    assert report.check(changed("recommendation", text=words), FACTS, NAMES) == []


@pytest.mark.parametrize(("bad", "why"), [
    (changed(text="See {e9}."), "no evidence called e9"),
    (changed(evidence=["e1", "e77"]), "no evidence called e77"),
    (changed("recommendation", evidence=[]), "names no evidence"),
    (changed("insight", evidence=[]), "names no evidence"),
    (changed("evidence", text="They cast it often."), "put the evidence ID in the text"),
    (changed(text="They did it 14 times, {e1}."), "a number of its own"),
    (changed(text="Player 2 may do it, {e1}."), "a number of its own"),
    (changed(text="Player 11 may do it, {e1}."), "a number of its own"),
    (changed(text="It may work in the first 25 seconds, {e1}."), "a number of its own"),
    (changed(label="Seen 9 times"), "a number of its own"),
    (changed(text="They may do it ½ the time."), "a number of its own"),
    (changed(text="They may do it in nine out of ten rounds."), "a number of its own"),
    (changed(text="They may do it twice as often."), "'twice' is a count in words"),
    (changed(text="It may be about forty percent."), "a number of its own"),
    (changed(text="They did it fifteen out of nineteen times."), "'fifteen out of' is a number of its own"),
    (changed(text="They may do it ninety of a hundred times."), "a number of its own"),
    (changed(text="It may have happened zero times lately."), "a number of its own"),
    (changed(text="It may have happened once."), "'once' is a count in words"),
    (changed(text="They did it in two straight rounds."), "a number of its own"),
    (changed(text="It may be three-to-one."), "a number of its own"),
    (changed(text="It may be a coin flip."), "a number of its own"),
    (changed(text="The smoke may last 20 seconds."), "'20' is a number of its own"),
    (changed(text="They may do it every round."), "'every round' is a count in words"),
    (changed(text="They may do it in most of their rounds."), "is a count in words"),
    (changed(text="They always do it."), "'always' is a count in words"),
    (changed("recommendation", text="They smoke every round, so go around."), "'every round' is a count in words"),
    (changed("recommendation", text="It comes every round."), "'every round' is a count in words"),
    (changed("recommendation", text="Go around, because their smoke is always there."), "'always' is a count in words"),
    (changed("recommendation", text="This smoke always comes."), "'always' is a count in words"),
    (changed(text="It may be about a third."), "a number of its own"),
    (changed(text="They did it five in a row."), "a number of its own"),
    (changed(text="They may do it almost every single round."), "is a count in words"),
    (changed(text="They win because of it."), "cannot support the word"),
    (changed(text="They may have paid for it."), "cannot support the word 'paid'"),
    (changed(text="They may have purchased it."), "cannot support the word 'purchased'"),
    (changed(text="It may have dropped onto the site."), "cannot support the word 'dropped onto'"),
    (changed(text="This causes their wins."), "cannot support the word 'causes'"),
    (changed(text="They may build the round around an Operator."), "names no evidence about it"),
    (changed(label="See {e1}"), "braces are only for"),
    (changed(text="See {e1 and more."), "braces are only for"),
    (changed(text="The smoke may have landed on site."), "cannot support the word 'landed'"),
    (changed(text="They may have bought an Operator."), "cannot support the word 'bought'"),
    (changed(text="This will win the round."), "cannot support the word 'will win'"),
    (changed(text="One. Two of them. Three."), "one or two sentences"),
    (changed(text=""), "needs a label, a text"),
    (changed(evidence="e1"), "needs a label, a text"),
    ({**GOOD, "insight": []}, "write 1 to 5 bullets"),
    ({**GOOD, "insight": [bullet()] * 6}, "write 1 to 5 bullets"),
    ({k: v for k, v in GOOD.items() if k != "insight"}, "exactly these sections"),
    (None, "exactly these sections"), ([], "exactly these sections"),
])
def test_each_mistake_is_caught(bad, why):
    assert any(why in w for w in report.check(bad, FACTS, NAMES)), report.check(bad, FACTS, NAMES)


def test_the_app_fills_in_counts_and_names():
    written = {**GOOD, "evidence": [bullet("The Opponent, with Player 1: {e1}, then {e2}.", ["e1", "e3"], "Player 1 again")]}
    [found] = report.finish(written, FACTS, NAMES, "Team 7")[0]["bullets"]
    assert found["label"] == "leelee again"
    assert [p if isinstance(p, str) else (p["count"], p["basis"]) for p in found["parts"]] == [
        "Team 7, with leelee: ", ("14/19", "rounds with Killjoy"), ", then ", ("8/12", ""), "."]  # the basis is not said twice
    assert [r["count"] for r in found["rests_on"]] == ["14/19", "8/12", "14/19"]
    assert found["verdicts"] == ["held up", "faded"]


def test_counts_never_run_into_words_or_each_other():
    written = {**GOOD, "evidence": [bullet("With player 1 in{e1}{e2} rounds.", ["e1"])]}
    parts = report.finish(written, FACTS, NAMES, "T")[0]["bullets"][0]["parts"]
    assert [p if isinstance(p, str) else p["count"] for p in parts] == ["With leelee in ", "14/19", ", ", "8/12", " rounds."]


def test_habits_that_held_up_come_first_and_the_rest_are_labelled():
    facts = [fact(1, verdict="not tested yet"), fact(2, verdict="faded"), fact(3, verdict=None, habit=0), fact(4)]
    some = [bullet("In {e%d}." % n, [f"e{n}"]) for n in (1, 2, 3, 4)]
    found = report.finish({**GOOD, "evidence": some}, facts, {}, "T")[0]["bullets"]
    assert [b["verdicts"] for b in found] == [["held up"], [], ["faded"], ["not tested yet"]]


class Model:
    """Gives these answers in turn and keeps what it was asked."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, words):
        self.asked.append(words)
        return self.answers.pop(0)


def test_a_rejected_report_is_tried_once_more_and_told_why():
    model = Model(changed(text="They did it 14 times."), GOOD)
    written, sent, wrong = report.tries("the evidence", model, lambda answer: report.check(answer, FACTS, NAMES))
    assert (written, wrong) == (GOOD, []) and sent == model.asked and len(sent) == 2
    assert sent[0] == "the evidence" and "a number of its own" in sent[1]


def test_two_rejections_end_it():
    model = Model(None, changed(text="See {e9}."), GOOD)
    written, sent, wrong = report.tries("the evidence", model, lambda answer: report.check(answer, FACTS, NAMES))
    assert written is None and len(sent) == 2 and "e9" in wrong[0]


@pytest.mark.parametrize(("ours", "others", "says"), [((40, 50), (250, 500), 1), ((10, 50), (250, 500), -1), ((27, 50), (250, 500), 0), ((9, 9), (250, 500), 0), ((40, 50), (3, 9), 0)])
def test_a_difference_must_be_clear(ours, others, says):
    assert report.compare(*({"n": n, "of": of} for n, of in (ours, others))) == says


# ---- the counts, and what leaves the computer

@pytest.fixture
def season():
    s = Season().match("m1", 1, RED, BLUE, [("haven", won(RED, BLUE, 6, 0))]).match("m2", 2, C9, BLUE, [("haven", won(C9, BLUE, 2, 2)), ("bind", won(C9, BLUE))])
    for n in range(1, 7):  # Red attacks rounds 1, 3 and 5 of m1
        killer, victim = (RED, BLUE) if n != 3 else (BLUE, RED)
        s.add("kills", "m1", "m1-1", n, f"k{n}", 5.0, "live", f"{killer}-1", killer, f"{victim}-1", victim, None, True, 1, 2, 3, 4)
        s.add("kills", "m1", "m1-1", n, f"l{n}", 9.0, "live", f"{killer}-1", killer, f"{victim}-1", victim, None, False, 1, 2, 3, 4)
    for player in ("red-1", "red-2"):  # two Operators in one round are still one round
        s.add("holds", "m1", "m1-1", 1, RED, player, "operator", 9.0, "died")
    s.add("holds", "m1", "m1-1", 3, RED, "red-1", "odin", 9.0, "died")
    return s


NOTHING = {"tells": [], "team": RED, "map": "haven"}


def test_rounds_first_kills_and_operators_are_counted_for_one_map_and_side(season):
    facts, names = report.evidence(season.db, NOTHING, "attack", lambda x, y: "B Site", str)
    assert [(f["about"], f["part"], f["n"], f["of"]) for f in facts] == [
        ("Rounds won", "earlier", 3, 3), ("Rounds won", "others", 2, 7), ("First kills", "earlier", 2, 3), ("First kills", "others", 0, 3),
        ("Operator at round start", "earlier", 1, 3), ("Operator at round start", "others", 0, 7)] and names == {}  # one first death is too few to place


def test_a_team_with_no_habit_still_gets_a_report_that_passes(season):
    facts, names = report.evidence(season.db, NOTHING, "attack", None, str)
    for us in (True, False):
        written = report.write(facts, "attack", us)
        assert report.check(written, facts, names) == []
        assert written["insight"][0]["label"] == "Nothing stands out"


def advice(facts, us=False):
    written = report.write(facts, "attack", us)
    assert report.check(written, facts, NAMES) == []
    return written["recommendation"]


def test_a_habit_we_doubt_is_not_a_plan():
    sure = [fact(1), fact(2, part="later")]
    doubted = [fact(n, "Sova Shock bolt", habit=2, part=part, doubt="Did not play on Haven lately", dependable=False) for n, part in ((3, "earlier"), (4, "later"))]
    first, second = advice(sure + doubted)
    assert first["label"] == "Plan for Killjoy Alarmbot" and second["label"] == "Watch for Sova Shock bolt"
    assert second["text"] == "Did not play on Haven lately. Look for it in the first rounds before you plan around it."
    assert advice(sure + doubted, us=True)[1]["label"] == "Check Sova Shock bolt"


@pytest.mark.parametrize(("left", "says"), [(0, "Look for it at C Site first."), (2, "Check both places before you commit.")])
def test_a_habit_that_moved_is_not_called_gone(left, says):
    facts = [fact(1, verdict="faded"), fact(2, n=left, verdict="faded", part="later"), fact(3, n=6, of=12, verdict="faded", part="moved", now="C Site")]
    [found] = advice(facts)
    assert found["label"] == "Killjoy Alarmbot may have moved" and found["evidence"] == ["e3", "e2", "e1"]
    assert found["text"] == f"It came from C Site in {{e3}} lately, and from B Site in {{e2}}. {says}"
    assert advice(facts[:2])[0]["label"] == "Less time on Killjoy Alarmbot from B Site"


def test_a_move_inside_one_place_says_so():
    tell = {"number": 1, "player": None, "agent": "Chamber", "action": "Trademark", "zone": 3, "place": "A Garden", "group": "trap", "when": "before the round starts",
            "needs": None, "verdict": "faded", "counter": "", "dependable": False, "moved": [{"zone": 4, "place": "A Garden", "rounds": 13, "of": 16}],
            "basis": "rounds with Chamber", "doubt": None, "earlier": {"rounds": 20, "of": 30}, "later": {"rounds": 0, "of": 16}, "others": {"rounds": 1, "of": 80}}
    [found] = advice([{"id": f"e{n}", **f} for n, f in enumerate(report.of_habit(tell, {}, str), 1)])
    assert found["text"] == "It came from another part of A Garden in {e4} lately, and from the old spot in {e2}. Check all of A Garden, not only the old spot."


def test_words_match_how_common_a_habit_still_is():
    def pair(later, **more):
        return [fact(1, **more), fact(2, n=later, of=24, part="later", **more)]
    assert advice(pair(3, dependable=False))[0]["text"].startswith("It held up, but it was not common")
    assert advice(pair(12, verdict="faded"))[0]["label"] == "Killjoy Alarmbot is less common now"
    assert advice(pair(3, verdict="faded"))[0]["label"].startswith("Less time on")
    moved = fact(3, n=3, of=24, verdict="faded", part="moved", now="C Site")
    assert advice([*pair(4, verdict="faded"), moved])[0]["label"] == "Killjoy Alarmbot comes from more than one spot"


def test_an_untested_habit_keeps_its_doubt():
    [found] = advice([fact(1, verdict="not tested yet", doubt="Did not play on Haven lately")])
    assert found["label"] == "Watch for Killjoy Alarmbot" and found["text"].startswith("Did not play on Haven lately.")


def test_a_habit_from_every_map_is_not_called_a_plan_here():
    facts = [fact(1, "Operator", place=None, where="on any map", counter="Smoke."), fact(2, "Operator", place=None, where="on any map", part="later", counter="Smoke.")]
    assert "any map" in report.write(facts, "defense", False)["insight"][0]["text"]
    rare = [{**fact(n, "Operator at round start", habit=0, verdict=None, n=k, of=of, part=part), "kind": "operator"} for n, k, of, part in ((3, 0, 30, "earlier"), (4, 60, 200, "others"))]
    [found] = advice(facts + rare)
    assert found["label"] == "Watch for Operator" and "less than most on this map" in found["text"] and found["evidence"] == ["e2", "e1", "e3", "e4"]


@pytest.mark.parametrize(("lately", "label"), [((0, 12), "Watch for an Operator"), ((2, 12), "Watch for an Operator"), ((6, 12), "Expect an Operator"), (None, "Expect an Operator")])
def test_an_operator_they_stopped_using_is_not_a_plan(lately, label):
    rows = [(1, 33, 88, "earlier"), (2, 117, 669, "others"), *([(3, *lately, "later")] if lately else [])]
    facts = [{**fact(n, "Operator at round start", habit=0, verdict=None, n=k, of=of, part=part), "kind": "operator"} for n, k, of, part in rows]
    [found] = advice(facts)
    assert found["label"] == label and (not lately or "e3" in found["evidence"])
    assert ("{e3} in the newest matches" in found["text"]) is (label == "Watch for an Operator")
    said = report.write(facts, "attack", False)["insight"][0]["text"]
    assert ("In the newest matches: {e3}." in said) is bool(lately)
    assert advice(facts, us=True)[0]["label"] == ("Check our Operator plan" if label.startswith("Watch") else "Hide the Operator plan")


def test_the_newest_matches_are_counted_on_their_own(season):
    for n in range(1, 13):  # 12 newer rounds without an Operator, on the side where they had one before
        season.add("round_teams", "m9", "m9-1", n, RED, "attacker", 0, 0, 0)
        season.add("rounds", "m9", "m9-1", n, RED, "x", False, None, None, 60.0)
    season.add("games", "m9", "m9-1", 1, "haven", "1", season.db.execute("SELECT max(scheduled_start) FROM matches").fetchone()[0], 0, 0, 3000, 3000)
    prep = NOTHING | {"matches": [{"id": "m9", "part": "checked"}, {"id": "m1", "part": "earlier"}]}
    facts, _ = report.evidence(season.db, prep, "attack", None, str)
    assert [(f["part"], f["n"], f["of"]) for f in facts if f.get("kind") == "operator"] == [("earlier", 1, 15), ("others", 0, 7), ("later", 0, 12)]


@pytest.mark.parametrize(("text", "fine"), [("Safe: Wait. Go around. Risky: Flash. Swing as a pair.", True), ("Safe: Wait. Go around. Hold. Risky: Flash.", False), ("Wait. Go around. Hold.", False)])
def test_each_plan_may_have_two_sentences(text, fine):
    said = {s: [{"label": "Plan for it", "text": text if s == "recommendation" else "They did it in {e1}.", "evidence": ["e1"]}] for s in report.SECTIONS}
    assert (report.check(said, FACTS, NAMES) == []) is fine


def test_on_our_own_page_the_plans_are_the_other_teams():
    both = "Safe: Go around. Risky: Flash in as a pair."
    assert report._advice(both, False) == both
    assert report._advice(both, True) == f"What an opponent could do. {both}"


def test_a_name_with_a_number_and_a_dated_doubt_cannot_put_a_number_in_the_words():
    tell = {"number": 1, "player": "p1ayer 9", "agent": "Fade", "action": "Prowler", "zone": None, "place": None, "group": "recon", "when": "in the first 20 seconds",
            "needs": None, "verdict": "held up", "counter": "Shoot it.", "dependable": False, "moved": [], "basis": "rounds on Fade",
            "doubt": "Played Sova on Haven since Jul 20, not Fade", "earlier": {"rounds": 5, "of": 9}, "later": {"rounds": 3, "of": 4}, "others": {"rounds": 1, "of": 8}}
    names = {}
    facts = report.of_habit(tell, names, str)
    assert names == {"Player 1": "p1ayer 9"} and {f["name"] for f in facts} == {"Player 1: Fade Prowler"}
    assert {f["doubt"] for f in facts} == {"Played Sova on Haven lately, not Fade"}


def test_what_is_sent_has_no_names_and_no_dates():
    tell = {"number": 1, "player": "leelee", "agent": "Fade", "action": "Prowler", "zone": None, "place": None, "group": "recon", "when": "in the first 20 seconds",
            "needs": None, "verdict": "held up", "counter": "Shoot it.", "dependable": False, "moved": [], "basis": "rounds on Fade",
            "doubt": "Played Sova on Haven since Jul 20, not Fade", "earlier": {"rounds": 5, "of": 9}, "later": {"rounds": 3, "of": 4}, "others": {"rounds": 1, "of": 8}}
    names = {}
    facts = [{"id": f"e{n}", **f} for n, f in enumerate(report.of_habit(tell, names, str), 1)]
    said = report.message(facts, "haven", "attack", False)
    assert names == {"Player 1": "leelee"} and "leelee" not in said and "Jul" not in said
    assert json.loads(said)["careful"] == ["Player 1: Fade Prowler: Played Sova on Haven lately, not Fade"]
    assert json.loads(said)["evidence"][0] == {"id": "e1", "what": "Player 1: Fade Prowler, on any map, in the first 20 seconds (in earlier matches)",
                                               "shown_as": "5/9 rounds on Fade", "result": "held up"}


# ---- the AI service, answered by a fake one

def reply(stop="STOP", text=json.dumps(GOOD), **more):
    return {"candidates": [{"finishReason": stop, "content": {"parts": [{"text": "I should count.", "thought": True}, {"text": text}]}}], **more}


def refused(code, words=""):
    return HTTPError(ai.ADDRESS, code, "", {}, io.BytesIO(json.dumps({"error": {"message": f"secret detail {words}"}}).encode()))


def asked(monkeypatch, answer, key="a-key"):
    monkeypatch.setenv("GEMINI_API_KEY", key)
    seen = []

    def handle(request, timeout):
        seen.append(request)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer if isinstance(answer, bytes) else json.dumps(answer).encode())

    monkeypatch.setattr(ai.OPENER, "open", handle)
    return seen, lambda: ai.ask("rules", "evidence", report.SCHEMA)


def test_the_request_is_the_one_shown_to_the_coach(monkeypatch):
    seen, ask = asked(monkeypatch, reply())
    assert ask() == GOOD  # and the AI's thoughts are left out
    body = json.loads(seen[0].data)
    assert body == ai.request("rules", "evidence", report.SCHEMA) and body["store"] is False
    shown = server.sending("rules", report.SCHEMA, ["evidence"])
    assert {**json.loads(shown["settings"]), "systemInstruction": {"parts": [{"text": shown["instructions"]}]}, "contents": [{"role": "user", "parts": [{"text": shown["messages"][0]}]}]} == body


def test_the_key_goes_in_a_header_to_google_and_never_in_the_address_or_body(monkeypatch):
    seen, ask = asked(monkeypatch, reply())
    ask()
    assert seen[0].full_url.startswith("https://generativelanguage.googleapis.com/") and "a-key" not in seen[0].full_url and b"a-key" not in seen[0].data
    assert seen[0].get_header("X-goog-api-key") == "a-key"
    assert ai._StayPut().redirect_request(None, None, 302, "", {}, "https://elsewhere.example") is None  # nor to wherever an answer points


@pytest.mark.parametrize(("answer", "why"), [
    (TimeoutError("slow"), "longer than 60 seconds"), (URLError(TimeoutError("slow")), "longer than 60 seconds"), (URLError("offline"), "Check the internet"),
    (ConnectionResetError("gone"), "Check the internet"), (refused(400, "API_KEY_INVALID"), "key was not accepted"), (refused(401), "key was not accepted"),
    (refused(403), "key was not accepted"), (refused(402), "no credit"), (refused(429), "limiting requests"), (refused(500), "having trouble"), (refused(503), "having trouble"),
    (refused(504), "too long"), (refused(400), "error 400"), (refused(404), "error 404"), (refused(302), "error 302"), (b"<html>", "could not be read"),
    (reply("SAFETY", ""), "declined"), (reply("RECITATION", ""), "declined"), ({"promptFeedback": {"blockReason": "OTHER"}}, "declined"),
])
def test_every_failure_has_a_plain_message(monkeypatch, answer, why):
    seen, ask = asked(monkeypatch, answer)
    with pytest.raises(ai.NoAnswer, match=why) as told:
        ask()
    assert "secret detail" not in str(told.value) and "a-key" not in str(told.value) and len(seen) == 1  # no hidden retries


@pytest.mark.parametrize("answer", [reply("MAX_TOKENS"), reply("OTHER", ""), reply(text="{"), reply(text=""), {}, [], {"candidates": []}, {"candidates": [{"finishReason": "STOP"}]}])
def test_an_unreadable_answer_counts_as_a_rejected_try(monkeypatch, answer):
    assert asked(monkeypatch, answer)[1]() is None


@pytest.mark.parametrize("key", ["half\nhalf", "two words", "k\u00e9y"])
def test_a_broken_key_is_named_as_the_problem(monkeypatch, key):
    seen, ask = asked(monkeypatch, reply(), key=key)
    with pytest.raises(ai.NotSent, match="odd character.*billing on"):
        ask()
    assert not seen


def test_with_nothing_set_up_nothing_is_sent_and_the_page_does_not_ask_for_a_key(monkeypatch):
    seen, ask = asked(monkeypatch, reply(), key=" ")
    with pytest.raises(ai.NoKey) as told:
        ask()
    assert not seen and str(told.value) == "" and not ai.ready()


@pytest.fixture
def answers(monkeypatch, tmp_path):
    found = server.Answers(tmp_path)
    monkeypatch.setattr(found, "brief", lambda asked: ({"team": "7", "map": "haven", "tells": [], "earlier": {}, "checked": {}, "any_map": {}}, FACTS, NAMES))
    monkeypatch.setattr(found, "about", lambda team: ("Blue Team", False))
    monkeypatch.setenv("GEMINI_API_KEY", "a-key")
    return found


def test_the_page_never_gets_the_key(answers):
    told = answers.report({"side": "attack"})
    assert "a-key" not in json.dumps(told)
    assert "Blue Team" not in json.dumps(told["ai"]) and "leelee" not in json.dumps(told["ai"])


def test_an_ai_report_keeps_the_app_free_while_it_waits(answers, monkeypatch):
    monkeypatch.setattr(ai, "ask", lambda *_: GOOD if not answers.lock.locked() else pytest.fail("the app was locked"))
    told = answers.ai_report({"side": "attack"})
    assert told["by"] == "ai" and [s["name"] for s in told["sections"]] == list(report.SECTIONS) and len(told["sent"]["messages"]) == 1


def test_a_broken_key_says_nothing_was_sent(answers, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "half\nhalf")
    told = answers.ai_report({"side": "attack"})
    assert told["sent"] is None and "odd character" in told["why"]


def test_a_failed_ai_report_says_why_shows_what_was_sent_and_falls_back_to_our_own(answers, monkeypatch):
    monkeypatch.setattr(ai, "ask", lambda *_: changed(text="They did it 14 times."))
    told = answers.ai_report({"side": "attack"})
    assert (told["by"], [s["name"] for s in told["sections"]]) == ("app", list(report.SECTIONS))
    assert "twice" in told["why"] and len(told["sent"]["messages"]) == 2


def test_before_the_button_is_pressed_there_is_no_report(answers):
    assert "sections" not in answers.report({"side": "attack"})


def test_no_key_still_gives_a_report_and_sends_nothing(answers, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    told = answers.ai_report({"side": "attack"})
    assert (told["by"], told["sent"], len(told["sections"])) == ("app", None, 3) and told["why"] == ""
    assert answers.report({"side": "attack"})["ai"]["sends"] is None  # so the page shows nothing about AI services


def total(id, kind, part, n, of):
    return {"id": id, "kind": kind, "part": part, "n": n, "of": of, "about": kind, "says": "", "basis": "rounds", "verdict": None, "habit": 0}


def test_totals_stand_under_evidence_only_and_first_kills_always_do(season):
    """Rounds won and Operators are far from normal here and first kills are not, so first kills would be crowded out."""
    facts = [total("e1", "won", "earlier", 40, 50), total("e2", "won", "others", 50, 100), total("e3", "first", "earlier", 25, 50), total("e4", "first", "others", 50, 100),
             total("e5", "operator", "earlier", 40, 50), total("e6", "operator", "others", 10, 100)]
    habit = {"verdict": "held up", "name": "", "where": "from B Site", "when": "early", "came": "It came from", "place": "B Site", "doubt": None, "counter": "Go.", "dependable": True}
    habits = [total(f"h{n}{part}", None, part, 9, 12) | habit | {"habit": n, "name": f"Habit {n}"} for n in range(1, 6) for part in ("earlier", "later")]
    written = report.write(facts + habits, "attack", False)
    assert [b["label"] for b in written["evidence"]] == ["Habit 1", "Habit 2", "Habit 3", "Rounds won", "First kills"]
    said = {b["label"] for section in ("insight", "recommendation") for b in written[section]}
    assert not said & {"Results on this side", "Opening fights"}
    alone = report.write(facts[:4], "attack", False)["insight"]
    assert [b["label"] for b in alone] == ["No habit stands out"] and "much like other teams" not in alone[0]["text"]
