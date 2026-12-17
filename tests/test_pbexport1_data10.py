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


def _overlay(tmp: Path, files: dict[str, str], checks: dict | None = None) -> Path:
    for rel, text in files.items():
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp / rel).write_text(text, encoding="utf-8")
    (tmp / "Data").mkdir(exist_ok=True)
    manifest = {"label": "t", "files": sorted(files)}
    if checks is not None:
        manifest["checks"] = checks
    (tmp / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return tmp


@pytest.fixture
def env(monkeypatch):
    for name in ("POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_RULES", "POE2_TREE"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_off_by_default_until_the_overlays_checks_pass(env, tmp_path):
    # an overlay whose checks haven't passed (none recorded; export failed; sweep not run): off unless forced
    for checks in (None, {"export": "failed", "sweep": {"report": "r"}}, {"export": "ok", "sweep": None}):
        env.setenv("POE2_POB_DATA_DIR", str(_overlay(tmp_path / str(len(str(checks))), {"Data/Gems.lua": "return 1"},
                                                     checks)))
        assert not data10.checks_passed() and not data10.wanted() and not data10.active()
        assert replay.rules_tag() == "r10"  # no "-d10": unchanged recordings
        env.setenv("POE2_POB_DATA", "1.0")  # forced on
        assert data10.active()
        env.delenv("POE2_POB_DATA")


def _approve(out: Path, label: str, stamp: str) -> None:
    (out / data10.APPROVAL_FILE).write_text(f"{label} {stamp}\n", encoding="utf-8")


def test_on_by_default_once_the_checks_pass_and_off_is_the_fallback(env, monkeypatch, tmp_path):
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)
    over = _overlay(tmp_path / "o", {"Data/Gems.lua": "return 1"}, {"export": "ok", "sweep": {"report": "r.md"}})
    env.setenv("POE2_POB_DATA_DIR", str(over))
    _approve(tmp_path, "o", data10.stamp_of(over))
    assert data10.checks_passed() and data10.active()
    assert replay.rules_tag() == "r10-d10-" + data10.stamp()
    env.setenv("POE2_POB_DATA", "off")
    assert not data10.active() and replay.rules_tag() == "r10"
    env.delenv("POE2_POB_DATA")
    env.setenv("POE2_RULES", "0.5")  # never under the 0.5 rules
    assert not data10.active() and replay.rules_tag() == "r05"


def test_no_overlay_today_means_off(env, monkeypatch, tmp_path):
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path / "empty")  # no current.txt: before release day
    assert data10.overlay_dir() is None and not data10.active() and replay.rules_tag() == "r10"


def test_recording_the_sweep_completes_the_checks(env, monkeypatch, tmp_path):
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)
    _overlay(tmp_path / "game-1", {"Data/Gems.lua": "return 1"}, {"export": "ok", "sweep": None})
    (tmp_path / "current.txt").write_text("game-1\n", encoding="utf-8")
    assert not data10.active()
    assert data10.main(["sweep", "game-1", "scratch/x/READINESS.md"]) == 0
    assert data10.checks_passed() and not data10.active()  # the sweep alone never switches it on (ruling 11 Dec 12:13)
    assert data10.manifest()["checks"]["sweep"]["report"] == "scratch/x/READINESS.md"
    _approve(tmp_path, "game-1", data10.stamp())
    assert data10.active()


