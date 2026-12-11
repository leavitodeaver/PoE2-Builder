"""(PBEXPORT1) The 1.0 PoB data overlay switch (builder/pob/data10.py, engine/data10.lua). No real PoB: the Lua hook is
checked on PoB's own LuaJIT with a tiny fake src/Data."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from builder import POB_DIR, ROOT
from builder.pob import data10, replay
from builder.pob.lua import LuaState


def _overlay(tmp: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp / rel).write_text(text, encoding="utf-8")
    (tmp / "Data").mkdir(exist_ok=True)
    (tmp / "manifest.json").write_text(json.dumps({"label": "t", "files": sorted(files)}), encoding="utf-8")
    return tmp


@pytest.fixture
def env(monkeypatch):
    for name in ("POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_RULES", "POE2_TREE"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_off_by_default(env, tmp_path):
    env.setenv("POE2_POB_DATA_DIR", str(_overlay(tmp_path / "o", {"Data/Gems.lua": "return 1"})))
    assert not data10.wanted() and not data10.active()
    assert replay.rules_tag() == "r10"  # no "-d10": unchanged recordings by default


def test_on_only_under_the_10_rules(env, tmp_path):
    over = _overlay(tmp_path / "o", {"Data/Gems.lua": "return 1"})
    env.setenv("POE2_POB_DATA_DIR", str(over))
    env.setenv("POE2_POB_DATA", "1.0")
    assert data10.active() and data10.overlay_dir() == over
    stamp = data10.stamp()
    assert len(stamp) == 8 and replay.rules_tag() == "r10-d10-" + stamp
    env.setenv("POE2_TREE", "1.0")
    assert replay.rules_tag().endswith("-d10-" + stamp) and replay.rules_tag().startswith("r10t10-")
    env.setenv("POE2_RULES", "0.5")
    assert not data10.active() and replay.rules_tag() == "r05"


def test_no_overlay_means_off(env, tmp_path):
    env.setenv("POE2_POB_DATA", "1.0")
    env.setenv("POE2_POB_DATA_DIR", str(tmp_path / "missing"))
    assert not data10.active()
    env.setenv("POE2_POB_DATA_DIR", "off")
    assert not data10.active() and data10.stamp() == ""


def test_lua_hook_serves_overlay_files_only(tmp_path, monkeypatch):
    src = tmp_path / "src"
    (src / "Data" / "Skills").mkdir(parents=True)
    (src / "Data" / "Gems.lua").write_text('return "base gems"', encoding="utf-8")
    (src / "Data" / "Misc.lua").write_text('return "base misc"', encoding="utf-8")
    (src / "Data" / "Skills" / "act_str.lua").write_text('return "base act_str"', encoding="utf-8")
    (src / "Other.lua").write_text('return "other"', encoding="utf-8")
    over = _overlay(tmp_path / "o", {"Data/Gems.lua": 'return "1.0 gems"',
                                     "Data/Skills/act_str.lua": 'return "1.0 act_str"'})
    monkeypatch.chdir(src)
    lua = LuaState(POB_DIR / "runtime")
    lua.run((ROOT / "engine" / "data10.lua").read_text(encoding="utf-8"), "data10.lua", over.as_posix())
    got = lua.run("""
        local out = { }
        out[1] = loadfile("Data/Gems.lua")()
        out[2] = dofile("Data/Misc.lua")
        out[3] = loadfile("./Data/Skills/act_str.lua")()
        out[4] = loadfile("Other.lua")()
        local f = io.open("Data/Gems.lua", "r"); out[5] = f:read("*a"); f:close()
        out[6] = io.lines("Data\\\\Skills\\\\act_str.lua")()
        local w = io.open("Data/ModCache.lua", "w"); w:write("x"); w:close()  -- writes stay in src/Data
        out[7] = tostring(BRIDGE_DATA10.count)
        return table.concat(out, "|")
    """, "check").pop().decode()
    assert got == ('1.0 gems|base misc|1.0 act_str|other|return "1.0 gems"|return "1.0 act_str"|2')
    assert (src / "Data" / "ModCache.lua").read_text() == "x" and not (over / "Data" / "ModCache.lua").exists()


def test_publish_copies_only_changed_and_new_files(env, tmp_path, monkeypatch):
    pob = tmp_path / "pob"
    (pob / "src" / "Data" / "Skills").mkdir(parents=True)
    (pob / "src" / "Data" / "Same.lua").write_text("same", encoding="utf-8")
    (pob / "src" / "Data" / "Skills" / "act_dex.lua").write_text("old", encoding="utf-8")
    regen = tmp_path / "regen"
    (regen / "Data" / "Skills").mkdir(parents=True)
    (regen / "Data" / "Same.lua").write_text("same", encoding="utf-8")
    (regen / "Data" / "Skills" / "act_dex.lua").write_text("new", encoding="utf-8")
    (regen / "Data" / "Brand.lua").write_text("brand new", encoding="utf-8")
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path / "out")
    out = data10.publish(regen, "lbl", {"game_build": "x"}, pob_dir=pob)
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert [f["path"] for f in manifest["files"]] == ["Data/Brand.lua", "Data/Skills/act_dex.lua"]
    assert manifest["files"][0]["new"] and not manifest["files"][1]["new"] and manifest["game_build"] == "x"
    assert not (out / "Data" / "Same.lua").exists()
    assert (tmp_path / "out" / "current.txt").read_text().strip() == "lbl"
    env.setenv("POE2_POB_DATA", "1.0")
    assert data10.overlay_dir() == out and data10.active()
