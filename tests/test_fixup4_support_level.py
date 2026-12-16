"""(FIXUP4 row 1; GEMR5's find via the manager 16 Dec ~10:12, an UNDERCOUNT) a support's OWN levelled stats.

Gems.lua gives every 1.0 support one level, but 12 carry stat sets with 3-40 rows keyed by level (Breaking Pin 1 at
level 1 / 1,639 at 20, Shattering Parry 3 / 5,361, ...), so PoB read them at level 1. The bridge (installGrantedLevel)
now reads such a stat set at the supported skill's level, clamped to the table (MEDIUM; RESEARCH116 asked);
POE2_SUPPORT_STAT_LEVEL=0 keeps the old level-1 reading. Pure: the bridge's own code in a bare LuaJIT with stand-ins.
"""

from __future__ import annotations

import pytest

from builder import ENGINE_DIR, POB_DIR

_START = "local grantedLevelInstalled, groupActiveLevel"
_END = "-- The skill amulets' granted skills reserve nothing on every path"

_DRIVER = """
local chunk, offValue = ...
bridge = { }
function bridge_env(name) if name == "POE2_SUPPORT_STAT_LEVEL" then return offValue ~= "" and offValue or nil end end
calcLib = { buildSkillInstanceStats = function(inst, granted, set) return { level = inst.level, quality = inst.quality } end }
local calcsStub = { createActiveSkill = function() return true end }
package.loaded["Modules.CalcBase"] = calcsStub
local f = assert(loadstring(chunk .. "\\nreturn installGrantedLevel", "=granted"))
f()()

local function rows(n) local t = { } for i = 1, n do t[i] = { i } end return t end
local activeGE = { levels = rows(40) }
local gem = { enabled = true, level = 20, gemData = { grantedEffect = activeGE } }
local group = { gemList = { gem } }
local activeEffect = { grantedEffect = activeGE, level = 21, srcInstance = { gemData = gem.gemData } }
local function support(n) local ge = { support = true, levels = { [1] = { } }, statSets = { { levels = rows(n) } } }
	return { grantedEffect = ge, level = 1, quality = 0 } end
local long, short, plain = support(40), support(3), support(1)
calcsStub.createActiveSkill(activeEffect, { long, short, plain }, { }, nil, group)
local function lv(s) return tostring(calcLib.buildSkillInstanceStats(s, s.grantedEffect, s.grantedEffect.statSets[1]).level) end
-- an active skill's own stats are never touched (not a support)
local own = calcLib.buildSkillInstanceStats({ level = 5, supportedLevel10 = 30 }, activeGE, { levels = rows(40) }).level
return lv(long), lv(short), lv(plain), tostring(long.level), tostring(own)
"""


def _run(off: str = "") -> list[str]:
    from builder.pob.lua import LuaState

    runtime = POB_DIR / "runtime"
    if not runtime.exists():
        pytest.skip("no PoB runtime (LuaJIT) here")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    chunk = text[text.index(_START):text.index(_END)]
    lua = LuaState(runtime)
    try:
        return [b.decode("utf-8") for b in lua.run(_DRIVER, "fixup4_support_level", chunk, off)]
    finally:
        lua.close()


def test_a_levelled_support_reads_the_supported_skills_level():
    long, short, plain, own_level, active = _run()
    assert long == "21"  # (the group's active skill as PoB calculated it: its level 21, not the gem's 20)
    assert short == "1"  # (a 3-row table carries no copy-level tag: AUDIT99 A67-386, RESEARCH116 round 3)
    assert plain == "1"  # (a one-row stat set is untouched)
    assert own_level == "1"  # (the support's own level field is unchanged: its cost row is levels[1])
    assert active == "5"  # (an active skill's stats are never re-levelled)


def test_the_switch_keeps_the_old_level_one_reading():
    assert _run("0")[:3] == ["1", "1", "1"]
