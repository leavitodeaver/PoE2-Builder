"""(REFBUILD1; THE USER's 19 Dec reference build, probe POE2T35200) bridge.stunAvoidWithoutCharms crashed every chargeGain
with "bad argument #1 to 'tonumber' (value expected)": PoB's ModStore:EvalMod ends with a bare `return` (NO value) for a
mod whose condition is off, and `tonumber(f())` with no value raises in LuaJIT. So any build holding a conditional
AvoidStun BASE mod could not be scored at all (the reference build, with all five charms, failed before its first
reading). Pure: the function in a bare LuaJIT with stand-ins."""

from __future__ import annotations

import pytest

from builder import ENGINE_DIR, POB_DIR

_DRIVER = """
local chunk = ...
bridge = { }
BRIDGE_R10 = { charmSlotNames = function() return { "Charm 1" } end }
local charm = { modSource = "Item:15" }
local function evalMod(self, mod)
	if mod.off then
		return  -- (PoB's EvalMod: a bare return when a tag's condition fails)
	end
	return mod.value
end
local mods = {
	AvoidStun = {
		{ type = "BASE", value = 30, source = "Tree:1" },
		{ type = "BASE", value = 50, source = "Item:9", off = true },  -- (a conditional mod, its condition off)
		{ type = "BASE", value = 100, source = "Item:15" },  -- (the charm's own: left out)
	},
}
local modDB = { mods = mods, EvalMod = evalMod, Flag = function() return false end }
build = { calcsTab = { mainEnv = { modDB = modDB }, mainOutput = { } },
	itemsTab = { slots = { ["Charm 1"] = { selItemId = 1 } }, items = { [1] = charm } } }
local f = assert(loadstring(chunk, "=stun"))
f()
return tostring(bridge.stunAvoidWithoutCharms())
"""


def test_a_conditional_avoid_stun_mod_whose_condition_is_off_counts_nothing_and_never_crashes():
    from builder.pob.lua import LuaState

    runtime = POB_DIR / "runtime"
    if not runtime.exists():
        pytest.skip("no PoB runtime (LuaJIT) here")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    start = text.index("function bridge.stunAvoidWithoutCharms()")
    end = text.index("\nend", start) + len("\nend")
    lua = LuaState(runtime)
    try:
        got = [x.decode("utf-8") for x in lua.run(_DRIVER, "refbuild1_stun", text[start:end])]
    finally:
        lua.close()
    assert got == ["30"]  # (the tree's 30 only: the off mod adds 0, the charm's own 100 is left out)
