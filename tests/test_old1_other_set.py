"""(OLD1, U278 (8); E3's finding 8) A shield skill with a Buckler in hand and an Armoured Shield in the second weapon set is
refused in the set in hand, so Path of Building moves it to the other. The bridge's own rule in plain Lua."""
from __future__ import annotations

import pytest

from builder import ENGINE_DIR, POB_DIR

_RUN = """
local source, switch, inHand, other = ...
bridge = { }
bridge_env = function(name) return name == "POE2_OFFHAND_SET" and switch or nil end
data = { gems = { { weaponRequirements = "Armoured Shield", grantedEffectId = "ShieldChargePlayer" } } }
assert(loadstring(source, "=offhand"))()
local function item(kind)
    if kind == "none" then return nil end
    return { base = { type = "Shield", tags = { buckler = kind == "Buckler" or nil } } }
end
local player = { itemList = { ["Weapon 2"] = item(inHand) } }
build = { itemsTab = { items = { item(other) }, slots = { ["Weapon 2 Swap"] = { selItemId = other ~= "none" and 1 or 0 } } } }
return tostring(bridge.offHandRefused({ player = player, weaponSet = 1 },
    { actor = player, activeEffect = { grantedEffect = { id = "ShieldChargePlayer" } } }))
"""


@pytest.mark.parametrize("switch, in_hand, other, want", [
    ("1", "Tower", "none", "nil"),
    ("1", "Buckler", "none", "Armoured Shield"),
    ("1", "Buckler", "Tower", "Armoured Shield"),  # so PoB looks at the other set
    ("1", "Tower", "Buckler", "nil"),
    ("0", "Buckler", "Tower", "nil"),
])
def test_the_set_in_hand_answers_for_itself(switch, in_hand, other, want):
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    source = text[text.index("bridge.OFF_HAND_KINDS = {"):text.index("function bridge.installOffHandKinds(")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        assert lua.run(_RUN, "=test", source, switch, in_hand, other)[0].decode() == want
    finally:
        lua.close()
