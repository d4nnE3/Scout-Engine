"""Opening the app in its own window, and starting it when it is already running. No test opens a real window."""

import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from c9hack import server, signin, window

HERE = "http://127.0.0.1:8765"


class Started:
    def __init__(self, code):
        self.code = code

    def wait(self, timeout):
        return self.code


@pytest.fixture
def opened(monkeypatch):
    """What was started and which pages went to the normal browser."""
    seen = {"commands": [], "browser": [], "code": 0}
    monkeypatch.setattr(window.subprocess, "Popen", lambda command, **how: seen["commands"].append((command, how)) or Started(seen["code"]))
    monkeypatch.setattr(window.webbrowser, "open", seen["browser"].append)
    monkeypatch.setattr(window, "find_browser", lambda: Path("/x/Google Chrome.app"))
    return seen


@pytest.mark.parametrize("system", ["darwin", "win32", "linux"])
def test_it_opens_one_window_of_its_own(opened, monkeypatch, system):
    monkeypatch.setattr(window.sys, "platform", system)
    window.show(HERE)
    [(command, how)] = opened["commands"]
    assert f"--app={HERE}" in command and not opened["browser"]
    assert how["start_new_session"]  # stopping the app must not close the person's browser
    assert command[:2] == ["open", "-na"] if system == "darwin" else command[0].endswith("Google Chrome.app")


def test_the_normal_browser_opens_when_asked_for_or_when_there_is_no_other_way(opened, monkeypatch):
    window.show(HERE, own_window=False)
    assert opened["browser"] == [HERE] and not opened["commands"]
    monkeypatch.setattr(window, "find_browser", lambda: None)
    window.show(HERE)
    assert opened["browser"] == [HERE] * 2 and not opened["commands"]


def test_the_normal_browser_opens_when_the_window_fails(opened, monkeypatch):
    monkeypatch.setattr(window.sys, "platform", "darwin")
    opened["code"] = 1
    window.show(HERE)
    assert opened["browser"] == [HERE]
    monkeypatch.setattr(window.subprocess, "Popen", lambda *_, **__: (_ for _ in ()).throw(FileNotFoundError()))
    window.show(HERE)
    assert opened["browser"] == [HERE] * 2


def test_chrome_comes_before_edge_on_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(window.sys, "platform", "win32")
    for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        monkeypatch.delenv(name, raising=False)
    assert window.find_browser() is None
    monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "own"))
    chrome, edge = tmp_path / "own" / window.WINDOWS[0], tmp_path / window.WINDOWS[1]
    for file, found in ((edge, edge), (chrome, chrome)):
        file.parent.mkdir(parents=True)
        file.touch()
        assert window.find_browser() == found


def test_a_mac_browser_kept_in_another_folder_is_found(tmp_path, monkeypatch):
    app = tmp_path / "Odd place" / "Google Chrome.app"
    app.mkdir(parents=True)
    monkeypatch.setattr(window.sys, "platform", "darwin")
    monkeypatch.setattr(window, "MAC", {"com.google.Chrome": "Not in the usual folders.app"})
    answer = subprocess.CompletedProcess([], 0, stdout=f"{tmp_path}/deleted.app\n{app}\n")
    monkeypatch.setattr(window.subprocess, "run", lambda *_, **__: answer)
    assert window.find_browser() == app


# ---- starting it twice

@pytest.fixture
def running(tmp_path):
    app = server.Server((server.HOST, 0), server.make_handler(server.Answers(tmp_path), signin.Gate(tmp_path)))
    threading.Thread(target=app.serve_forever, daemon=True).start()
    yield app.server_port
    app.shutdown()
    app.server_close()


def test_starting_it_twice_opens_another_window(running, opened, capsys):
    server.serve(running)
    assert len(opened["commands"]) == 1 and "already running" in capsys.readouterr().out
    server.serve(running, open_page=False)
    assert len(opened["commands"]) == 1


def test_another_program_on_the_port_is_never_opened(opened):
    with socket.create_server((server.HOST, 0)) as other:
        def reply():
            link, _ = other.accept()
            with link:
                link.recv(4096)
                link.sendall(b'HTTP/1.0 200 OK\r\n\r\n["not", "ours"]')
        threading.Thread(target=reply, daemon=True).start()
        port = other.getsockname()[1]
        with pytest.raises(SystemExit, match="in use by another program"):
            server.serve(port)
    assert not opened["commands"] and not opened["browser"]


@pytest.mark.skipif(sys.platform == "win32", reason="the starter is for a Mac")
def test_the_mac_starter_can_be_run():
    starter = Path(__file__).parents[1] / "SCOUT ENGINE.command"
    assert os.access(starter, os.X_OK) and subprocess.run(["sh", "-n", starter], check=False).returncode == 0
