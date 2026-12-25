"""The AI's plan for a What If board: what it may look up, what it may say, and when it has to stop. No real model is called."""

import json
from copy import deepcopy
from time import monotonic

import anthropic
import httpx2
import pytest

from c9hack import ai
from c9hack.analysis import board, plan, whatif
from c9hack.analysis.board import Piece
from tests.test_board import FULL, HELPS, IN_1, SCREEN, SOVA, WALL, Board
from tests.test_tells import THEM

NAMES = {1: "B Site", 2: "C Lobby"}
KITS = {"viper": ["toxic-screen", "poison-cloud"], "killjoy": [], "sova": []}
SMOKE = ("defender", "viper", "poison-cloud", 5, IN_1)
TELL = {"number": 1, "player": "leelee", "agent": "Viper", "action": "Toxic screen", "zone": 1, "place": "B Site", "group": "smoke", "when": "before the round starts",
        "needs": None, "verdict": "held up", "counter": "Plan a way around it.", "dependable": True, "moved": [], "basis": "rounds with Viper",
        "doubt": "Played Sova here since Jul 20", "earlier": {"rounds": 15, "of": 19}, "later": {"rounds": 9, "of": 10}, "others": {"rounds": 1, "of": 30}}


@pytest.fixture
def desk():
    rounds = Board().play("a", 1, [{"casts": [WALL, SMOKE], "plant": IN_1, "kills": [(5, "attacker")]}] * 24 + [{"their_buy": 9000}] * 6).load(lambda x, y: "B")
    return plan.Desk(rounds, "defender", THEM, NAMES, KITS,
                     lambda pieces, part: whatif.answer(rounds, "defender", THEM, pieces, part, HELPS, NAMES.__getitem__)[0], lambda part: [TELL])


@pytest.fixture
def first(desk):
    return plan.message(desk, [SCREEN, SOVA], "setup", "ours", "haven")


def of(desk, about, says="in rounds like the board"):
    return next(f["id"] for f in desk.facts if f["about"] == about and f["says"] == says)


def good(desk):
    wall, usual, seen = next(f["id"] for f in desk.facts if f["habit"]), of(desk, "Spike planted", "normal on this map and side"), of(desk, "Spike planted")
    item = lambda text, *ids: {"label": "Split B", "text": text, "evidence": list(ids)}  # noqa: E731
    return {"plan": item("Send two players through C Lobby. Always have a trade ready.", wall), "why": item(f"They put the wall up in {{{wall}}}.", wall),
            "next": item("They may smoke again in the first 20 seconds.", wall), "risk": item("Player 1 may play another agent.", wall),
            "alternative": item("Wait it out, then go late.", wall), "notes": [item(f"Seen in {{{seen}}}, close to the normal {{{usual}}}.", seen, usual)] * 2}


# ---- what is sent, and what may be looked up

def test_the_first_message_has_the_board_and_no_names(desk, first):
    said = json.loads(first)
    assert said["board"] == ["their Viper Toxic screen from B Site", "our Sova seen at C Lobby"]
    assert (said["our_side"], said["part_of_the_round"], said["map"]) == ("attack", "before the round starts", "Haven")
    assert "leelee" not in first and "Jul" not in first and THEM not in json.dumps(said["similar_rounds"]["events"])
    assert desk.players == {"Player 1": "leelee"}
    assert said["habits"]["careful"] == ["Player 1: Viper Toxic screen: Played Sova here lately"]


def test_each_count_sits_beside_its_normal_and_what_our_test_found(desk, first):
    events = {e["what"].split(" (")[0]: e for e in json.loads(first)["similar_rounds"]["events"]}
    win = events["Our side wins the round"]
    assert (win["shown_as"], win["normal"]["shown_as"]) == ("0/24 similar rounds", "0/30 rounds")
    assert "boards like this help" in win["trust"] and "go by the normal rate" in events["Spike planted"]["trust"]
    assert set(desk.unproven) == {e["id"] for e in events.values()} - {win["id"]}


