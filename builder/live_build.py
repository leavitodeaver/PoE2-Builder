"""(REL11, AUDIT111's A67-577) ONE answer to "which game build's files do our models read": the build of the PoB data in
use, so one change (the manager's approval of an overlay, builder/pob/data10.py) moves PoB's numbers and ours together, and
an exported build nobody approved yet (data/game-<build>, newer) changes nothing.

Before this every reader took the newest data/game-<build> folder itself, while PoB follows data/pob-data-1_0's current.txt
and APPROVED: from the export's arrival to the approval (or for good, if the approval is taken back) a build was read half
on each patch.

live_build(): the game build of
1. the overlay PoB reads now (data10.active(): approved, or forced by POE2_POB_DATA / POE2_POB_DATA_DIR);
2. else the overlay the APPROVED marker names (the 0.5 rules, POE2_POB_DATA=off, or a newer current.txt not approved yet);
3. else None: no overlay was ever approved here, so the newest export is all there is.
game_dirs(root): the data/game-<build> folders to look in, in order: the live build's, then the older ones, newest first (a
reader goes on to the next when a folder lacks its table). Without a live build, or where <root> doesn't hold it (a test's
stand-in folder), every folder, newest first, as before."""
from __future__ import annotations

import os
import time
from pathlib import Path

from builder import ROOT

DATA = ROOT / "data"
RECHECK_SECONDS = 5.0  # (support10_data.STAMP_SECONDS' rule: how stale the answer may be after a switch; it is asked ~11,000
# times a search task, and reading the marker's and the folder's stamps costs ~1 ms on Windows)
_HELD: dict[tuple, tuple[float, tuple[Path, ...]]] = {}


def live_build() -> str | None:
    from builder.pob import data10

    folder = data10.overlay_dir() if data10.active() else data10.approved_dir()
    build = str(data10.manifest(folder).get("game_build") or "") if folder is not None else ""
    return build if build.isdigit() else None


def _all_dirs(root: Path) -> list[Path]:
    found = [p for p in Path(root).glob("game-*") if p.name[5:].isdigit() and (p / "tables").is_dir()]
    return sorted(found, key=lambda p: int(p.name[5:]), reverse=True)


def _read(root: Path) -> tuple[Path, ...]:
    dirs, live = _all_dirs(root), live_build()
    if live is None or not any(p.name == f"game-{live}" for p in dirs):
        return tuple(dirs)
    return tuple(p for p in dirs if int(p.name[5:]) <= int(live))


def game_dirs(root: Path | str = DATA) -> tuple[Path, ...]:
    """The export folders under `root` a reader looks in, in order (see above); () when there are none."""
    from builder.pob import data10

    key = (str(root), str(data10.OUT_DIR), data10.active, data10.overlay_dir,
           *(os.environ.get(k, "") for k in (data10.VARIABLE, data10.DIR_VARIABLE, "POE2_RULES")))
    now, held = time.monotonic(), _HELD.get(key)
    if held is None or now - held[0] > RECHECK_SECONDS:
        held = _HELD[key] = (now, _read(Path(root)))
    return held[1]


def game_dir(root: Path | str = DATA, *tables: str) -> Path | None:
    """The first of game_dirs(root) that holds every named table (tables/<name>.json), or None."""
    return next((p for p in game_dirs(root) if all((p / "tables" / f"{t}.json").exists() for t in tables)), None)
