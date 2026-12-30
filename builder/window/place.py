"""Where the window opens on Windows: where and as large as it was closed last, always whole on a screen that is there now."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
from pathlib import Path

WIDE, HIGH = 1480, 940  # the first start's window, in points; smaller where the screen is
Box = tuple[int, int, int, int]  # left, top, right, bottom


class Placement(ctypes.Structure):
    _fields_ = [("length", wt.UINT), ("flags", wt.UINT), ("showCmd", wt.UINT), ("ptMin", wt.POINT), ("ptMax", wt.POINT),
                ("rcNormal", wt.RECT)]


class Monitor(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("whole", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]


def within(box: Box, work: Box) -> Box:
    """The box moved, and made smaller where it must be, to lie inside a screen's free area."""
    left, top, right, bottom = box
    wide, high = min(right - left, work[2] - work[0]), min(bottom - top, work[3] - work[1])
    left, top = max(work[0], min(left, work[2] - wide)), max(work[1], min(top, work[3] - high))
    return left, top, left + wide, top + high


def read(path: Path) -> dict | None:
    """{"at": box, "full": bool} of the last closing; None when there is none to use."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        left, top, right, bottom = (int(n) for n in found["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return {"at": (left, top, right, bottom), "full": bool(found.get("full"))} if right - left > 100 and bottom - top > 100 else None


def put(hwnd: int, last: dict | None, scale: float) -> None:
    """Place the window; the first time in the middle of the main screen."""
    user32 = ctypes.windll.user32
    user32.MonitorFromRect.restype = wt.HMONITOR
    at = wt.RECT(*(last["at"] if last else (0, 0, 1, 1)))
    screen = Monitor(cbSize=ctypes.sizeof(Monitor))
    # (2: the screen nearest to where it was, when that one is gone; 1: the main one)
    user32.GetMonitorInfoW(wt.HMONITOR(user32.MonitorFromRect(ctypes.byref(at), 2 if last else 1)), ctypes.byref(screen))
    work = (screen.work.left, screen.work.top, screen.work.right, screen.work.bottom)
    if last is None:
        wide, high = int(WIDE * scale), int(HIGH * scale)
        left, top = (work[0] + work[2] - wide) // 2, (work[1] + work[3] - high) // 2
        last = {"at": (left, top, left + wide, top + high), "full": False}
    made = Placement(length=ctypes.sizeof(Placement), showCmd=3 if last["full"] else 1, rcNormal=wt.RECT(*within(last["at"], work)))
    user32.SetWindowPlacement(wt.HWND(hwnd), ctypes.byref(made))


def keep(hwnd: int, path: Path) -> None:
    """Remember where it is; of a full-screen or minimized one, the size it goes back to."""
    now = Placement(length=ctypes.sizeof(Placement))
    if ctypes.windll.user32.GetWindowPlacement(wt.HWND(hwnd), ctypes.byref(now)):
        r = now.rcNormal
        full = now.showCmd == 3 or (now.showCmd == 2 and bool(now.flags & 2))  # (2: small now, full when it comes back)
        path.write_text(json.dumps({"at": [r.left, r.top, r.right, r.bottom], "full": full}), encoding="utf-8")


def front(hwnd: int) -> None:
    user32 = ctypes.windll.user32
    if user32.IsIconic(wt.HWND(hwnd)):
        user32.ShowWindow(wt.HWND(hwnd), 9)  # as it was before it was made small
    user32.SetForegroundWindow(wt.HWND(hwnd))
