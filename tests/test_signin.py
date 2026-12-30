"""Signing in: nothing is answered without a session, passwords are kept only as hashes, and guessing gets slow."""

import http.client
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from c9hack import server, signin

GOOD = {"name": "Coach", "password": "eight or more"}


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(signin, "SCRYPT", {"n": 2, "r": 1, "p": 1})  # the real cost has its own test


@pytest.fixture
def gate(tmp_path):
    return signin.Gate(tmp_path, Clock())


@pytest.fixture
def ask(gate, tmp_path, monkeypatch):
    """Each call returns the status, the answer and the Set-Cookie header. `cookie` is what the browser sends."""
    monkeypatch.setattr(server.Answers, "ready", lambda *_: pytest.fail("the matches were opened"))
    running = server.Server((server.HOST, 0), server.make_handler(server.Answers(tmp_path), gate))
    threading.Thread(target=running.serve_forever, args=(0.01,), daemon=True).start()  # stops quickly
    here = f"{server.HOST}:{running.server_port}"

    def call(path, how="GET", body=None, cookie="", **headers):
        link = http.client.HTTPConnection(server.HOST, running.server_port)
        headers = {"Host": here, "Cookie": cookie, **({"Origin": f"http://{here}"} if how == "POST" else {}), **headers}
        link.request(how, path, body if isinstance(body, (str, bytes)) or body is None else json.dumps(body), headers)
        answer = link.getresponse()
        text = answer.read().decode()
        return answer.status, json.loads(text) if text.startswith("{") else text, answer.getheader("Set-Cookie") or ""

    call.port = running.server_port
    yield call
    running.shutdown()
    running.server_close()


def kept(set_cookie):
    return set_cookie.partition(";")[0]


# ---- nothing without a session

@pytest.mark.parametrize("question", sorted(server.QUESTIONS) + ["nope", "", "leagues/", "../session"])
def test_every_address_that_answers_questions_refuses_a_stranger(ask, question):
    for cookie in ("", f"{signin.cookie_name(ask.port)}=", f"{signin.cookie_name(ask.port)}=guess", "scout_session_1=x", "=;;="):
        status, body, _ = ask(f"/api/{question}?team=1&map=haven&side=attack", cookie=cookie)
        assert (status, body["problem"]) == (401, "signed out")


@pytest.mark.parametrize("path", sorted(server.AI_BUTTONS))
def test_a_stranger_cannot_ask_the_ai(ask, monkeypatch, path):
    monkeypatch.setattr(server.Answers, "of", lambda *_: pytest.fail("it was asked"))
    status, body, _ = ask(path, "POST")
    assert (status, body["problem"]) == (401, "signed out")


@pytest.mark.parametrize("path", ["/api/prep", "/api/board", "/api/plan"])
def test_only_the_ai_buttons_take_a_post(ask, monkeypatch, path):
    monkeypatch.setattr(server.Answers, "of", lambda *_: pytest.fail("it was asked"))
    assert ask(path, "POST", cookie=kept(ask("/demo", "POST")[2]))[0] == 404


def test_only_the_ai_file_can_send_anything_out():
    code = "\n".join(f.read_text(encoding="utf-8") for f in server.STATIC.parent.rglob("*.py") if f.name != "ai.py").lower()
    page = "\n".join(f.read_text(encoding="utf-8") for f in server.STATIC.glob("*.js"))
    assert not re.search(r"^\s*(import|from) (anthropic|google|httpx2?|requests|urllib\.request|http\.client|smtplib|ftplib)\b", code, re.M) and "api_key" not in code
    assert "https://" not in page.replace("http://www.w3.org", "") and "sendBeacon" not in page and "WebSocket" not in page


def test_the_page_itself_opens_so_there_is_somewhere_to_sign_in(ask):
    assert ask("/")[0] == ask("/app.js")[0] == 200


@pytest.mark.parametrize("path", ["/sign-in", "/sign-up", "/demo", "/sign-out"])
def test_another_website_cannot_sign_anyone_in_or_out(ask, gate, path):
    for origin in ("https://evil.example", "null", ""):
        assert ask(path, "POST", GOOD, Origin=origin)[0] == 403
    assert not gate.sessions and gate.account() is None
    assert ask(path)[0] == 404  # and a link cannot either


