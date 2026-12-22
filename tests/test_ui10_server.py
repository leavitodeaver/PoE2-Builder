"""(UI10, 21 Dec 2026) FRESH_AUDIT A5 (the launchers), A8 (who may use the server) and A9 (the switched-off list). No PoB."""

import glob
import json
import pathlib
import re
import socket
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from builder.web import __main__ as launcher
from builder.web import guard, switched_off
from builder.web.identity import described, identity

ROOT = pathlib.Path(__file__).resolve().parents[1]
ME = "http://127.0.0.1:8765"


# A8: only this page ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path, headers, refused", [
    ("/", {"host": "127.0.0.1:8765"}, False),  # (a browser opening the page, or the launcher: no Origin)
    ("/api/runs", {"host": "127.0.0.1:8765", "origin": ME, "sec-fetch-site": "same-origin"}, False),
    ("/api/runs", {"host": "localhost:8765", "origin": "http://localhost:8765"}, False),
    ("/api/runs", {"host": "[::1]:8765", "origin": "http://[::1]:8765"}, False),
    ("/api/options", {"host": "127.0.0.1:8765"}, False),  # (a script on this PC)
    ("/", {"host": "127.0.0.1:8765", "sec-fetch-site": "cross-site"}, False),  # (a link to the page from another site)
    ("/api/runs", {"host": "127.0.0.1:8765", "origin": "https://evil.example"}, True),
    ("/api/runs", {"host": "127.0.0.1:8765", "origin": "null"}, True),  # (a sandboxed frame, a file)
    ("/api/runs", {"host": "127.0.0.1:8765", "origin": "http://127.0.0.1:9999"}, True),  # (another program's page)
    ("/api/requests", {"host": "127.0.0.1:8765", "sec-fetch-site": "cross-site"}, True),  # (an <img>: no Origin)
    ("/api/requests", {"host": "127.0.0.1:8765", "sec-fetch-site": "same-site"}, True),
    ("/api/requests", {"host": "evil.example:8765"}, True),  # (a name pointed at 127.0.0.1: DNS rebinding)
    ("/", {"host": "127.0.0.1.evil.example"}, True),
    ("/", {}, True),
    ("/", {"host": "["}, True),
])
def test_who_may_use_the_server(path, headers, refused):
    assert (guard.refusal(path, headers) is not None) == refused, guard.refusal(path, headers)


def test_the_app_refuses_another_page():
    import uvicorn

    from builder.web.app import app

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()

    def ask(path, **headers):
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={k.replace("_", "-"): v for k, v in headers.items()})
        try:
            with urllib.request.urlopen(request, timeout=20) as answer:
                return answer.status, json.load(answer)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)
    try:
        assert ask("/api/identity") == (200, identity())
        assert ask("/api/requests", Origin="https://evil.example")[0] == 403
        assert ask("/api/requests", Host="evil.example")[0] == 403
        status, body = ask("/api/requests", Sec_Fetch_Site="cross-site")
        assert status == 403 and "another address" in body["detail"]
        assert launcher.running_page(port) == identity()
    finally:
        server.should_exit = True
        thread.join(timeout=10)


# A5: a launcher opens its own page ---------------------------------------------------------------------------------------

class Page:
    """A small real server answering /api/identity with `who` (or 404 for None: a copy from before UI10, or another program)."""

    def __init__(self, who):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                body = json.dumps(who or {"detail": "Not Found"}).encode()
                self.send_response(200 if who else 404)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def test_the_0_5_launcher_leaves_a_running_1_0_page_alone():
    other = {**identity(), "tree": "0.5" if identity()["tree"] != "0.5" else "1.0"}
    with Page(other) as page:
        port, ours, others = launcher.choose_port(page.port, 10)
    assert not ours and port != page.port, "it opened the other tree's page"
    assert others == [(page.port, other)] and "tree" in described(other)


def test_this_very_page_is_opened_again():
    with Page(identity()) as page:
        assert launcher.choose_port(page.port, 1) == (page.port, True, [])


@pytest.mark.parametrize("who", [None, {"app": "something else"}, ["a list"]])
def test_a_page_that_does_not_say_is_not_ours(who):
    with Page(who) as page:
        assert launcher.running_page(page.port) is None
        assert launcher.choose_port(page.port, 1) == (None, False, [])


def test_a_program_that_is_no_web_server(monkeypatch):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]

    def answer():
        connection, _ = listener.accept()
        connection.recv(1000)
        connection.sendall(b"what?\r\n\r\n")
        connection.close()
    threading.Thread(target=answer, daemon=True).start()
    try:
        assert launcher.running_page(port) is None and not launcher.port_free(port)
    finally:
        listener.close()
    assert launcher.port_free(port)


def test_the_tree_and_rules_are_part_of_who_it_is(monkeypatch):
    monkeypatch.setenv("POE2_TREE", "1.0")
    monkeypatch.delenv("POE2_TREE_FILE", raising=False)
    ten = identity()
    monkeypatch.setenv("POE2_TREE", "0.5")
    assert identity() != ten and identity()["folder"] == ten["folder"]
    monkeypatch.setenv("POE2_TREE", "1.0")
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert identity() != ten


# A9: what the search doesn't try -----------------------------------------------------------------------------------------

def switch_defaults() -> dict[str, set[str]]:
    """{POE2_ variable: the defaults the search's code reads it with}, from the source text."""
    found: dict[str, set[str]] = {}
    for path in glob.glob(str(ROOT / "builder" / "search" / "*.py")):
        text = pathlib.Path(path).read_text(encoding="utf-8")
        named = dict(re.findall(r'^([A-Z][A-Z0-9_]*)\s*=\s*"(POE2_[A-Z0-9_]+)"', text, re.M))
        for quote, name, default in re.findall(r'environ\.get\(\s*("?)([A-Z][A-Z0-9_]+)\1\s*,\s*"([^"]*)"', text):
            variable = name if quote else named.get(name)
            if variable:
                found.setdefault(variable, set()).add(default)
    return found


def test_every_listed_switch_is_off_in_the_code():
    defaults = switch_defaults()
    assert len({s for s, _ in switched_off.ROWS}) == len(switched_off.ROWS)
    for switch, text in switched_off.ROWS:
        assert switch in defaults, f"{switch} isn't read any more: take '{text}' out of switched_off.ROWS"
        assert defaults[switch] <= set(switched_off.OFF), f"{switch} is on by default now: take '{text}' out of switched_off.ROWS"


def test_a_switch_turned_on_leaves_the_list(monkeypatch):
    for switch, _ in switched_off.ROWS:
        monkeypatch.delenv(switch, raising=False)
    assert len(switched_off.rows()) == len(switched_off.ROWS)
    monkeypatch.setenv("POE2_SEARCH_TIMELESS", "1")
    assert "POE2_SEARCH_TIMELESS" not in [r["switch"] for r in switched_off.rows()]
