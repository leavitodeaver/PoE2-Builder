"""Usage: uv run python -m builder.web [--port 8765] [--no-browser]

Without --port, the first free port from 8765 is used; if this very page (same folder, passive tree and
rules) is already running, the browser just opens it (so double-clicking the launcher twice is harmless).
"""

from __future__ import annotations

import argparse
import http.client
import json
import socket
import threading
import urllib.request
import webbrowser

import uvicorn

from builder.web.identity import described, identity

FIRST_PORT = 8765


def running_page(port: int) -> dict | None:
    """The identity (builder/web/identity.py) of the PoE2 Builder answering on this port; None when nothing or something
    else does, or a copy from before pages said which one they are: it can't be told apart, so it isn't taken for ours."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/identity", timeout=2) as response:
            found = json.load(response)
    except (OSError, ValueError, http.client.HTTPException):
        return None
    return found if isinstance(found, dict) and found.get("app") == "PoE2 Builder" else None


def port_free(port: int) -> bool:
    """Can this port be listened on? (Asked by taking it: a try to connect to a closed port takes Windows about 2 s.)"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # (Windows: else a port another program holds can be taken twice)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def choose_port(first: int = FIRST_PORT, count: int = 20) -> tuple[int | None, bool, list[tuple[int, dict]]]:
    """(the port, whether this very PoE2 Builder is already running there, the other ones found running). The port is None
    when none is free. (UI10, FRESH_AUDIT A5) The 0.5 launcher opened a running 1.0 page: only a page of the same folder,
    tree and rules is ours, wherever in the range it is; another one keeps its port and we take a free one."""
    mine, free, others = identity(), None, []
    for port in range(first, first + count):
        if port_free(port):
            free = port if free is None else free
        elif (found := running_page(port)) == mine:
            return port, True, others
        elif found:
            others.append((port, found))
    return free, False, others


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the PoE2 Builder web page locally.")
    parser.add_argument("--port", type=int, help=f"default: the first free port from {FIRST_PORT}")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    port = args.port
    if port is None:
        port, ours, others = choose_port()
        for other, who in others:
            print(f"Another PoE2 Builder is running at http://127.0.0.1:{other}/ ({described(who)}); leaving it as it is.")
        if ours:
            url = f"http://127.0.0.1:{port}/"
            print(f"PoE2 Builder is already running at {url}; opening it.")
            if not args.no_browser:
                webbrowser.open(url)
            return
        if port is None:
            raise SystemExit(f"No free port between {FIRST_PORT} and {FIRST_PORT + 19}.")

    url = f"http://127.0.0.1:{port}/"
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    # (UI1) the game's own art and font, extracted once from the user's game install in the background
    from builder.web import gameart

    gameart.ensure_background()
    print(f"PoE2 Builder is running at {url} ({described(identity())})")
    print("Keep this window open while you use it. Close it to stop.")
    uvicorn.run("builder.web.app:app", host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
