"""(FIX5, U606) Refraction I and II wait for a placed Banner, and Subjugation's Exposure ends at 50 %. The bridge's own function on
the rows of the 1.0 data itself, in a bare LuaJIT state: no engine."""
import re

import pytest

from builder import ENGINE_DIR, POB_DIR, ROOT
from builder.pob.lua import LuaState

ROWS = """
local block, rows, mended = ...
bridge, skills = { }, { }
function mod(name, kind, value, flags, words, ...) return { name = name, type = kind, value = value, flags = flags, keywordFlags = words, ... } end
SkillType = setmetatable({ }, { __index = function() return 1 end })
assert(loadstring(block, "=banner"))()
assert(loadstring(rows, "=rows"))()
local count = mended == "yes" and bridge.bannerSupportRows(skills) or 0
local again = mended == "yes" and bridge.bannerSupportRows(skills) or 0
local function worth(id, stat, planted, armour)  -- (ModStore's own rules for these tags)
    local m = skills[id].statSets[1].statMap[stat][1]
    local value = 1
    for _, tag in ipairs(m) do
        if tag.type == "Condition" or tag.type == "ActorCondition" then value = (tag.var == "BannerPlanted" and planted) and value or 0
        elseif tag.type == "MultiplierThreshold" then value = 0 >= 0 and value or 0  -- (both numbers unset: 0)
        elseif tag.type == "PerStat" then value = value * math.min(2 * math.floor(armour / tag.div), tag.limit) end
    end
    return value
end
local elemental, deflect = "support_tempered_valour_%_armour_to_apply_to_elemental_damage", "support_tempered_valour_deflection_rating_%_of_evasion_rating"
local exposure = "support_tempered_valour_banner_applies_%_elemental_exposure_per_1000_armour"
return table.concat({ count, again, worth("SupportRefractionPlayer", elemental, false), worth("SupportRefractionPlayer", elemental, true),
    worth("SupportRefractionPlayerTwo", deflect, false), worth("SupportRefractionPlayerTwo", deflect, true),
    worth("SupportRefractionPlayerThree", exposure, true, 10000), worth("SupportRefractionPlayerThree", exposure, true, 60000) }, " ")
"""


@pytest.fixture(scope="module")
def counted():
    files = sorted((ROOT / "data" / "pob-data-1_0").glob("game-*/Data/Skills/sup_str.lua"))
    if not files or not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building with the 1.0 data here")
    text = files[-1].read_text(encoding="utf-8")
    start = text.index('skills["SupportRefractionPlayer"] = {')
    third = text.index('skills["SupportRefractionPlayerThree"] = {')
    following = re.compile(r'\nskills\["').search(text, third + 10)
    rows = text[start:following.start() if following else len(text)]
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    at = bridge.index("function bridge.bannerSupportRows(skills)")
    assert 'os.getenv("POE2_BANNER_SUPPORTS") ~= "0"' in bridge[at:at + 2000]
    lua = LuaState(POB_DIR / "runtime")
    yield lambda mended: lua.run(ROWS, "banner", bridge[at:bridge.index("\nend\n", at) + 5], rows, mended)[0].decode()
    lua.close()


def test_the_buffs_wait_for_a_placed_banner(counted):
    # 4 rows of each Refraction and Subjugation's 3; asked twice, mended once; without a Banner nothing, with one the whole
    assert counted("yes") == "11 0 0 1 0 1 20 50"
    assert counted("no") == "0 0 1 1 1 1 20 80"  # (as before: on without a Banner, and up to 80 %)
