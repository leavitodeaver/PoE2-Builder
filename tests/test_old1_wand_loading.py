"""(OLD1, U276; E3's finding 16) A loaded build keeps its Wand beside the Bow under Arcane Archery: PoB fills the item slots
before the passive tree is there. The bridge's own functions in plain Lua; test_old1_engine.py loads one into the real one."""
from __future__ import annotations

import re

import pytest

from builder import ENGINE_DIR, POB_DIR

_RUN = """
local source, switch, rules, keystone, off = ...
bridge = { }
bridge_env = function(name) return name == "POE2_WAND_LOAD" and switch or nil end
rules10_on = function() return rules == "1.0" end
local class = { IsItemValidForSlot = function(self, item) return item.type == "Quiver" end }
common = { classes = { ItemsTab = class } }
assert(loadstring(source, "=wand"))()
bridge.installArcaneArchery()
local function slot(id) return { selItemId = id, SetSelItemId = function(self, new) self.selItemId = new end } end
local tab = setmetatable({ items = { { type = "Bow", base = { type = "Bow" } }, { type = off, base = { type = off } } },
    slots = { ["Weapon 1"] = slot(1), ["Weapon 2"] = slot(2), ["Weapon 1 Swap"] = slot(0), ["Weapon 2 Swap"] = slot(0) } }, { __index = class })
tab.activeItemSet = tab.slots
build = { itemsTab = tab, calcsTab = { }, spec = { allocNodes = { } } }
tab.build = build
local out = { }
local function say(value) out[#out + 1] = value and "yes" or "no" end
say(tab:IsItemValidForSlot(tab.items[2], "Weapon 2"))                 -- the slots are filled, no tree yet
say(tab:IsItemValidForSlot(tab.items[2], "Weapon 2", nil, { }))       -- asked with what the calculation found
if keystone == "keystone" then build.spec.allocNodes[55208] = { dn = "Arcane Archery" } end
build.calcsTab.mainEnv = { }
say(tab:IsItemValidForSlot(tab.items[2], "Weapon 2"))                 -- after the first calculation
say(bridge.wandAfterLoading())
out[#out + 1] = tostring(tab.slots["Weapon 2"].selItemId)
return table.concat(out, " ")
"""


def ask(switch="1", rules="1.0", keystone="keystone", off="Wand") -> str:
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    source = text[text.index("function bridge.arcaneArcheryOn("):text.index("-- Called by wrappedInitEnv before PoB's initEnv: each weapon set")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        return lua.run(_RUN, "=test", source, switch, rules, keystone, off)[0].decode()
    finally:
        lua.close()


@pytest.mark.parametrize("given, want", [
    (dict(), "yes no yes no 2"),
    (dict(keystone="none"), "yes no no yes 0"),  # without the keystone the Wand goes once the build is there
    (dict(switch="0"), "no no yes no 2"),
    (dict(rules="0.5"), "no no yes no 2"),
    (dict(off="Quiver", keystone="none"), "yes yes yes no 2"),
    (dict(off="Focus"), "no no no no 2"),
])
def test_the_wand_stays_while_the_tree_is_not_there_yet(given, want):
    assert ask(**given) == want


def test_a_loaded_build_is_asked_again():
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    body = re.search(r"^function bridge\.loadXml\(.*?^end$", text, re.M | re.S).group(0)
    assert body.index("loadBuildFromXML(") < body.index("bridge.wandAfterLoading()") < body.index("bridge.summary()")
