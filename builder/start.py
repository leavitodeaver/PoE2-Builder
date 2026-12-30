"""What the double-click runs on Windows ("PoE2 Builder.bat", by pythonw: no console of its own): the server with a hidden console,
everything it prints in a log file, and a message when it stops with an error (WIN1; the manager, 30 Dec 2026).

The hidden console matters: without any, each helper program the server starts (node, git) would open a visible one. This
small program stays until the server ends, so that an error is seen even when the window is gone.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path

from builder.window.link import ROOT, folder


def open_log(home: Path):
    """A fresh log beside the last start's; another PoE2 Builder still writing in log.txt keeps it."""
    home.mkdir(parents=True, exist_ok=True)
    for name in ("log", *(f"log-{n}" for n in range(2, 10))):
        path = home / f"{name}.txt"
        try:
            if path.exists():
                path.replace(home / f"{name}-before.txt")
            return path, path.open("wb")
        except OSError:  # (in use)
            continue
    raise OSError(f"no log file can be written in {home}")


def last_lines(path: Path, count: int = 12) -> str:
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-count:])
    except OSError:
        return ""


def tell(words: str) -> None:
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, words, "PoE2 Builder", 0x10 | 0x10000)  # an error sign, in front


def main() -> int:
    path, log = open_log(folder().parent)
    python = Path(sys.executable).with_name("python.exe" if os.name == "nt" else Path(sys.executable).name)
    quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    with log:
        code = subprocess.Popen([str(python), "-u", "-X", "utf8", "-m", "builder.web", *sys.argv[1:]], cwd=ROOT, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "POE2_LOG": str(path)}, **quiet).wait()
    if code:
        tell(f"PoE2 Builder stopped with an error.\n\n{last_lines(path)}\n\nThe whole log: {path}")
    return code


if __name__ == "__main__":
    try:
        ended = main()
    except Exception as error:  # (pythonw shows nothing of it by itself)
        tell(f"PoE2 Builder didn't start: {error}")
        ended = 1
    sys.exit(ended)