def test_a_count_says_what_it_is_out_of(desk, first):
    """A site is out of plants and a cast is out of rounds with that agent, never out of every similar round."""
    shown = {e["what"].split(" (")[0]: (e["shown_as"], e["normal"]["shown_as"]) for e in json.loads(first)["similar_rounds"]["events"]}
    assert shown["Spike planted at B"] == ("24/24 plants in similar rounds", "24/24 plants")
    assert [v for k, v in shown.items() if "casts Viper Poison cloud" in k] == [("24/24 similar rounds with Viper", "24/30 rounds with Viper")]


def test_a_board_our_test_never_tried_is_not_called_tested(desk):
    said = json.loads(plan.message(desk, [FULL], "setup", "ours", "haven"))["similar_rounds"]
    assert all("did not try boards like this" in e["trust"] for e in said["events"] if "too few" not in e["trust"])
    assert {e["id"] for e in said["events"]} <= set(desk.unproven)


def test_labels_do_not_contradict_themselves(desk, first):
    whats = [e["what"] for e in json.loads(first)["similar_rounds"]["rounds_that_match_everything"]]
    assert whats and not any("by Opponent" in w and "whole league" in w for w in whats)
    desk.counted([SCREEN], "40s+", "late")
    assert {(f["about"], f["when"]) for f in desk.facts if "kill" in f["about"]} == {("Our side gets the first kill", None), ("Our side gets the next kill", "counted after 40 seconds")}


def test_a_count_seen_twice_keeps_its_id(desk, first):
    before = len(desk.facts)
    desk.use("opponent_habits", {"part": "before the round starts"})
    assert len(desk.facts) == before


def test_another_board_can_be_counted(desk, first):
    asked = {"part": "in the first 20 seconds", "pieces": [{"side": "theirs", "kind": "cast", "agent": "viper", "ability": "Poison Cloud", "place": "b site", "buy": ""}]}
    found = json.loads(desk.use("similar_rounds", asked))
    assert found["matched"] == ["their Viper Poison cloud from B Site"]
    assert "a board the AI tried: their Viper Poison cloud from B Site" in found["events"][0]["what"]
    assert [x["shown_as"] for x in found["rounds_that_match_everything"]] == ["24/30 rounds", "24/30 rounds"]


def test_buy_levels_and_counters(desk):
    levels = {x["what"].split(" (")[0]: x["shown_as"] for x in json.loads(desk.use("buy_levels", {}))["buy_levels"]}
    assert levels["Opponent on a full buy"] == "23/30 rounds"  # the first round is a pistol round
    assert levels["Opponent on a pistol round"] == "1/30 rounds" and levels["Opponent on an eco"] == "6/30 rounds"
    assert levels["Our side wins when Opponent is on an eco"] == "0/6 rounds"
    before = len(desk.facts)
    assert "our_counter" in desk.use("counters", {"agent": "Viper", "ability": "Toxic screen", "part": "before the round starts"})
    assert "our_counter" in desk.use("counters", {"agent": "Jett", "ability": "Operator", "part": "after 40 seconds"})
    assert len(desk.facts) == before, "a counter is an idea, so it gets no evidence ID"


PIECE = {"side": "theirs", "kind": "seen", "agent": "viper", "ability": "", "place": "B Site", "buy": ""}


@pytest.mark.parametrize(("name", "asked", "why"), [
    ("sql", {}, "no such lookup"), ("add", {"new": {}}, "no such lookup"), ("__init__", {}, "no such lookup"), ("buy_levels", {"team": "1"}, "fields it needs"),
    ("buy_levels", "x", "no such lookup"), ("opponent_habits", {"part": "never"}, "no part of the round"),
    ("counters", {"agent": "Viper", "ability": "Nuke", "part": "after 40 seconds"}, "no ability called 'Nuke'"),
    *(("similar_rounds", {"part": "after 40 seconds", "pieces": pieces}, why) for pieces, why in (
        ([PIECE | {"agent": "Bob"}], "no agent"), ([PIECE | {"place": "Moon"}], "no place"), ([PIECE | {"kind": "sql"}], "no kind"),
        ([PIECE | {"kind": "cast", "ability": "Recon bolt"}], "no Viper ability"), ([PIECE | {"kind": "buy", "buy": "Rich"}], "no buy level"),
        ([PIECE, PIECE | {"place": "C Lobby"}], "each in one place"))),
])
def test_a_wrong_lookup_says_why(desk, name, asked, why):
    with pytest.raises(LookupError, match=why):
        desk.use(name, asked)


