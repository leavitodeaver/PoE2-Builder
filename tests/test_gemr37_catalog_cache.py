"""(GEMR37, SEARCHB37's profile POE2T35002) The Open Wound model's export read is cached: newest_game_dir per root for a
few seconds, is_1_0_export per folder, open_wound_taken per folder. Same numbers, no per-call glob."""

from __future__ import annotations

import time
from pathlib import Path

from builder import live_build
from builder.preview import supports_gem2
from builder.search import support10_data as d


def _uncached_newest(root: Path) -> Path:
    found = [p for p in root.glob("game-*") if p.is_dir() and p.name[5:].isdigit() and (p / "tables").is_dir()]
    return max(found, key=lambda p: int(p.name[5:]))


def test_open_wound_taken_is_the_same_number_and_cheap():
    folder = d.newest_game_dir()
    assert folder == _uncached_newest(d.ROOT)
    want = (d.game_value("Open Wound", r"physical_damage_taken", supports_gem2.OPEN_WOUND_TAKEN, folder)[0]
            if d._is_1_0_export.__wrapped__(str(folder)) else supports_gem2.OPEN_WOUND_TAKEN)
    assert supports_gem2.open_wound_taken() == want
    start = time.perf_counter()
    for _ in range(500):
        supports_gem2.open_wound_taken()
    assert time.perf_counter() - start < 0.5  # (uncached: ~0.26 s a call)


def test_newest_game_dir_sees_a_new_export_once_the_stamp_is_re_read(tmp_path, monkeypatch):
    for build in ("100", "200"):
        (tmp_path / f"game-{build}" / "tables").mkdir(parents=True)
    assert d.newest_game_dir(tmp_path).name == "game-200"
    (tmp_path / "game-300" / "tables").mkdir(parents=True)
    monkeypatch.setattr(live_build, "RECHECK_SECONDS", -1.0)  # (REL11: the hold is live_build's now; read at once)
    assert d.newest_game_dir(tmp_path).name == "game-300"


def test_open_wound_taken_falls_back_without_an_export(monkeypatch):
    def missing(root=d.ROOT):
        raise FileNotFoundError("no export")

    monkeypatch.setattr(d, "newest_game_dir", missing)
    assert supports_gem2.open_wound_taken() == supports_gem2.OPEN_WOUND_TAKEN
