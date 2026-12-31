"""(OLD1, U263) What the tests put into the Windows Temp folder goes again: 19,382 folders poe2_costs_* and 301 files
poe2-pytest-pools-*.lock lay there on 31 December, one for every pytest process since the autumn. Only the tests make them
(checked: every mkdtemp / mkstemp / gettempdir in builder/, tools/, tests/ and benchmarks/); a run of the tool leaves none."""
from __future__ import annotations

import atexit
import os
import shutil
import tempfile
import time
from pathlib import Path

COSTS, POOLS = "poe2_costs_", "poe2-pytest-pools-"
OLD_DAYS = 2  # (a run lasts two hours at most: anything older was left by a process that ended or was stopped)


def own_costs_folder(config=None) -> str:
    """A folder of this process's own for its finalize costs, removed when the process ends."""
    folder = tempfile.mkdtemp(prefix=COSTS)
    if config is not None:
        config.add_cleanup(lambda: shutil.rmtree(folder, ignore_errors=True))
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    return folder


def sweep(root: str | None = None, most: int = 500, now: float | None = None) -> int:
    """Remove what stopped test processes left: folders of ours that hold at most their own costs file, and lock files, all
    older than OLD_DAYS and at most `most` of them (each takes about a millisecond). A folder with anything else in it stays."""
    before, gone = (time.time() if now is None else now) - OLD_DAYS * 86400, 0
    try:
        with os.scandir(root or tempfile.gettempdir()) as rows:
            for row in rows:
                if gone >= most:
                    break
                try:
                    if not row.name.startswith((COSTS, POOLS)) or row.stat(follow_symlinks=False).st_mtime > before:
                        continue
                    if row.name.startswith(POOLS):
                        if row.name.endswith(".lock") and row.is_file(follow_symlinks=False):
                            os.unlink(row.path)
                            gone += 1
                    elif row.is_dir(follow_symlinks=False) and {p.name for p in Path(row.path).iterdir()} <= {"finalize_costs.json"}:
                        (Path(row.path) / "finalize_costs.json").unlink(missing_ok=True)
                        os.rmdir(row.path)
                        gone += 1
                except OSError:
                    continue  # (another process holds it, or took it first)
    except OSError:
        pass
    return gone
