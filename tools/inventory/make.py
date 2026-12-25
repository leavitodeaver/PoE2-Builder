"""Makes the inventory of everything in the game again, after a patch or after our code changed (INVENTORY1).

    python tools/inventory/make.py <staging folder> <snapshot folder> <PoB dump folder> <out dir> [folder for the finished table]

  staging folder    data/staging-game-<version>: the game's own tables and text (read only)
  snapshot folder   data/snapshot-<version>: live.json, what is on sale or drops now (read only)
  PoB dump folder   data/pob-<pin>-...: coverage.json, coverage-report.json, gems, uniques, bases, mechanics for that version
  out dir           a work folder of yours (never in the repo: the tables hold the game's text)

About three minutes, at most two processes at a time. everything.tsv has one row for each stat of each thing:
state | counts (the same without "can we choose it") | boss | boss_adds | mapping | offered | number | proof | evidence | missing.
proof: audited (read by hand against the game), test (a test of ours names the reader), static (a reader was found that
reaches the score; nobody ran it), none (said to be read, not shown). Then numbers.md, overcounts.tsv, open.tsv,
pob_sample.tsv and pob_numbers.tsv (see summary.py and pob_sample.py).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def side_by_side(*jobs: list) -> None:
    running = [(j, subprocess.Popen([sys.executable, "-X", "utf8", str(HERE / j[0]), *map(str, j[1:])], cwd=ROOT)) for j in jobs]
    failed = [j[0] for j, p in running if p.wait()]
    if failed:
        raise SystemExit(f"stopped: {', '.join(failed)} failed")


def main(staging: Path, snapshot: Path, dump: Path, out: Path, finished: Path | None = None) -> None:
    began = time.time()
    out.mkdir(parents=True, exist_ok=True)
    audits = next((p / "scratch/manager/pobaudit" for p in ROOT.parents if (p / "scratch/manager/pobaudit").is_dir()), ROOT / "scratch/manager/pobaudit")
    side_by_side(["readers.py", out], ["things.py", staging, snapshot, dump, out])
    side_by_side(["classify.py", dump, audits, out])
    side_by_side(["pob_sample.py", dump, out], ["summary.py", dump, out])
    side_by_side(["gaps.py", out, audits.parent / "MISSING_LIST.md"])
    if finished:
        finished.mkdir(parents=True, exist_ok=True)
        for name in ("everything.tsv", "numbers.md", "overcounts.tsv", "open.tsv", "pob_sample.tsv", "real_gaps.tsv"):
            shutil.copyfile(out / name, finished / name)
    print(f"done in {time.time() - began:.0f} s")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:6]))
