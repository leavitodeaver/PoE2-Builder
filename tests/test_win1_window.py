"""(WIN1) The tool's own window, the server's end of it: a small program stands in for the window, so no window opens here.

The real window is tried on a hidden desktop by hand (scratch/win1); the trade site is never asked by any test.
"""

import sys
import threading
import time

import pytest

from builder import window
from builder.web import __main__ as launcher
from builder.window import windows
from builder.window.link import NoWindow, Window

# A window that does as it is told: {"do": "ask"} is answered from the path, "/slow" never
STAND_IN = """
import json, sys
def say(**what): print(json.dumps(what), flush=True)
print("a library's own print", flush=True)
say(**{"is": "shown"})
for line in sys.stdin:
    said = json.loads(line)
    if said["do"] == "close": break
    if said["do"] == "trade": say(**{"is": "trade", "state": "check", "status": 403})
    if said["do"] == "ask" and said["path"] == "/die": sys.exit(1)
    if said["do"] == "ask" and said["path"] == "/no": say(**{"is": "answer", "id": said["id"], "error": "not on the trade site"})
    if said["do"] == "ask" and said["path"] == "/yes":
        say(**{"is": "answer", "id": said["id"], "status": 200, "headers": {"Retry-After": "5"}, "body": json.dumps(said["body"])})
"""


def program(tmp_path, text: str) -> list[str]:
    path = tmp_path / "shell.py"
    path.write_text(text, encoding="utf-8")
    return [sys.executable, "-X", "utf8", str(path)]


@pytest.fixture
def shell(tmp_path):
    found = Window(program(tmp_path, STAND_IN))
    found.open(20)
    yield found
    found.close()


def test_a_lookup_and_its_answer(shell):
    answer = shell.ask("POST", "/yes", {"query": "Mjölner"}, 10)
    assert (answer["status"], answer["headers"], answer["body"]) == (200, {"Retry-After": "5"}, '{"query": "Mj\\u00f6lner"}')
    with pytest.raises(NoWindow, match="not on the trade site"):
        shell.ask("GET", "/no", timeout=10)
    with pytest.raises(NoWindow, match="no answer from the trade site in 0 s"):
        shell.ask("GET", "/slow", timeout=0.3)
    assert shell._waiting == {}


def test_what_the_trade_view_shows_is_known(shell):
    assert shell.trade["state"] == "closed"
    shell.tell(do="trade", words="", path="/trade2")
    until = time.monotonic() + 10
    while shell.trade["state"] == "closed" and time.monotonic() < until:
        time.sleep(0.02)
    assert shell.trade == {"state": "check", "status": 403}


def test_a_window_closed_by_its_user_ends_the_waiting_lookup_and_tells_the_server(tmp_path):
    closed = threading.Event()
    shell = Window(program(tmp_path, STAND_IN), on_closed=closed.set)
    shell.open(20)
    with pytest.raises(NoWindow, match="the window was closed"):
        shell.ask("GET", "/die", timeout=10)
    assert closed.wait(5) and not shell.alive and shell.tell(do="front") is False


@pytest.mark.parametrize("text, why", [
    ('print(\'{"is": "failed", "why": "no browser part"}\', flush=True); input()', "no browser part"),
    ("", "closed while starting"),
    ("input()", "no window after 1 s"),
])
def test_a_window_that_cannot_start_says_why(tmp_path, text, why):
    shell = Window(program(tmp_path, text))
    with pytest.raises(NoWindow, match=why):
        shell.open(1.0 if "no window" in why else 20)
    assert shell.process.poll() is not None  # nothing left running


def test_without_a_window_the_browser_opens(monkeypatch, tmp_path, capsys):
    opened = []
    monkeypatch.setattr(launcher.webbrowser, "open", opened.append)
    monkeypatch.setattr(window, "current", Window(program(tmp_path, "")))
    launcher.show_page("http://127.0.0.1:1/", 1, window.current)
    assert opened == ["http://127.0.0.1:1/"] and window.current is None
    assert "opening the page in your browser instead" in capsys.readouterr().out


def test_only_the_pace_and_the_refusals_are_read_of_an_answer():
    names = {name.lower() for name in windows.ANSWER_HEADERS}
    assert {"retry-after", "cf-mitigated", "x-rate-limit-ip-state"} <= names
    assert all(name.startswith("x-rate-limit-") or name in ("retry-after", "cf-mitigated") for name in names)
