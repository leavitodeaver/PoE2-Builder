"""(OLD1, U277; E3's finding 17) A share line ("counted for the part of the time ...") on an item whose bonuses are scaled is
scaled at its whole value, then set to its hundredth. Path of Building's own ScaleAddMod and the bridge's wrapper in plain Lua."""
from __future__ import annotations

import re

import pytest

from builder import ENGINE_DIR, POB_DIR

_RUN = """
local store, source, switch = ...
bridge = { }
bridge_env = function(name) return name == "POE2_SHARE_SCALE" and switch or nil end
round = function(value, places)
    if places then return math.floor(value * 10 ^ places + 0.5) / 10 ^ places end
    return math.floor(value + 0.5)
end
roundSymmetric = round
copyTable = function(from)
    local out = { }
    for k, v in pairs(from) do out[k] = type(v) == "table" and copyTable(v) or v end
    return out
end
data = { defaultHighPrecision = 1, highPrecisionMods = { CritChance = { BASE = 2 } } }
common = { classes = { ModStore = { }, ModList = { }, ModDB = { } } }
local ModStoreClass = common.classes.ModStore
assert(loadstring("local ModStoreClass, m_floor, m_modf = ...\\n" .. store, "=ModStore"))(ModStoreClass, math.floor, math.modf)
common.classes.ModList.ScaleAddMod = ModStoreClass.ScaleAddMod  -- (Common.newClass copies a parent's methods)
common.classes.ModDB.ScaleAddMod = ModStoreClass.ScaleAddMod
assert(loadstring(source, "=share"))()
bridge.installShareScale()
bridge.installShareScale()
local SHARE = { type = "Multiplier", var = "LedgerShareRunicWardMissing" }
local out = { }
local function ask(class, mod, scale)
    local got
    local list = setmetatable({ AddMod = function(_, m) got = m end }, { __index = common.classes[class] })
    local before = type(mod.value) == "table" and mod.value.mod.value or mod.value
    list:ScaleAddMod(mod, scale)
    local after = type(mod.value) == "table" and mod.value.mod.value or mod.value
    assert(before == after, "the item's own line was changed")
    out[#out + 1] = string.format("%.4f", type(got.value) == "table" and got.value.mod.value or got.value)
end
for _, class in ipairs({ "ModList", "ModDB" }) do
    ask(class, { name = "Speed", type = "INC", value = 13 / 100, SHARE }, 0.25)
    ask(class, { name = "Speed", type = "INC", value = 13 / 100, SHARE }, 0.5)
    ask(class, { name = "Speed", type = "INC", value = 13 / 100, SHARE }, 1)
    ask(class, { name = "Damage", type = "INC", value = 7 / 100, SHARE }, 1.25)
    ask(class, { name = "Damage", type = "INC", value = 100 / 100, SHARE }, 1.25)
    ask(class, { name = "CritChance", type = "BASE", value = 1.25 / 100, SHARE }, 0.5)
    ask(class, { name = "EnemyModifier", type = "LIST", value = { mod = { name = "DamageTaken", type = "INC", value = 9 / 100 } }, SHARE }, 0.5)
    ask(class, { name = "Speed", type = "INC", value = 13 }, 0.25)
    ask(class, { name = "Speed", type = "INC", value = 13, { type = "Multiplier", var = "Rage" } }, 0.25)
    ask(class, { name = "Damage", type = "INC", value = 20 / 100, SHARE, { type = "GlobalEffect", unscalable = true } }, 0.5)
end
return table.concat(out, " ")
"""


def scaled(switch: str) -> list[float]:
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    source = text[text.index("function bridge.installShareScale("):text.index("-- The ledger's stand-ins for a socketed rune's")]
    store = (POB_DIR / "src" / "Classes" / "ModStore.lua").read_text(encoding="utf-8")
    store = re.search(r"^function ModStoreClass:ScaleAddMod.*?^end$", store, re.M | re.S).group(0)
    lua = LuaState(POB_DIR / "runtime")
    try:
        return [float(x) for x in lua.run(_RUN, "=test", store, source, switch)[0].decode().split()]
    finally:
        lua.close()


def test_a_share_line_is_scaled_like_the_line_it_stands_for():
    got = scaled("1")
    # a quarter of 13% is 3%, half is 6%; 7% x 1.25 = 8%; the last three aren't share lines or may not be scaled
    want = [0.03, 0.06, 0.13, 0.08, 1.25, 0.0062, 0.04, 3.0, 3.0, 0.2]
    assert got == want + want


def test_the_switch_gives_the_old_cut_back():
    got = scaled("0")
    assert got[:3] == [0.0, 0.0, 0.13] and got[7] == 3.0


def test_the_bridge_wires_it():
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    assert re.search(r"^\tbridge\.installShareScale\(\)", text, re.M)
