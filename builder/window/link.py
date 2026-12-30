"""The server's end of the window (builder/window/__init__.py says what goes over the pipes)."""

from __future__ import annotations

import importlib.util
import itertools
import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
START_WAIT = 45.0  # seconds for the window to show itself, a slow disk's first start included; then the browser opens instead
SYSTEM_PYTHON = "/usr/bin/python3"  # Linux: the one the distribution's WebKitGTK bindings belong to


class NoWindow(RuntimeError):
    """The window can't be used: said in plain words."""


def folder() -> Path:
    """Where the window's browser parts keep what a browser keeps, for this user on this PC. Not inside data/, which is copied
    to other PCs."""
    if own := os.environ.get("POE2_WINDOW_DIR"):
        return Path(own)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "PoE2 Builder" / "window"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "poe2-builder" / "window"


def command() -> list[str]:
    """How the window is started here; NoWindow with the reason when it can't be."""
    if sys.platform == "win32":
        if importlib.util.find_spec("webview") is None:
            raise NoWindow("the window needs the package pywebview, which isn't installed")
        return [sys.executable, "-X", "utf8", "-m", "builder.window.windows"]
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise NoWindow("there is no screen to open a window on")
    if not shutil.which(SYSTEM_PYTHON):
        raise NoWindow(f"the window needs the system's own Python ({SYSTEM_PYTHON})")
    if not linux_ready():
        raise NoWindow("the system's web view (WebKitGTK) is missing")
    return [SYSTEM_PYTHON, "-X", "utf8", "-m", "builder.window.linux"]


def linux_ready() -> bool:
    """Whether the system's own Python finds GTK and WebKitGTK."""
    look = "import gi; gi.require_version('Gtk', '3.0'); assert gi.Repository.get_default().enumerate_versions('WebKit2')"
    return subprocess.run([SYSTEM_PYTHON, "-c", look], capture_output=True).returncode == 0


class Window:
    """One window: started once, spoken to from any thread."""

    def __init__(self, start: list[str] | None = None, on_closed: Callable[[], None] | None = None,
                 busy: Callable[[], bool] | None = None) -> None:
        self.start_with, self.on_closed = start, on_closed
        self.busy = busy  # whether something would be lost if the window closed now
        self.process: subprocess.Popen | None = None
        self.shown = threading.Event()
        self.over = threading.Event()
        self.why: str | None = None  # why it failed
        self.trade: dict = {"state": "closed", "status": None}  # what the trade site's view shows
        self.moved = threading.Event()  # the view has shown another page since this was cleared
        self._write = threading.Lock()
        self._ids = itertools.count(1)
        self._waiting: dict[int, tuple[threading.Event, dict]] = {}

    # Starting and ending ---------------------------------------------------------------------------------------------

    def open(self, wait: float = START_WAIT) -> None:
        """Start it and wait until it shows; NoWindow when it doesn't."""
        env = {**os.environ, "POE2_WINDOW_DIR": str(folder()), "PYTHONPATH": str(ROOT)}
        # (Windows: a start without any console gives a venv's python a visible one of its own, LANE_RULES 25 Nov)
        quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        try:
            self.process = subprocess.Popen(self.start_with or command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            cwd=ROOT, env=env, text=True, encoding="utf-8", bufsize=1, **quiet)
        except OSError as error:
            raise NoWindow(f"the window didn't start ({error})") from None
        threading.Thread(target=self._read, daemon=True).start()
        self.shown.wait(wait)
        if self.alive and self.shown.is_set() and not self.why:
            return
        why = self.why or ("the window closed while starting" if self.over.is_set() else f"no window after {wait:.0f} s")
        self.close()
        raise NoWindow(why)

    @property
    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None and not self.over.is_set()

    def close(self) -> None:
        """Close it, and end its program should it hang."""
        self.on_closed = None
        self.tell(do="close")
        if self.process is not None:
            try:
                self.process.wait(5)
            except subprocess.TimeoutExpired:
                self.process.kill()

    # Speaking --------------------------------------------------------------------------------------------------------

    def tell(self, **what) -> bool:
        """Send one line; False when nobody is there."""
        if not self.alive:
            return False
        try:
            with self._write:
                self.process.stdin.write(json.dumps(what) + "\n")
                self.process.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def ask(self, method: str, path: str, body: dict | None = None, timeout: float = 30.0) -> dict:
        """One lookup from the trade site's own page: {"status", "headers", "body"}; NoWindow when it couldn't be made."""
        number = next(self._ids)
        done, answer = self._waiting.setdefault(number, (threading.Event(), {}))
        try:
            if not self.tell(do="ask", id=number, method=method, path=path, body=body):
                raise NoWindow("the window is closed")
            if not done.wait(timeout):
                raise NoWindow(f"no answer from the trade site in {timeout:.0f} s")
        finally:
            self._waiting.pop(number, None)
        if "error" in answer:
            raise NoWindow(answer["error"])
        return answer

    def _read(self) -> None:
        for line in self.process.stdout:
            try:
                said = json.loads(line)
            except ValueError:
                continue  # (a library's own print)
            what = said.pop("is", None)
            if what == "shown":
                self.shown.set()
            elif what == "failed":
                self.why = said.get("why")
                self.shown.set()
            elif what == "trade":
                self.trade = said
                self.moved.set()
            elif what == "closing":
                self.tell(do="question" if self.busy and self.busy() else "close")
            elif what == "answer" and (waiting := self._waiting.get(said.pop("id", None))):
                waiting[1].update(said)
                waiting[0].set()
        self.over.set()
        self.shown.set()
        for done, answer in list(self._waiting.values()):
            answer["error"] = "the window was closed"
            done.set()
        if self.on_closed:
            self.on_closed()
