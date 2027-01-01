"""(OLD1, U263) The tests' folders and locks in the Windows Temp folder go again; nothing else there is touched."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import temp_folders

DAY = 86400


def old(path: Path, days: float) -> None:
    os.utime(path, (time.time() - days * DAY,) * 2)


def test_only_our_own_old_leftovers_go(tmp_path):
    made = {}
    for name, inside, days in [("poe2_costs_empty", None, 5), ("poe2_costs_file", "finalize_costs.json", 5),
                               ("poe2_costs_more", "notes.txt", 5), ("poe2_costs_young", None, 1), ("other_costs", None, 50),
                               ("queue1_home_x", None, 50)]:
        made[name] = tmp_path / name
        made[name].mkdir()
        if inside:
            (made[name] / inside).write_text("x", encoding="utf-8")
        old(made[name], days)
    for name, days in [("poe2-pytest-pools-a.lock", 5), ("poe2-pytest-pools-b.lock", 0.1), ("poe2-pytest-pools-c.txt", 5)]:
        made[name] = tmp_path / name
        made[name].write_text("", encoding="utf-8")
        old(made[name], days)
    assert temp_folders.sweep(str(tmp_path)) == 3
    assert sorted(set(made) - {p.name for p in tmp_path.iterdir()}) == ["poe2-pytest-pools-a.lock", "poe2_costs_empty", "poe2_costs_file"]


def test_it_stops_at_its_limit(tmp_path):
    for i in range(5):
        (tmp_path / f"poe2_costs_{i}").mkdir()
        old(tmp_path / f"poe2_costs_{i}", 5)
    assert temp_folders.sweep(str(tmp_path), most=2) == 2 and len(list(tmp_path.iterdir())) == 3


def test_a_process_takes_its_folder_with_it(tmp_path):
    code = "import temp_folders, os; f = temp_folders.own_costs_folder(); assert os.path.isdir(f); print(f)"
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parent, capture_output=True, text=True, timeout=60,
                          env={**os.environ, "TEMP": str(tmp_path), "TMP": str(tmp_path)})
    folder = Path(done.stdout.strip())
    assert done.returncode == 0 and folder.parent == tmp_path and not folder.exists(), done.stderr


def test_the_test_browsers_profile_goes_with_it():
    text = (Path(__file__).parent / "edge_drive.mjs").read_text(encoding="utf-8")
    assert text.index("process.on('exit'") < text.index("let targets;") and "fs.rmSync(profile" in text
