"""How to get the window on a PC that can't open it yet: said on the page, and done by one click where that is safe (WIN1).

Safe means: Windows, the tool's own .venv inside its own folder (never another copy's), and uv there to do it. Then those of
pywebview and its helpers that are missing are added, in the versions and with the checksums of uv.lock; what is installed stays
as it is, so nothing the running server uses can change under it.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from builder.window.link import ROOT, SYSTEM_PYTHON, linux_ready

WANTED = "pywebview"
SIZE = "about 1 MB"  # the download: seven small files (uv.lock)
WEBVIEW2 = "https://developer.microsoft.com/microsoft-edge/webview2/"


def uv() -> str | None:
    home = Path.home() / ".local" / "bin" / ("uv.exe" if os.name == "nt" else "uv")
    return shutil.which("uv") or (str(home) if home.exists() else None)


def own_environment() -> bool:
    """Whether this server runs from the .venv inside its own folder, a real one (a link would be another copy's)."""
    mine = ROOT / ".venv"
    return mine.is_dir() and not mine.is_junction() and not mine.is_symlink() and Path(sys.prefix).resolve() == mine.resolve()


def way() -> dict:
    """{"why", "how", "click"}: why there is no window, how to get it, and whether one click does it."""
    if sys.platform != "win32":
        missing = not Path(SYSTEM_PYTHON).exists() or not linux_ready()
        return {"why": "the system's web view (WebKitGTK) is missing" if missing else "the system's web view (WebKitGTK) didn't start",
                "how": "Run ./setup-linux.sh once more, then ./start.sh." if missing else "Settings shows the log, with the reason.", "click": False}
    if importlib.util.find_spec("webview") is not None:
        return {"why": "Windows' own browser part (Microsoft Edge WebView2) didn't start",
                "how": f"Install WebView2 from {WEBVIEW2}, then start PoE2 Builder again.", "click": False}
    if own_environment() and uv():
        return {"why": "one small package is missing", "how": f"Get it here ({SIZE}, from pypi.org).", "click": True}
    return {"why": "one small package is missing", "how": "Run \"uv sync\" in PoE2 Builder's folder, then start it again.", "click": False}


def pinned(lock: Path = ROOT / "uv.lock", name: str = WANTED) -> list[str]:
    """`name` and everything it needs on Windows, as requirements with the lock's versions and checksums."""
    packages = {p["name"]: p for p in tomllib.loads(lock.read_text(encoding="utf-8"))["package"]}
    found, queue = {}, [name]
    while queue:
        if (one := queue.pop()) in found:
            continue
        package = packages[one]
        files = [*package.get("wheels", []), *([package["sdist"]] if package.get("sdist") else [])]
        found[one] = " ".join([f"{one}=={package['version']}", *(f"--hash={f['hash']}" for f in files)])
        queue += [d["name"] for d in package.get("dependencies", []) if not elsewhere(d.get("marker", ""))]
    return [found[key] for key in sorted(found)]


def elsewhere(marker: str) -> bool:
    """Whether a condition of uv.lock is for other systems. Any other condition counts as met: one package too many does no harm."""
    return "sys_platform != 'win32'" in marker or ("sys_platform == '" in marker and "sys_platform == 'win32'" not in marker)


def there(requirement: str) -> bool:
    try:
        return bool(importlib.metadata.version(requirement.split("==")[0]))
    except importlib.metadata.PackageNotFoundError:
        return False


def fetch() -> str | None:
    """Add the package; None when it worked, else what went wrong."""
    if not way()["click"]:
        return "this can't be done from the page here"
    with tempfile.TemporaryDirectory() as folder:
        wanted = Path(folder) / "window.txt"
        wanted.write_text("\n".join(p for p in pinned() if not there(p)) + "\n", encoding="utf-8")
        quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        try:
            done = subprocess.run([uv(), "pip", "install", "--python", sys.executable, "--no-deps", "--require-hashes", "-r", str(wanted)],
                                  cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, **quiet)
        except (OSError, subprocess.TimeoutExpired) as error:
            return str(error)
    importlib.invalidate_caches()
    if done.returncode or importlib.util.find_spec("webview") is None:
        return (done.stderr or "").strip()[-400:] or "the package didn't arrive"
    return None