def test_the_overlay_is_on_by_default_only_with_the_managers_approval_of_that_very_overlay(env, monkeypatch, tmp_path,
                                                                                           capsys):
    # the manager's ruling 11 Dec 12:13: current.txt + a clean export + the sweep + live.json switched the overlay on
    # for every lane by themselves (11:44-11:56). Now the default also needs OUT_DIR/APPROVED = "<label> <stamp>".
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)
    over = _overlay(tmp_path / "game-1", {"Data/Gems.lua": "return 1"}, {"export": "ok", "sweep": {"report": "r"}})
    (tmp_path / "current.txt").write_text("game-1\n", encoding="utf-8")
    assert data10.checks_passed() and not data10.approved() and not data10.active()
    assert replay.rules_tag() == "r10"
    for wrong in ("", "game-1", "game-2 " + data10.stamp(), "game-1 00000000"):  # empty, no stamp, other label / stamp
        (tmp_path / data10.APPROVAL_FILE).write_text(wrong, encoding="utf-8")
        assert not data10.active(), wrong
    assert data10.main(["approval-line", "game-1"]) == 0  # prints the line, writes nothing
    line = capsys.readouterr().out.splitlines()[0]
    assert line == "game-1 " + data10.stamp() and not data10.active()
    (tmp_path / data10.APPROVAL_FILE).write_text(line + "\n", encoding="utf-8")
    assert data10.active() and replay.rules_tag() == "r10-d10-" + data10.stamp()
    # the overlay re-made (its manifest, so its stamp, changes): the old approval no longer counts
    info = json.loads((over / "manifest.json").read_text(encoding="utf-8"))
    info["files"] = info["files"] + ["Data/Misc.lua"]
    (over / "manifest.json").write_text(json.dumps(info), encoding="utf-8")
    assert data10.checks_passed() and not data10.active()
    # forcing (POE2_POB_DATA=1.0, the sweep's way in) still works without an approval; "off" still wins
    env.setenv("POE2_POB_DATA", "1.0")
    assert data10.active()
    (tmp_path / data10.APPROVAL_FILE).write_text(f"game-1 {data10.stamp()}", encoding="utf-8")
    env.setenv("POE2_POB_DATA", "off")
    assert not data10.active()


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
    hook = ROOT / "engine" / "data10.lua"  # (MODEL20: its own path, as engine.py runs it: data10_patch.lua sits beside it)
    lua.run(hook.read_text(encoding="utf-8"), hook.as_posix(), over.as_posix())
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


# --- The manager's ruling (ii), 11 Dec 00:22: the search's OFFER list stays league-obtainable --------------------------
def _stub_overlay(tmp_path, monkeypatch, live: dict | None, build="999"):
    """An active overlay whose stubs add Flammability, Break Posture and Infusion Support as gems, a #noGem skill, and
    one named like a gem PoB already has (Fireball); our game data for build <build>: <live> (None = no live.json)."""
    root = tmp_path / "root"
    monkeypatch.setattr(data10, "ROOT", root)
    over = _overlay(tmp_path / "o", {"Data/Gems.lua": "return 1"}, {"export": "ok", "sweep": {"report": "r"}})
    manifest = json.loads((over / "manifest.json").read_text(encoding="utf-8"))
    (over / "manifest.json").write_text(json.dumps({**manifest, "game_build": build}), encoding="utf-8")
    (over / data10.STUBS_FILE).write_text(
        "template\teffect\tname\tkind\n"
        "act_int\tFlammabilityPlayer\tFlammability\tgem\n"
        "act_dex\tSupportDazedBreakPlayer\tBreak Posture\tgem\n"
        "sup_int\tSupportBuffedHeraldPlayer\tInfusion Support\tgem\n"
        "other\tSomeItemSkill\tSome Item Skill\tnoGem: itemMod X\n"
        "act_int\tFireballOtherIdPlayer\tFireball\tgem\n", encoding="utf-8")
    if live is not None:
        (root / "data" / f"game-{build}").mkdir(parents=True)
        (root / "data" / f"game-{build}" / "live.json").write_text(
            json.dumps({"gems": {n: {"status": s} for n, s in live.items()}}), encoding="utf-8")
    monkeypatch.setenv("POE2_POB_DATA_DIR", str(over))
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)  # the manager's approval of this overlay (ruling 11 Dec 12:13)
    _approve(tmp_path, "o", data10.stamp_of(over))
    return over


def _offered(names: list[str]) -> set[str]:
    """The search's real offer logic (Context.gems) over a stand-in holding only those gems."""
    from types import SimpleNamespace

    from builder.search.context import Context

    fake = SimpleNamespace(data=SimpleNamespace(gems=[{"name": n} for n in names]), level=100)
    return set(Context.gems.func(fake))


ALL = ["Flammability", "Break Posture", "Infusion", "Fireball", "Some Item Skill"]


