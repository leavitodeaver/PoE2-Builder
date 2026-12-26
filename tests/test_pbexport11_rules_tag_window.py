"""(PBEXPORT11, 20 Dec) replay.rules_tag() over the REAL data folder checks its files (current.txt, APPROVED, the
overlay's manifest / Data, live.json) at most every TAG_RECHECK_SECONDS instead of on every PoB call (MECHR49's profile
POE2T35370: ~16 s of a ~42 s finalize). A changed APPROVED or current.txt is still seen once the window has passed, the
switches move the tag at once, and a stand-in folder (a test's tmp_path) is re-checked on every call. Pure."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.pob import data10, replay


def _overlay(folder: Path) -> Path:
    (folder / "Data").mkdir(parents=True, exist_ok=True)
    info = {"label": "t", "files": ["Data/Gems.lua"], "checks": {"export": "ok", "sweep": {"report": "r"}}}
    (folder / "manifest.json").write_text(json.dumps(info), encoding="utf-8")
    return folder


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def real_folder(monkeypatch, tmp_path):
    """data10 / replay pointed at a fake root whose data/pob-data-1_0 is the 'real' folder (the window applies)."""
    for name in ("POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_RULES", "POE2_TREE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("POE2_TREE", "0.5")  # (MISSING13, U255: unset is the live tree, whose stamp the tag would add)
    out = tmp_path / "data" / "pob-data-1_0"
    out.mkdir(parents=True)
    monkeypatch.setattr(replay, "ROOT", tmp_path)
    monkeypatch.setattr(data10, "ROOT", tmp_path)
    monkeypatch.setattr(data10, "OUT_DIR", out)
    clock = _Clock()
    monkeypatch.setattr(replay.time, "monotonic", clock)
    replay._TAG_MEMO.clear()
    yield out, clock, monkeypatch
    replay._TAG_MEMO.clear()


def test_a_changed_approval_or_current_txt_is_seen_after_the_window(real_folder):
    out, clock, env = real_folder
    assert replay._windowed(data10)
    over = _overlay(out / "game-1")
    (out / "current.txt").write_text("game-1\n", encoding="utf-8")
    assert replay.rules_tag() == "r10"  # checks pass, no approval yet
    (out / data10.APPROVAL_FILE).write_text(f"game-1 {data10.stamp_of(over)}\n", encoding="utf-8")
    clock.now += replay.TAG_RECHECK_SECONDS / 2
    assert replay.rules_tag() == "r10"  # inside the window: not stat'ed yet
    clock.now += replay.TAG_RECHECK_SECONDS
    on = "r10-d10-" + data10.stamp_of(over)
    assert replay.rules_tag() == on == replay._rules_tag()  # the new approval, seen
    (out / data10.APPROVAL_FILE).write_text("game-1 00000000\n", encoding="utf-8")  # same size, withdrawn
    clock.now += replay.TAG_RECHECK_SECONDS
    assert replay.rules_tag() == "r10" == replay._rules_tag()
    (out / data10.APPROVAL_FILE).write_text(f"game-1 {data10.stamp_of(over)}\n", encoding="utf-8")
    clock.now += replay.TAG_RECHECK_SECONDS
    assert replay.rules_tag() == on
    _overlay(out / "game-2")
    (out / "current.txt").write_text("game-2\n", encoding="utf-8")  # a new current.txt: game-2 isn't approved
    clock.now += replay.TAG_RECHECK_SECONDS
    assert replay.rules_tag() == replay._rules_tag() == "r10"


def test_switches_and_patched_functions_move_the_tag_inside_the_window(real_folder):
    out, clock, env = real_folder
    assert replay.rules_tag() == "r10"
    env.setenv("POE2_RULES", "0.5")
    assert replay.rules_tag() == "r05"  # same clock: the switch is seen at once
    env.delenv("POE2_RULES")
    env.setattr(data10, "tag", lambda: "-d10-feedbeef")
    assert replay.rules_tag() == "r10-d10-feedbeef"


def test_no_file_check_inside_the_window(real_folder):
    out, clock, env = real_folder
    replay.rules_tag()
    stats = []
    real = replay._stat_sig
    env.setattr(replay, "_stat_sig", lambda path: stats.append(path) or real(path))
    for _ in range(100):
        replay.rules_tag()
    assert stats == []
    clock.now += replay.TAG_RECHECK_SECONDS
    replay.rules_tag()
    assert stats  # one check after the window


def test_a_stand_in_folder_is_rechecked_every_call(monkeypatch, tmp_path):
    for name in ("POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_RULES", "POE2_TREE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("POE2_TREE", "0.5")  # (U255: as in real_folder)
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)
    monkeypatch.setattr(replay.time, "monotonic", lambda: 5.0)  # the clock never moves
    replay._TAG_MEMO.clear()
    try:
        assert not replay._windowed(data10)
        over = _overlay(tmp_path / "game-1")
        (tmp_path / "current.txt").write_text("game-1\n", encoding="utf-8")
        assert replay.rules_tag() == "r10"
        (tmp_path / data10.APPROVAL_FILE).write_text(f"game-1 {data10.stamp_of(over)}\n", encoding="utf-8")
        assert replay.rules_tag() == "r10-d10-" + data10.stamp_of(over)
    finally:
        replay._TAG_MEMO.clear()
