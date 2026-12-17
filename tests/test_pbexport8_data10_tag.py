"""(PBEXPORT8, 17 Dec) replay.rules_tag() runs on every PoB bridge call. data10.tag() resolves the overlay once, and the
manifest is read once per file version, so the tag costs about a third of what it did. It must give the same answer as the
old `("-d10-" + stamp()) if active() else ""` in every state. No real PoB."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from builder.pob import data10, replay


def _overlay(folder: Path, checks: dict | None, extra: str = "") -> Path:
    (folder / "Data").mkdir(parents=True, exist_ok=True)
    manifest = {"label": "t" + extra, "files": ["Data/Gems.lua"]}
    if checks is not None:
        manifest["checks"] = checks
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def _old_tag() -> str:
    return ("-d10-" + data10.stamp()) if data10.active() else ""


@pytest.fixture
def env(monkeypatch, tmp_path):
    for name in ("POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_RULES", "POE2_TREE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)
    return monkeypatch


GOOD = {"export": "ok", "sweep": {"report": "r.md"}}


@pytest.mark.parametrize("checks", [None, {"export": "failed", "sweep": {"report": "r"}}, {"export": "ok", "sweep": None}, GOOD])
@pytest.mark.parametrize("approve", [False, True])
@pytest.mark.parametrize("setting", [None, "1.0", "off", "junk"])
@pytest.mark.parametrize("rules", [None, "0.5"])
def test_tag_is_the_old_expression_in_every_state(env, tmp_path, checks, approve, setting, rules):
    over = _overlay(tmp_path / "o", checks)
    env.setenv("POE2_POB_DATA_DIR", str(over))
    if approve:
        (tmp_path / data10.APPROVAL_FILE).write_text(f"o {data10.stamp_of(over)}\n", encoding="utf-8")
    if setting is not None:
        env.setenv("POE2_POB_DATA", setting)
    if rules is not None:
        env.setenv("POE2_RULES", rules)
    assert data10.tag() == _old_tag()
    if rules is None and setting in (None, "1.0") and (setting == "1.0" or (checks == GOOD and approve)):
        assert data10.tag() == "-d10-" + data10.stamp_of(over) and replay.rules_tag().endswith(data10.tag())
    else:
        assert data10.tag() == ""


def test_no_overlay_folder_gives_no_tag(env, tmp_path):
    env.setenv("POE2_POB_DATA", "1.0")
    assert data10.overlay_dir() is None and data10.tag() == "" == _old_tag()


def test_a_rewritten_manifest_is_read_anew(env, tmp_path):
    over = _overlay(tmp_path / "o", GOOD)
    env.setenv("POE2_POB_DATA_DIR", str(over))
    first = data10.stamp_of(over)
    assert data10.stamp_of(over) == first  # the cached stamp
    _overlay(over, GOOD, extra="-remade")  # a re-made overlay: another label, so another stamp
    os.utime(over / "manifest.json", ns=(time.time_ns(), time.time_ns() + 10_000_000))
    assert data10.manifest(over)["label"] == "t-remade" and data10.stamp_of(over) != first


def test_the_cache_cannot_be_changed_through_what_manifest_returns(env, tmp_path):
    over = _overlay(tmp_path / "o", GOOD)
    data10.manifest(over)["label"] = "changed"
    assert data10.manifest(over)["label"] == "t"


def test_recording_the_sweep_leaves_the_cached_manifest_alone_until_the_file_moves(env, tmp_path):
    over = _overlay(tmp_path / "game-1", {"export": "ok", "sweep": None})
    (tmp_path / "current.txt").write_text("game-1\n", encoding="utf-8")
    assert not data10.checks_passed()
    assert data10.main(["sweep", "game-1", "scratch/x/READINESS.md"]) == 0
    assert data10.checks_passed() and data10.manifest(over)["checks"]["sweep"]["report"] == "scratch/x/READINESS.md"


def test_a_patched_active_or_stamp_still_moves_the_tag(monkeypatch):  # (PBEXPORT9: PERF185's memo test found it)
    from builder.pob import data10

    monkeypatch.setattr(data10, "active", lambda: False)
    assert data10.tag() == ""
    monkeypatch.setattr(data10, "active", lambda: True)
    monkeypatch.setattr(data10, "stamp", lambda: "abcd1234")
    assert data10.tag() == "-d10-abcd1234"
