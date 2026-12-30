"""(FIX1) Weaver's Trap: one use pays for the traps socketed NOW. The quick what-ifs keep one environment and clear only its
modifiers, conditions and multipliers before each calculation, and the bridge's list of throws outlived them: every what-if
added its throws to those before. Runs the bridge's own two functions in plain Lua, without Path of Building."""
from __future__ import annotations

import pytest

_RUN = """
local source = ...
bridge = { }
data = { costs = { Mana = { Divisor = 1 } } }
modLib = { createMod = function(name, kind, value) return { name = name, type = kind, value = value } end }
assert(loadstring(source, "=weaver"))()
local function throw(cost)
    local added = { }
    return { socketGroup = "group", added = added, activeEffect = { grantedEffectLevel = { cost = { Mana = cost } } },
        skillModList = { AddMod = function(_, mod) added[#added + 1] = mod end } }
end
local env = { modDB = { conditions = { } } }
local out = { }
for calculation = 1, 3 do
    env.modDB.conditions = { }  -- (what wipeEnv does before each)
    local fire, poison = throw(50), throw(40)
    bridge.weaverSumCosts(env, fire)
    bridge.weaverSumCosts(env, poison)
    bridge.weaverSumCosts(env, fire)  -- (built twice in one calculation: counted once)
    out[#out + 1] = fire.added[#fire.added].value .. "/" .. poison.added[1].value .. "/" .. #env.weaverThrows.group
end
return unpack(out)
"""


def test_each_what_if_sums_its_own_throws():
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    source = text[text.index("function bridge.weaverLevelCosts("):text.index("function bridge.installWeaverTrapCost(")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        got = [x.decode() for x in lua.run(_RUN, "=test", source)]
    finally:
        lua.close()
    # each throw's own 50 and 40, with the other's on top: 90 both, in every calculation
    assert got == ["40/50/2"] * 3
