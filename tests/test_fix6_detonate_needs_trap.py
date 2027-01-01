"""(U862) Detonate and Contingency Plan take the trap's weapon type, as every trap's throw does: the bridge's own lines in a bare LuaJIT state."""
import pytest

from builder import ENGINE_DIR, POB_DIR
from builder.pob.lua import LuaState

RUN = r"""
local block, mended = ...
local saved = os.getenv
os.getenv = function(name) return name == "POE2_DETONATE_NEEDS_TRAP" and mended or saved(name) end
data = { skills = { DetonatePlayer = { }, ContingencyPlanPlayer = { weaponTypes = { Bow = true } } } }
marked = { }
assert(loadstring("local trapTool = marked\n" .. block, "=trap"))()
os.getenv = saved
local one, two = data.skills.DetonatePlayer, data.skills.ContingencyPlanPlayer
return tostring((one.weaponTypes or { }).TrapTool) .. " " .. tostring(marked[one]) .. " " .. tostring(two.weaponTypes.TrapTool)
"""


def test_they_need_a_trap_in_hand():
    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building here")
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    at = bridge.index('for _, id in ipairs(os.getenv("POE2_DETONATE_NEEDS_TRAP")')
    block = bridge[at:bridge.index("BRIDGE_DATA10.trapWeapon = trapTool", at)]
    lua = LuaState(POB_DIR / "runtime")
    try:
        assert lua.run(RUN, "trap", block, "1")[0].decode() == "true DetonatePlayer nil"  # (a weapon type of its own stays)
        assert lua.run(RUN, "trap", block, "0")[0].decode() == "nil nil nil"
    finally:
        lua.close()
