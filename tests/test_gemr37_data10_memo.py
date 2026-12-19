"""(GEMR37, the manager 19 Dec 17:32) data10.active() / pob_data_file() are memoised by the
settings and file stamps they read; a replaced data10 function (PBEXPORT9's rule), a changed setting or a new
approval is followed at once. No real PoB."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder import POB_DIR
from builder.pob import data10

GOOD = {"export": "ok", "sweep": {"report": "r.md"}}


def _overlay(folder: Path) -> Path:
    (folder / "Data").mkdir(parents=True, exist_ok=True)
    (folder / "Data" / "Misc.lua").write_text("-- overlay\n", encoding="utf-8")
    (folder / "manifest.json").write_text(json.dumps({"label": "t", "files": ["Data/Misc.lua"], "checks": GOOD}),
                                          encoding="utf-8")
    return folder


@pytest.fixture
def env(monkeypatch, tmp_path):
    for name in ("POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_RULES", "POE2_TREE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)
    monkeypatch.setattr(data10, "_MEMO", {})
    return monkeypatch


def test_a_changed_setting_is_seen_at_once(env, tmp_path):
    over = _overlay(tmp_path / "o")
    env.setenv("POE2_POB_DATA_DIR", str(over))
    env.setenv("POE2_POB_DATA", "1.0")
    assert data10.active() and data10.pob_data_file("Misc.lua") == over / "Data" / "Misc.lua"
    env.setenv("POE2_POB_DATA", "off")
    assert not data10.active() and data10.pob_data_file("Misc.lua") == Path(POB_DIR) / "src" / "Data" / "Misc.lua"


def test_an_approval_is_seen_at_once_and_a_repeat_is_memoised(env, tmp_path):
    over = _overlay(tmp_path / "o")
    env.setenv("POE2_POB_DATA_DIR", str(over))
    assert not data10.active()  # (not approved yet)
    (tmp_path / data10.APPROVAL_FILE).write_text(f"o {data10.stamp_of(over)}\n", encoding="utf-8")
    assert data10.active()  # (the marker's stamp moved: read anew)
    held = dict(data10._MEMO)
    assert data10.active() and data10._MEMO == held  # (the same key: answered from the memo, no new entry)


def test_a_replaced_active_or_stamp_still_invalidates(env, tmp_path):
    over = _overlay(tmp_path / "o")
    env.setenv("POE2_POB_DATA_DIR", str(over))
    env.setenv("POE2_POB_DATA", "1.0")
    assert data10.pob_data_file("Misc.lua") == over / "Data" / "Misc.lua"  # (memoised)
    env.setattr(data10, "active", lambda: False)
    assert data10.pob_data_file("Misc.lua") == Path(POB_DIR) / "src" / "Data" / "Misc.lua"
    assert data10.tag() == ""  # (PBEXPORT9: tag follows the replaced active)
    env.undo()


def test_a_replaced_stamp_moves_tag_and_skips_the_memo(env, tmp_path):
    over = _overlay(tmp_path / "o")
    env.setenv("POE2_POB_DATA_DIR", str(over))
    env.setenv("POE2_POB_DATA", "1.0")
    assert data10.active()
    env.setattr(data10, "stamp", lambda: "zz")
    assert data10.tag() == "-d10-zz"
    env.setattr(data10, "overlay_dir", lambda: None)
    assert not data10.active()  # (a replaced overlay_dir: no memo, followed at once)
