"""A coach's own match files: what is read from them, what is refused, and that the league itself never changes. No real match data."""

import gzip
import json
import zipfile
from compression import zstd

import pytest

from c9hack import server
from c9hack.pipeline import imports, store
from c9hack.pipeline.imports import Refused
from c9hack.pipeline.leagues import BY_ID, DEFAULT, find, with_mine, without_mine
from tests.feed import BLUE, RED, Feed
from tests.test_server import ask  # noqa: F401 (a fixture)
from tests.test_store import game, write_feed, write_sheets

NA = "Game Changers NA - Split 2 2026 (Playoffs: Playoffs)"


def lines(sid="777", event=NA, title="val", teams=((RED, "Red", 1), (BLUE, "Blue", 0)), valid=True, finished=True, map_name="testmap"):
    """One match the way GRID sends it: one map of one round, which Red wins."""
    feed = Feed(game=f"g-{sid}")
    if map_name != "testmap":
        whole = feed.full_game()
        feed.full_game = lambda: whole | {"map": whole["map"] | {"name": map_name}}
    begins = {"title": {"nameShortened": title}, "startedAt": "2026-09-10T20:00:00Z", "valid": True, "teams": [{"id": t, "name": n} for t, n, _ in teams]}
    feed.add("tournament-started-series", "t", sid, 0, {"name": event})
    feed.lines[-1]["events"][0]["seriesState"] |= begins
    feed.start(1, 0), feed.live(1, 30), feed.cast("2", "trapwire", 31), feed.won(1, RED, 60)
    if finished:
        over = {"id": feed.game, "sequenceNumber": 1, "map": {"name": map_name}, "titleVersion": {"name": "13.05"}, "startedAt": "2026-09-10T20:01:00Z",
                "teams": [{"id": t, "name": n, "score": s, "won": s == 1} for t, n, s in teams]}
        feed.add("series-ended-game", sid, feed.game, 61, game=over)
    feed.add("tournament-ended-series", "t", sid, 62, {"name": event})
    feed.lines[-1]["events"][0]["seriesState"] |= {"valid": valid}
    return "".join(json.dumps(line | {"seriesId": sid}) + "\n" for line in feed.lines).encode()


@pytest.fixture
def derived(tmp_path):
    """The default league, read from two made-up matches."""
    (tmp_path / "data" / "val").mkdir(parents=True), (tmp_path / "data" / "meta").mkdir()
    write_sheets(tmp_path / "data", [game("a"), game("b")])
    for sid in "ab":
        write_feed(tmp_path / "data", sid)
    folder = tmp_path / "derived"
    store.build_store(tmp_path / "data", folder / "matches.duckdb")
    return folder


@pytest.fixture
def add(derived, tmp_path):
    def add(raw=None, league=DEFAULT, **how):
        upload = tmp_path / "upload"
        upload.write_bytes(lines(**how) if raw is None else raw)
        return imports.add(derived, league, upload)
    return add


def played(path):
    with store.open_store(path) as db:
        return db.execute("SELECT series_id FROM matches WHERE used ORDER BY 1").fetchall()


def mine(derived):
    return with_mine(DEFAULT).folder(derived) / "matches.duckdb"


def test_a_match_joins_a_copy_and_the_league_itself_never_changes(derived, add):
    before = (derived / "matches.duckdb").read_bytes()
    found = add()
    assert (found["series"]["event"], found["series"]["stage"], found["series"]["teams"], found["rounds"]) == ("Game Changers NA - Split 2 2026", "Playoffs", "Red vs Blue", 1)
    assert played(mine(derived)) == [("777",), ("a",), ("b",)] and (derived / "matches.duckdb").read_bytes() == before
    with store.open_store(mine(derived)) as db:
        assert db.execute("SELECT winner_team, patch, map FROM (SELECT team_id AS winner_team, * FROM teams WHERE won) JOIN games USING (series_id, game_id) WHERE series_id = '777'").fetchall() == [(RED, "13.05", "testmap")]
        assert db.execute("SELECT count(*) FROM casts WHERE series_id = '777'").fetchone() == (1,)


def test_removing_takes_everything_back(derived, add):
    add(), add(sid="778")
    imports.remove(derived, DEFAULT, "777")
    assert played(mine(derived)) == [("778",), ("a",), ("b",)]
    with store.open_store(mine(derived)) as db:
        assert not any(db.execute(f"SELECT count(*) FROM {t} WHERE series_id = '777'").fetchone()[0] for t in store.TABLES)
    imports.remove(derived, DEFAULT, "778")
    assert not mine(derived).exists() and not list(mine(derived).parent.rglob("*.zst"))


def test_every_kind_of_file_is_read_the_same(derived, add, tmp_path):
    raw, zipped = lines(), tmp_path / "x.zip"
    with zipfile.ZipFile(zipped, "w") as z:
        z.writestr("events_777_grid.jsonl", raw)
    found = []
    for each in (raw, zstd.compress(raw), gzip.compress(raw), zipped.read_bytes()):
        found.append(add(each))
        imports.remove(derived, DEFAULT, "777")
    assert found == found[:1] * 4


@pytest.mark.parametrize(("raw", "why"), [
    (b"", "empty"), (b"hello", "not a GRID match file"), (b"{}\n", "not a GRID match file"), (b'{"seriesId": "../../x", "events": []}\n', "not a GRID match file"),
    (b"[1]\n", "not a GRID match file"), (zstd.compress(lines())[:-20], "damaged"), (b"PK\x03\x04rest", "damaged"), (lines()[:-30], "damaged")])
