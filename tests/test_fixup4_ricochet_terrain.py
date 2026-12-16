"""(FIXUP4; GEMR6's find via the manager 16 Dec 10:57, an OVERCOUNT) Ricochet III: "Modifiers to number of Projectiles
instead apply to terrain-only chains". PoB kept every added projectile in ProjectileCount (POE2T31039: Spark + "+2
Projectiles" read 11 under Ricochet III, 9 its own). The bridge's offence wrapper sets the count of a skill it supports
to the skill's own base number (x PoB's MORE). Pure: bridge.ricochetTerrainCount in a bare LuaJIT with stand-ins."""

from __future__ import annotations

import pytest

from builder import ENGINE_DIR, POB_DIR

_DRIVER = """
local chunk = ...
bridge = { }
local f = assert(loadstring(chunk, "=rico"))
f()
local function skill(supportStats, built, more)
	local list = { { grantedEffect = { support = true, statSets = { { stats = supportStats } } } } }
	local effect = { grantedEffect = { id = "SparkPlayer" } }
	list[#list + 1] = effect
	local rows = { { mod = { source = "Skill:SupportFoo" }, value = 2 }, { mod = { source = "Item:1" }, value = 2 } }
	if built.base_number_of_projectiles then
		rows[#rows + 1] = { mod = { source = "Skill:SparkPlayer" }, value = built.base_number_of_projectiles - 1 }
		rows[#rows + 1] = { mod = { source = "Base" }, value = 1 }  -- (FIXUP5: PoB's CalcSetup "Base" 1; the stat maps base = -1)
	end
	return { effectList = list, activeEffect = effect, skillCfg = { },
		skillModList = { More = function() return more or 1 end, Tabulate = function() return rows end } }
end
local r3 = { bridge.RICOCHET_TERRAIN_STAT, "always_pierce" }
local a = bridge.ricochetTerrainCount(skill(r3, { base_number_of_projectiles = 9 }))
local b = bridge.ricochetTerrainCount(skill(r3, { }))
local c = bridge.ricochetTerrainCount(skill({ "always_pierce" }, { base_number_of_projectiles = 9 }))
local d = bridge.ricochetTerrainCount(skill(r3, { base_number_of_projectiles = 3 }, 2))
return tostring(a), tostring(b), tostring(c), tostring(d)
"""


def test_ricochet_three_counts_the_skills_own_projectiles_only():
    from builder.pob.lua import LuaState

    runtime = POB_DIR / "runtime"
    if not runtime.exists():
        pytest.skip("no PoB runtime (LuaJIT) here")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    start = text.index('bridge.RICOCHET_TERRAIN_STAT = ')
    chunk = text[start:text.index("function bridge.installRicochetTerrain()")]
    lua = LuaState(runtime)
    try:
        got = [x.decode("utf-8") for x in lua.run(_DRIVER, "fixup4_rico", chunk)]
    finally:
        lua.close()
    assert got == ["9", "1", "nil", "6"]  # (own 9; no base stat: 1; no Ricochet III: PoB's; own 3 x a 2x MORE)


def test_the_wrapper_is_installed_and_switchable():
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    body = text[text.index("function bridge.installRicochetTerrain()"):]
    body = body[:body.index("\nend")]
    assert 'bridge_env("POE2_RICOCHET_TERRAIN") ~= "0"' in body and "out.ProjectileCount = own" in body
    assert "bridge.installRicochetTerrain()  -- (FIXUP4" in text
