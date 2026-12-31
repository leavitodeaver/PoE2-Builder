"""Usage: uv run python -m builder.web [--port 8765] [--browser | --no-browser]

The page opens in a window of its own (builder/window); --browser opens it in your browser instead, as it does by itself
where the window can't start; --no-browser opens nothing.

Without --port, the first free port from 8765 is used; if this very page (same folder, passive tree and
rules) is already running, its window comes to the front, or the browser opens it (so double-clicking the launcher twice
is harmless).
"""

from __future__ import annotations

import argparse
import http.client
import json
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from builder import window
from builder.web.identity import described, identity
from builder.window.link import NoWindow, Window, command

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


def search_runs() -> bool:
    """Whether a search is under way in this server; False while the page's code still loads."""
    page = sys.modules.get("builder.web.app")
    run = page.runs.current() if page is not None and hasattr(page, "runs") else None
    return run is not None and run.status == "running"


def to_front(port: int) -> bool:
    """Ask a PoE2 Builder already running to bring its own window up; False when it has none."""
    if sys.platform == "win32":  # (Windows lets the program the user just started hand on the right to come to the front)
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    try:
        request = urllib.request.Request(f"http://127.0.0.1:{port}/api/window/front", method="POST")
        with urllib.request.urlopen(request, timeout=5) as response:
            return bool(json.load(response).get("shown"))
    except (OSError, ValueError, http.client.HTTPException):
        return False


def show_page(url: str, port: int, shell: Window, wait: float = 120.0, instead: bool = True) -> str | None:
    """Open the window at once, and our page in it as soon as the server answers; the browser where there is no window
    (`instead`). None, or why there is none."""
    try:
        shell.open()
    except NoWindow as error:
        window.current, window.why_not = None, str(error)
        if instead:
            print(f"No window of its own ({error}); opening the page in your browser instead.")
            webbrowser.open(url)
        return str(error)
    until = time.monotonic() + wait
    while time.monotonic() < until and shell.alive and running_page(port) is None:
        time.sleep(0.2)
    shell.tell(do="page", url=f"{url}?window=1")  # (the page knows by this where it stands: static/window.js)
    return None


def no_window() -> str | None:
    """Why this PC can't open the window, known before trying; None when it may."""
    try:
        command()
    except NoWindow as error:
        return str(error)
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the PoE2 Builder web page locally.")
    parser.add_argument("--port", type=int, help=f"default: the first free port from {FIRST_PORT}")
    parser.add_argument("--browser", action="store_true", help="open the page in your browser, not in its own window")
    parser.add_argument("--no-browser", action="store_true", help="open nothing")
    args = parser.parse_args()

    port = args.port
    if port is None:
        port, ours, others = choose_port()
        for other, who in others:
            print(f"Another PoE2 Builder is running at http://127.0.0.1:{other}/ ({described(who)}); leaving it as it is.")
        if ours:
            url = f"http://127.0.0.1:{port}/"
            print(f"PoE2 Builder is already running at {url}; opening it.")
            if not args.no_browser and (args.browser or not to_front(port)):
                webbrowser.open(url)
            return
        if port is None:
            raise SystemExit(f"No free port between {FIRST_PORT} and {FIRST_PORT + 19}.")

    url = f"http://127.0.0.1:{port}/"
    server = uvicorn.Server(uvicorn.Config("builder.web.app:app", host="127.0.0.1", port=port, log_level="warning",
                                           timeout_graceful_shutdown=3))

    def end() -> None:
        server.should_exit = True

    def open_window(instead: bool = False) -> str | None:
        window.current = Window(on_closed=end, busy=search_runs)
        return show_page(url, port, window.current, instead=instead)

    window.stop, window.open_now = end, open_window
    if args.browser:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    elif not args.no_browser:
        threading.Thread(target=open_window, args=(True,), daemon=True).start()
    # (UI1) the game's own art and font, extracted once from the user's game install in the background
    from builder.web import gameart

    gameart.ensure_background()
    print(f"PoE2 Builder is running at {url} ({described(identity())})")
    print("Keep this window open while you use it. Close it to stop." if args.browser or args.no_browser or no_window() else
          "Closing the PoE2 Builder window stops it.")
    try:
        server.run()
    finally:
        if window.current:
            window.current.close()


if __name__ == "__main__":
    main()