# ---- the demo

def test_the_demo_takes_one_step_and_no_account(ask, gate):
    status, _, cookie = ask("/demo", "POST")
    assert status == 200 and gate.account() is None
    assert ask("/api/leagues", cookie=kept(cookie))[0] == 200
    assert ask("/session", cookie=kept(cookie))[1] == {"signed_in": True, "name": "", "account": False, "damaged": ""}


def test_the_cookie_cannot_be_read_by_scripts_or_used_by_other_sites(ask):
    cookie = ask("/demo", "POST")[2]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie and "Path=/" in cookie
    assert "Expires" not in cookie and "Max-Age" not in cookie  # it goes when the browser closes
    assert kept(cookie) != kept(ask("/demo", "POST")[2])


# ---- the account

def test_the_first_run_makes_an_account_and_later_ones_sign_in(ask, gate):
    assert ask("/session")[1] == {"signed_in": False, "name": "", "account": False, "damaged": ""}
    first = ask("/sign-up", "POST", GOOD)
    assert first[0] == 200 and ask("/session", cookie=kept(first[2]))[1]["name"] == "Coach"
    assert ask("/session")[1] == {"signed_in": False, "name": "", "account": True, "damaged": ""}  # a stranger is not told the name
    assert ask("/sign-up", "POST", {"name": "Other", "password": "another one"})[0] == 403
    status, _, cookie = ask("/sign-in", "POST", GOOD)
    assert status == 200 and ask("/api/leagues", cookie=kept(cookie))[0] == 200


def test_only_a_salted_hash_is_kept(gate, tmp_path):
    gate.create(**GOOD)
    file = tmp_path / signin.FILE
    one = json.loads(file.read_text())
    assert GOOD["password"] not in file.read_text() and set(one) == {"name", "salt", "hash", "scrypt"}
    assert file.stat().st_mode & 0o077 == 0  # nobody else on this computer can read it
    file.unlink()
    gate.create(**GOOD)
    assert json.loads(file.read_text())["hash"] != one["hash"]


def test_the_real_hash_is_costly(monkeypatch):
    monkeypatch.undo()
    assert signin.SCRYPT["n"] * signin.SCRYPT["r"] * 128 >= 32 * 2**20 and signin.SCRYPT["p"] >= 3
    assert len(signin.hashed("x", b"salt", **signin.SCRYPT)) == 32


@pytest.mark.parametrize(("name", "password"), [("", "long enough"), ("   ", "long enough"), ("x" * 65, "long enough"), ("a\nb", "long enough"), ("Coach", "short"), ("Coach", "x" * 257)])
def test_a_bad_name_or_password_makes_no_account(gate, name, password):
    with pytest.raises(signin.Refused):
        gate.create(name, password)
    assert gate.account() is None and not gate.sessions


def test_two_people_cannot_both_make_the_first_account(gate):
    def make(n):
        try:
            return gate.create(f"coach {n}", GOOD["password"])
        except signin.Refused:
            return None
    with ThreadPoolExecutor(8) as pool:
        assert sum(token is not None for token in pool.map(make, range(8))) == 1


def test_the_same_password_typed_another_way_works(gate):
    gate.create("Coach", "caf\u00e9 au lait")
    assert gate.sign_in(" Coach ", "cafe\u0301 au lait")


@pytest.mark.parametrize("body", ["", "[]", "nope", "null", '{"name": 1, "password": 2}', b"\xff\xfe", '{"name": "Coach"}', "[" * 30000,
                                  '{"name": "Coach", "password": "eight or \\ud800"}', '{"name": "\\ud800", "password": "eight or more"}'])
def test_a_sign_in_that_cannot_be_read_is_refused(ask, gate, body):
    gate.create(**GOOD)
    status, told, cookie = ask("/sign-in", "POST", body)
    assert status in (400, 403) and told["title"] and not cookie


def test_a_damaged_account_file_is_not_taken_for_no_account(ask, gate, tmp_path):
    for text in ("{", "{}", '{"name": "x", "salt": "zz", "hash": "", "scrypt": {}}', "[]"):
        (tmp_path / signin.FILE).write_text(text)
        found = ask("/session")[1]
        assert found["account"] and found["damaged"].endswith(signin.FILE)
        for path in ("/sign-up", "/sign-in"):
            status, told, cookie = ask(path, "POST", GOOD)
            assert status == 503 and told["damaged"] and not cookie
        assert (tmp_path / signin.FILE).read_text() == text


