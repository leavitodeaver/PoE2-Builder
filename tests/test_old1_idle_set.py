"""(OLD1, U293) An aura or a lasting minion of the weapon set you don't hold does nothing for the skill you use; what you press
still swaps to its set. The bridge's own rule in plain Lua; test_old1_engine.py asks the real one."""
from __future__ import annotations

import pytest

from builder import ENGINE_DIR, POB_DIR

_RUN = r"""
local source, switch = ...
bridge = { }
bridge_env = function(name) return name == "POE2_IDLE_SET" and switch or nil end
SkillType = { Persistent = 140 }
assert(loadstring(source, "=idle"))()
local function skill(name, set1, set2, lasting, data)
    return { name = name, socketGroup = { set1 = set1, set2 = set2 }, skillTypes = lasting and { [140] = true } or { }, skillData = data or { } }
end
local function skills()
    return { skill("Lightning Arrow", true, true), skill("Transience", false, true, true), skill("Purity of Fire", true, false, true),
        skill("Herald of Ice", true, true, true), skill("Blink", false, true, true, { reservesInAllWeaponSets = true }),
        skill("Crushing Earth", false, true), skill("Clarity", nil, nil, true) }
end
local function names(env)
    local out = { }
    for _, s in ipairs(env.player.activeSkillList) do out[#out + 1] = s.name end
    return table.concat(out, ",")
end
local other = { weaponSet = 2, player = { activeSkillList = skills() } }
other.player.mainSkill = other.player.activeSkillList[2]
local env = { weaponSet = 1, player = { activeSkillList = skills() }, weaponSetEnvs = { [2] = other } }
env.player.mainSkill = env.player.activeSkillList[1]
bridge.dropIdleLasting(env)
local lone = { weaponSet = 1, player = { activeSkillList = skills() } }
lone.player.mainSkill = lone.player.activeSkillList[2]  -- (an aura asked for itself stays)
bridge.dropIdleLasting(lone)
return names(env) .. "\n" .. names(other) .. "\n" .. names(lone)
"""


def lists(switch: str) -> list[list[str]]:
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    source = text[text.index("function bridge.dropIdleLasting("):text.index("local wrappedInitEnv\n")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        return [row.split(",") for row in lua.run(_RUN, "=test", source, switch)[0].decode().split("\n")]
    finally:
        lua.close()


def test_a_lasting_skill_of_the_other_set_is_off():
    held, other, lone = lists("1")
    assert held == ["Lightning Arrow", "Purity of Fire", "Herald of Ice", "Blink", "Crushing Earth", "Clarity"]
    assert other == ["Lightning Arrow", "Transience", "Herald of Ice", "Blink", "Crushing Earth", "Clarity"]
    assert "Transience" in lone


def test_the_switch():
    assert all(len(row) == 7 for row in lists("0"))


def test_it_runs_after_path_of_buildings_set_up():
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    wrapped = text[text.index("wrappedInitEnv = function("):text.index("calcs.initEnv = wrappedInitEnv")]
    assert "bridge.dropIdleLasting(env)" in wrapped
