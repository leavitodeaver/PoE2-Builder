"""(FIXUP2 row 3, BUILDTEST11 F41) A skill the 1.0 game data leaves unnamed (Gloomform's ShadowIllusionSpawnPlayer:
name = "") showed as '' in the result's dps_sources and summary.mainSkill. Pure: a stub objective and a bare LuaJIT
state (no PoB)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.search.inner import dps_sources


def test_an_unnamed_full_dps_entry_shows_the_bridge_label():
    objective = SimpleNamespace(full=True, entry_scales={}, press_scales={}, on_death=set())
    stats = {"SkillDPS": [{"name": "Best Ignite DPS", "dps": 176563.3},
                          {"name": "", "dps": 77592.0, "label": "Shadow Illusion Spawn"},
                          {"name": "Sword Slash", "dps": 14356.7}]}
    names = [row["name"] for row in dps_sources(objective, stats, {})]
    assert names == ["Best Ignite DPS", "Shadow Illusion Spawn", "Sword Slash"]
    stats["SkillDPS"][1].pop("label")  # (no label: still never an empty name)
    assert "" not in [row["name"] for row in dps_sources(objective, stats, {})]


def test_the_result_summary_falls_back_to_the_label():
    source = (Path(__file__).resolve().parents[1] / "builder" / "search" / "run.py").read_text(encoding="utf-8")
    assert '"mainSkill": facts.get("mainSkill") or facts.get("mainSkillLabel") or ""' in source


_STUB = """
local block = ...
bridge = { }
assert(loadstring(block, "=fixup2_label"))()
local function skill(id, name, label)
    return { activeEffect = { grantedEffect = { id = id, name = name, statSets = { { label = label } } } } }
end
return table.concat({
    bridge.skillLabel(skill("ShadowIllusionSpawnPlayer", "", "")),
    bridge.skillLabel(skill("TriggeredOverchannelPlayer", "", "Overchannel")),
    bridge.skillLabel(skill("IceStrikePlayer", "Ice Strike", "Ice Strike")),
    tostring(bridge.skillLabel(nil)),
}, ";")
"""


def test_skill_label_reads_name_then_label_then_id():
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    runtime = POB_DIR / "runtime"
    if not runtime.exists():
        pytest.skip("no PoB runtime (LuaJIT) here")
    source = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8").replace("\r\n", "\n")
    start = source.index("function bridge.skillLabel(activeSkill)")
    end = source.index("\nfunction bridge.summary()", start)
    lua = LuaState(runtime)
    try:
        text = lua.run(_STUB, "fixup2_label_probe", source[start:end])[0].decode("utf-8")
    finally:
        lua.close()
    assert text.split(";") == ["Shadow Illusion Spawn", "Overchannel", "Ice Strike", "nil"]
