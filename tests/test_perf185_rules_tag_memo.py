"""(PERF185) replay.rules_tag() is memoized on the switches, the patched data10 functions and the files it reads: the
same answer as the full read (_rules_tag) in every state, a re-read whenever one of them changes, and no full read
while nothing changed (POE2T30754: the full read cost 10-16 ms on every PoB call, ~180 s of a 214 s test). Pure."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.pob import data10, replay


def _overlay(folder: Path, checks: dict | None = None) -> Path:
    (folder / "Data").mkdir(parents=True, exist_ok=True)
    info = {"label": "t", "files": ["Data/Gems.lua"]}
    if checks is not None:
        info["checks"] = checks
    (folder / "manifest.json").write_text(json.dumps(info), encoding="utf-8")
    return folder


@pytest.fixture
def env(monkeypatch, tmp_path):
    for name in ("POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_RULES", "POE2_TREE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("POE2_TREE", "0.5")  # (MISSING13, U255: unset is the live tree now, whose tag carries the tree's own part)
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)
    replay._TAG_MEMO.clear()
    yield monkeypatch
    replay._TAG_MEMO.clear()


def _same() -> str:
    tag = replay.rules_tag()
    assert tag == replay._rules_tag()
    return tag


def test_no_full_read_while_nothing_changes(env):
    reads = []
    real = replay._rules_tag
    env.setattr(replay, "_rules_tag", lambda: reads.append(1) or real())
    for _ in range(50):
        replay.rules_tag()
    assert len(reads) == 1


def test_every_change_the_full_read_sees_moves_the_memo(env, tmp_path):
    assert _same() == "r10"  # no current.txt
    over = _overlay(tmp_path / "game-1", {"export": "ok", "sweep": {"report": "r"}})
    (tmp_path / "current.txt").write_text("game-1\n", encoding="utf-8")
    assert _same() == "r10"  # checks pass, no approval yet
    (tmp_path / data10.APPROVAL_FILE).write_text(f"game-1 {data10.stamp_of(over)}\n", encoding="utf-8")
    on = _same()
    assert on == "r10-d10-" + data10.stamp_of(over)
    (tmp_path / data10.APPROVAL_FILE).write_text("game-1 00000000\n", encoding="utf-8")  # same size, other approval
    assert _same() == "r10"
    (tmp_path / data10.APPROVAL_FILE).write_text(f"game-1 {data10.stamp_of(over)}\n", encoding="utf-8")
    assert _same() == on
    env.setenv("POE2_POB_DATA", "off")
    assert _same() == "r10"
    env.delenv("POE2_POB_DATA")
    assert _same() == on
    env.setenv("POE2_RULES", "0.5")
    assert _same() == "r05"
    env.delenv("POE2_RULES")
    env.setattr(data10, "active", lambda: False)  # a test's stand-in
    assert _same() == "r10"


def test_a_manifest_arriving_in_the_named_folder_is_seen(env, tmp_path):
    (tmp_path / "current.txt").write_text("game-2\n", encoding="utf-8")
    env.setenv("POE2_POB_DATA", "1.0")
    assert _same() == "r10"  # current.txt names a folder with no manifest yet
    over = _overlay(tmp_path / "game-2")
    assert _same() == "r10-d10-" + data10.stamp_of(over)


def test_a_patched_data10_tag_moves_the_memo(env):  # (PBEXPORT9: f7b7b6638's data10.tag(), which _rules_tag reads)
    assert _same() == "r10"
    env.setattr(data10, "tag", lambda: "-d10-feedbeef")
    assert _same() == "r10-d10-feedbeef"