def test_a_file_that_is_no_match_is_refused_and_leaves_nothing_behind(derived, add, raw, why):
    with pytest.raises(Refused, match=why):
        add(raw)
    assert not mine(derived).exists() and not list(derived.rglob("*.zst"))


@pytest.mark.parametrize(("how", "why"), [
    ({"title": "lol"}, "VALORANT only"), ({"finished": False}, "no map in this file was finished"), ({"valid": False}, "invalid"),
    ({"event": "Game Changers BR - Split 1 2026 (Groups: A)"}, "from Game Changers BR 2026"),
    ({"teams": (("8", "X", 1), ("9", "Y", 0))}, "neither team played"), ({"sid": "1" * 40}, "not a GRID match file"),
    ({"teams": ((RED, "Red", 0), (BLUE, "Blue", 1))}, "could be used")])
def test_a_match_that_would_spoil_the_counts_is_refused(derived, add, how, why):
    with pytest.raises(Refused, match=why):
        add(**how)
    assert not mine(derived).exists() and not list(derived.rglob("*.zst"))


def test_no_match_is_ever_counted_twice(derived, add, tmp_path):
    add()
    with pytest.raises(Refused, match="already added"):
        add()
    write_sheets(tmp_path / "data", [game("a"), game("b"), game("779")]), write_feed(tmp_path / "data", "779")
    store.build_store(tmp_path / "data", derived / "matches.duckdb")
    with pytest.raises(Refused, match="already in Game Changers NA 2026"):
        add(sid="779")


def test_an_event_we_have_no_league_for_can_join(derived, add):
    assert add(event="Game Changers Championship - 2026 (Swiss: Swiss)")["rounds"] == 1


def test_the_copy_is_made_again_when_the_league_is_read_again(derived, add, tmp_path):
    add(), add(sid="778")
    assert imports.refresh(derived, DEFAULT) == 0  # nothing is newer
    write_sheets(tmp_path / "data", [game("a"), game("b"), game("c"), game("778")])  # the organizers now have 778 too
    for sid in ("c", "778"):
        write_feed(tmp_path / "data", sid)
    store.build_store(tmp_path / "data", derived / "matches.duckdb")
    assert imports.refresh(derived, DEFAULT) == 1
    assert played(mine(derived)) == [("777",), ("778",), ("a",), ("b",), ("c",)]
    assert [m["series"]["series_id"] for m in imports.kept(mine(derived).parent)] == ["777"]


def test_a_lost_copy_is_made_again_with_every_import(derived, add):
    add()
    mine(derived).unlink()
    add(sid="778")
    assert played(mine(derived)) == [("777",), ("778",), ("a",), ("b",)]


def test_the_copy_has_its_own_name_and_the_leagues_own_settings():
    copy = with_mine(DEFAULT)
    assert (copy.name, copy.us, copy.wider, find(copy.id)) == ("Game Changers NA 2026 + yours", DEFAULT.us, DEFAULT.wider, copy)
    assert without_mine(copy) is DEFAULT is without_mine(DEFAULT) and find("nope.mine") is None and copy.id not in BY_ID


def test_the_page_can_add_list_and_remove_a_match(derived, monkeypatch):
    monkeypatch.setattr(server, "drawing", lambda *_: ({}, {}))  # the made-up maps have no start positions to draw
    monkeypatch.setenv("STL_DATA_DIR", str(derived.parent / "data"))
    answers = server.Answers(derived)
    assert [x["id"] for x in answers.leagues({})["leagues"]][:2] == ["gc-na-2026", "gc-br-2026"]
    upload = derived / "up"
    upload.write_bytes(lines())
    told = answers.bring("gc-na-2026", lambda league: imports.add(derived, league, upload))
    assert [(m["id"], m["title"], m["maps"], m["rounds"], m["open"]) for m in told["matches"]] == [("777", "Red vs Blue", ["testmap"], 1, RED)]
    assert [(x["id"], x["read"]) for x in answers.leagues({})["leagues"]][:2] == [("gc-na-2026", True), ("gc-na-2026.mine", True)]
    both, own = answers.of("gc-na-2026.mine"), answers.of("gc-na-2026")
    assert [t["maps"][0]["matches"] for t in both.choices({})["teams"]] == [3, 3] and [t["maps"][0]["matches"] for t in own.choices({})["teams"]] == [2, 2]
    assert both.zones == own.zones  # a place means the same in both
    with pytest.raises(server.Problem) as refused:
        answers.bring("gc-na-2026.mine", lambda league: imports.add(derived, league, upload))
    assert refused.value.body["problem"] == "refused" and len(both.choices({})["teams"]) == 2  # and the copy still opens
    assert answers.bring("gc-na-2026.mine", lambda league: imports.remove(derived, league, "777"))["matches"] == []
    with pytest.raises(server.Problem, match="not added any"):
        answers.of("gc-na-2026.mine").choices({})


def test_only_our_own_signed_in_page_can_import(ask, monkeypatch):  # noqa: F811
    monkeypatch.setattr(server.Answers, "bring", lambda *_: pytest.fail("it was imported"))
    for path in ("/api/import?league=gc-na-2026", "/api/forget?league=gc-na-2026&match=1"):
        assert ask(path, how="POST")[0] == 403
        assert ask(path, how="POST", Origin="https://evil.example")[0] == 403
        assert ask(path, host="localhost:5", how="POST", Origin="http://localhost:5", Cookie="")[0] == 401
        assert ask(path)[0] == 404  # never by following a link
    assert ask("/api/import", host="localhost:5", how="POST", Origin="http://localhost:5")[0] == 413  # nothing was sent