# ---- what it may say

def test_a_good_plan_passes_and_gets_its_counts_and_names(desk, first):
    found = good(desk)
    assert plan.check(found, desk) == []
    shown = plan.finish(found, desk, "Blue Team")
    assert [i["name"] for i in shown["items"]] == ["plan", "why", "next", "risk", "alternative"]
    assert shown["items"][1]["parts"][1]["count"] == "15/19" and shown["items"][3]["parts"] == ["leelee may play another agent."]
    assert [p["count"] for p in shown["notes"][0]["parts"] if isinstance(p, dict)] == ["24/24", "24/30"]


@pytest.mark.parametrize(("where", "change", "why"), [
    ("plan", {"evidence": ["e999"]}, "no evidence called e999"), ("plan", {"evidence": []}, "names no evidence"),
    ("why", {"text": "They do it 80% of the time."}, "number of its own"), ("next", {"text": "They always smoke here."}, "count in words"),
    ("risk", {"text": "The setup caused the loss."}, "cannot support"), ("plan", {"text": "It landed on B Site."}, "cannot support"),
    ("why", {"text": "Roughly nine tenths of plants go there."}, "number of its own"), ("risk", {"text": "It is a coin toss."}, "number of its own"),
    ("plan", {"text": "This setup wins us the round."}, "cannot support"), ("plan", {"text": "Send two players through A Sewer."}, "not a place on this map"),
    ("alternative", {"label": "x" * 61}, "keep the label short"), ("why", {"extra": 1}, "needs a label"),
])
def test_each_mistake_is_caught(desk, first, where, change, why):
    bad = good(desk)
    bad[where] = bad[where] | change
    assert any(why in w and w.startswith(where) for w in plan.check(bad, desk)), plan.check(bad, desk)


def test_a_real_place_no_zone_is_named_for_may_be_named(desk, first):
    desk.places += " / A Site"
    found = good(desk)
    found["alternative"]["text"] = "Set up to retake A Site together, and win it back."
    assert plan.check(found, desk) == []


def test_a_count_the_test_could_not_predict_needs_its_normal_rate(desk, first):
    bad, seen = good(desk), of(desk, "Spike planted")
    bad["notes"][0] = bad["notes"][0] | {"text": f"They plant in {{{seen}}}.", "evidence": [seen]}
    assert "also list its normal rate" in plan.check(bad, desk)[0]


def test_the_shape_is_checked(desk):
    for bad in (None, {}, [], {**good_shape(), "more": 1}, {**good_shape(), "notes": "x"}):
        assert plan.check(bad, desk)
    assert any("notes: write 2 or 3" in w for w in plan.check({**good_shape(), "notes": []}, desk))


def good_shape():
    return {**dict.fromkeys(plan.ITEMS, {}), "notes": []}


# ---- the conversation, with a fake service

def reply(*content, stop="end_turn"):
    return {"id": "m", "type": "message", "role": "assistant", "model": ai.MODEL, "stop_reason": stop, "stop_sequence": None, "content": list(content),
            "usage": {"input_tokens": 1, "output_tokens": 1}}


THOUGHT = {"type": "thinking", "thinking": "", "signature": "signed"}


def call(n=1, name="buy_levels", **asked):
    return {"type": "tool_use", "id": f"t{n}", "name": name, "input": asked}


def says(found):
    return {"type": "text", "text": json.dumps(found)}


@pytest.fixture
def service(monkeypatch, desk, first):
    """Gives these replies in turn. Returns the plan, what was wrong, and the body of every request."""
    def run(*replies, lookups=plan.LOOKUPS, seconds=100.0):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
        seen, left = [], list(replies)

        def handle(request):
            seen.append(json.loads(request.content))
            return httpx2.Response(200, json=left.pop(0))

        http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handle))
        until = monotonic() + seconds
        tools = list(plan.LOOKUP.values())
        found, messages, wrong = plan.with_ai(desk, first, lambda m: ai.ask_with_lookups(plan.SYSTEM, m, plan.SCHEMA, tools, desk.use, until, lookups, http))
        return found, wrong, seen, messages
    return run