def test_an_account_file_with_impossible_settings_is_damaged_too(ask, gate, tmp_path):
    gate.create(**GOOD)
    good = json.loads((tmp_path / signin.FILE).read_text())
    for wrong_settings in ({"n": 3}, {"n": -2}, {"n": 2**70}, {"extra": 1}):
        (tmp_path / signin.FILE).write_text(json.dumps(good | {"scrypt": good["scrypt"] | wrong_settings}))
        status, told, cookie = ask("/sign-in", "POST", GOOD)
        assert status == 503 and told["damaged"].endswith(signin.FILE) and not cookie


# ---- guessing

def wrong(gate, name="Coach", password="not this one"):
    with pytest.raises(signin.Refused) as refused:
        gate.sign_in(name, password)
    return refused.value


def test_wrong_passwords_get_slower_and_the_right_one_must_wait_too(gate):
    gate.create(**GOOD)
    waits = []
    for i in range(14):
        refused = wrong(gate, name=("Coach", "coach", "Someone")[i % 3])  # another name does not start again
        waits.append(refused.wait)
        gate.clock.now += refused.wait
    assert waits == [0, 0, 0, 0, 1, 2, 4, 8, 16, 32, 60, 60, 60, 60]
    wrong(gate)
    early = wrong(gate, **GOOD)
    assert early.wait == 61 and "Too many" in str(early)
    gate.clock.now += 61
    assert gate.sign_in(**GOOD)
    assert wrong(gate).wait == 0  # a right one starts again


def test_a_wrong_name_and_a_wrong_password_are_told_the_same(gate):
    gate.create(**GOOD)
    assert str(wrong(gate)) == str(wrong(gate, name="Nobody", password=GOOD["password"]))


def test_many_guesses_at_once_do_not_get_past_the_wait(gate):
    gate.create(**GOOD)
    with ThreadPoolExecutor(20) as pool:
        said = list(pool.map(lambda _: str(wrong(gate)), range(60)))
    assert sum("do not match" in s for s in said) == signin.FREE_TRIES


def test_the_page_is_told_how_long_to_wait(ask, gate):
    gate.create(**GOOD)
    found = [ask("/sign-in", "POST", {**GOOD, "password": "not this one"}) for _ in range(6)]
    assert [(status, told["wait"]) for status, told, _ in found[3:]] == [(403, 0), (429, 1), (429, 2)]
    assert not any(cookie for *_, cookie in found)


# ---- signing out

def test_signing_out_ends_the_session_here_and_not_only_in_the_browser(ask):
    cookie = kept(ask("/demo", "POST")[2])
    status, _, cleared = ask("/sign-out", "POST", cookie=cookie)
    assert status == 200 and "Max-Age=0" in cleared
    assert ask("/api/leagues", cookie=cookie)[0] == 401
    assert ask("/sign-out", "POST")[0] == 200  # twice does no harm


def test_a_new_session_replaces_the_old_one(ask, gate):
    first = kept(ask("/demo", "POST")[2])
    second = kept(ask("/demo", "POST", cookie=first)[2])
    assert ask("/api/leagues", cookie=first)[0] == 401 and ask("/api/leagues", cookie=second)[0] == 200


def test_sessions_end_when_the_app_stops_and_do_not_pile_up(gate, tmp_path):
    first = gate.demo()
    assert gate.who(first) == "" and signin.Gate(tmp_path).who(first) is None
    for _ in range(signin.MOST_SESSIONS):
        last = gate.demo()
    assert gate.who(first) is None and gate.who(last) == "" and len(gate.sessions) == signin.MOST_SESSIONS


def test_two_copies_of_the_app_do_not_share_a_cookie():
    header = "; ".join(kept(signin.set_cookie(token, port)) for token, port in (("one", 8765), ("two", 8766)))
    assert (signin.token_in(header, 8765), signin.token_in(header, 8766), signin.token_in(header, 1)) == ("one", "two", "")