def test_stub_gems_enter_the_offer_list_only_when_our_game_data_says_they_drop(env, monkeypatch, tmp_path):
    _stub_overlay(tmp_path, monkeypatch, {"Flammability": "dead in files", "Break Posture": "live (inferred)",
                                         "Infusion": "deprecated", "Fireball": "live"})
    assert data10.active()
    from builder.search.context import gone_gems

    gone = gone_gems()
    assert {"Flammability", "Infusion"} <= set(gone) and "Break Posture" not in gone
    assert "Fireball" not in gone  # PoB's own gem of that name is never hidden by a stub
    assert "Some Item Skill" not in gone  # #noGem: not a gem at all (and PoB's fromItem skills stay out anyway)
    assert "dead in files" in gone["Flammability"]
    assert _offered(ALL) == {"Break Posture", "Fireball", "Some Item Skill"}


def test_without_our_game_data_for_the_build_no_stub_gem_is_offered(env, monkeypatch, tmp_path):
    _stub_overlay(tmp_path, monkeypatch, None)
    from builder.search.context import gone_gems

    gone = gone_gems()
    assert {"Flammability", "Break Posture", "Infusion"} <= set(gone)
    assert "no live.json for game build 999" in gone["Break Posture"]
    assert _offered(ALL) == {"Fireball", "Some Item Skill"}


def test_stub_gems_are_not_filtered_when_the_overlay_is_off_or_under_the_05_rules(env, monkeypatch, tmp_path):
    _stub_overlay(tmp_path, monkeypatch, {})
    env.setenv("POE2_POB_DATA", "off")  # off: PoB's own data has no stub gems to filter
    assert data10.stub_gems_not_live() == {}
    env.delenv("POE2_POB_DATA")
    env.setenv("POE2_RULES", "0.5")
    from builder.search.context import GONE_GEMS, gone_gems

    assert gone_gems() == GONE_GEMS


def test_the_overlay_data_dump_has_its_own_folder(env, monkeypatch, tmp_path):
    from builder.data import data_dir

    # (FIXUP9: STALE: since the real overlay is approved (data/pob-data-1_0/APPROVED: game-27464856 2331fa03) it is on by
    # default, so data_dir() already carried its -d10-2331fa03; the plain folder is read with the overlay off)
    env.setenv("POE2_POB_DATA", "off")
    plain = data_dir()
    env.delenv("POE2_POB_DATA")
    _stub_overlay(tmp_path, monkeypatch, {})
    assert data_dir() == plain.with_name(plain.name + "-d10-" + data10.stamp())


def test_recording_the_sweep_keeps_the_stamp(env, monkeypatch, tmp_path):
    """The dump folder and the recorded answers' tag follow the data, not its checks: the release-day order is
    regenerate -> dump (forced on) -> sweep -> record the sweep (default on), and the dump must still be found."""
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)
    _overlay(tmp_path / "game-2", {"Data/Gems.lua": "return 1"}, {"export": "ok", "sweep": None})
    (tmp_path / "current.txt").write_text("game-2\n", encoding="utf-8")
    env.setenv("POE2_POB_DATA", "1.0")
    before = data10.stamp()
    data10.record_sweep("game-2", "r.md")
    assert data10.stamp() == before and before


def test_the_approval_marker_reads_in_any_editors_encoding_and_fails_closed(env, monkeypatch, tmp_path):
    """(AUDIT83 A80-28) PowerShell 5.1's Out-File / '>' save UTF-16 with a BOM, other tools UTF-8 with a BOM: the marker is
    read either way; bytes that decode to nothing usable are 'not approved', never an exception out of active()."""
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)
    _overlay(tmp_path / "game-1", {"Data/Gems.lua": "return 1"}, {"export": "ok", "sweep": {"report": "r"}})
    (tmp_path / "current.txt").write_text("game-1\n", encoding="utf-8")
    line = "game-1 " + data10.stamp()
    marker = tmp_path / data10.APPROVAL_FILE
    for encoding in ("utf-16", "utf-8-sig", "utf-8", "cp1252"):
        marker.write_bytes((line + "\r\n").encode(encoding))
        assert data10.approved() and data10.active(), encoding
    for junk in (b"\xff\xfe\x00", b"\x81\x8d\x8f\x90\x9d", b"", b"\r\n"):
        marker.write_bytes(junk)
        assert not data10.approved() and not data10.active(), junk