def test_lookups_are_answered_and_the_history_only_grows(desk, service):
    found, wrong, seen, messages = service(reply(THOUGHT, call(1), call(2, "nope"), stop="tool_use"), reply(THOUGHT, says(good(desk))))
    assert found and not wrong and len(seen) == 2
    assert seen[1]["messages"][: len(seen[0]["messages"])] == seen[0]["messages"]
    assistant, results = seen[1]["messages"][1:]
    assert assistant["content"][0] == THOUGHT, "its own notes go back unchanged"
    assert [(r["tool_use_id"], r["is_error"]) for r in results["content"]] == [("t1", False), ("t2", True)]
    assert [m["content"] for m in messages[:1]] + [r["content"] for r in results["content"]] == plan.as_sent(messages)


def test_the_request_is_the_one_shown_to_the_coach(desk, service):
    _, _, seen, _ = service(reply(says(good(desk))))
    shown = ai.request(plan.SYSTEM, seen[0]["messages"], plan.SCHEMA, list(plan.LOOKUP.values()))
    shown.pop("betas")
    assert seen[0] == json.loads(json.dumps(shown)) and seen[0]["tool_choice"] == {"type": "auto"}
    for tool in seen[0]["tools"]:
        assert tool["strict"] and tool["input_schema"]["additionalProperties"] is False


def test_lookups_run_out(desk, service):
    found, _, seen, _ = service(reply(call(1), call(2), call(3), stop="tool_use"), reply(says(good(desk))), lookups=2)
    results = seen[1]["messages"][-1]["content"]
    assert found and [r["is_error"] for r in results] == [False, False, True] and "No lookups are left" in results[2]["content"]
    assert seen[1]["tool_choice"] == {"type": "none"} and seen[1]["tools"] == seen[0]["tools"]


def test_it_stops_when_time_is_up(service):
    with pytest.raises(ai.NoAnswer, match="too long"):
        service(seconds=0.5)


def test_a_rejected_plan_is_tried_once_more_in_the_same_conversation(desk, service):
    bad = deepcopy(good(desk))
    bad["why"]["text"] = "They do it 9 times."
    found, wrong, seen, _ = service(reply(says(bad)), reply(says(good(desk))))
    assert found and not wrong and "'9' is a number of its own" in seen[1]["messages"][-1]["content"]
    found, wrong, seen, _ = service(reply(says(bad)), reply(says(bad)))
    assert found is None and wrong and len(seen) == 2


@pytest.mark.parametrize("stop", ["max_tokens", "schema_enforcement_failed"])
def test_a_cut_short_answer_runs_nothing_and_is_not_kept(desk, service, stop):
    before = len(desk.facts)
    found, _, seen, _ = service(reply(call(1), stop=stop), reply(says(good(desk))))
    assert found and seen[1]["messages"] == seen[0]["messages"] and len(desk.facts) == before


def test_a_refusal_ends_it(service):
    with pytest.raises(ai.NoAnswer, match="declined"):
        service(reply(stop="refusal"))


def test_a_place_with_a_number_may_be_named(desk, first):
    desk.names = {**desk.names, 3: "Zone 12"}
    found = good(desk)
    found["plan"]["text"] = "Go through Zone 12."
    assert plan.check(found, desk) == []


def test_pieces_in_words():
    pieces = [FULL, Piece(True, "operator"), Piece(False, "hold", zone=2), Piece(False, "agent", "sova"), Piece(True, "cast", "viper", "toxic-screen"), Piece(False, "operator", "sova")]
    assert [plan.describe(p, NAMES) for p in pieces] == ["their full buy", "their side with an Operator", "our Operator seen at C Lobby", "our Sova played",
                                                         "their Viper Toxic screen", "our Sova with an Operator"]
    assert board.PARTS[0] == "setup"
