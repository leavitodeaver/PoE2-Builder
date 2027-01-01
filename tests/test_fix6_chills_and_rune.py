"""(U864, U866) The bridge's own functions in a bare LuaJIT state, no engine: two Chills on the boss don't grow with his Shocks, and the rune
of Fist of Kalguur has an area but deals no Area Damage."""
import pytest

from builder import ENGINE_DIR, POB_DIR
from builder.pob.lua import LuaState

SLOW = r"""
local block, chill, chills, shocks, mended = ...
chill, chills, shocks = tonumber(chill), tonumber(chills), tonumber(shocks)
local saved = os.getenv
os.getenv = function(name) return name == "POE2_CHILL_BY_SHOCKS" and mended or saved(name) end
local calcs = { actionSpeedMod = function() return 1 end }
bridge = { }
local plain = require
require = function(name) return name == "Modules.CalcBase" and calcs or plain(name) end
data = { misc = { TemporalChainsEffectCap = 75 }, nonDamagingAilment = { Chill = { max = 50 } } }
build = { configTab = { input = { } } }
local stacks = chills > 0
local rows = { { value = -chill, mod = { source = "Chill" } } }
if stacks and shocks > 0 then rows[2] = { value = -chill * shocks, mod = { source = "Chill Stacks", value = -chill } } end
local function db(flags, sums, rowsOf)
    return { More = function() return 0.5 end, Flag = function(_, _, name) return flags[name] or false end, Override = function() return nil end,
             Max = function() return nil end, Sum = function(_, _, _, name) return sums[name] or 0 end, Tabulate = function() return rowsOf or { } end }
end
local you = { modDB = db({ ChillCanStack = stacks }, { ChillStacksMax = 2 }), output = { CurrentChill = chill * math.max(1, math.min(chills, 2)) } }
assert(loadstring(block .. "\ninstallBossSlow()", "=slow"))()
local speed = calcs.actionSpeedMod({ modDB = db({ }, { ["Multiplier:ChillStacks"] = chills }, rows), enemy = you })
os.getenv, require = saved, plain
return string.format("%.4f", speed)
"""

RUNE = r"""
local block, marked, mended = ...
local saved = os.getenv
os.getenv = function(name) return name == "POE2_FIST_AREA_DAMAGE" and mended or saved(name) end
bridge, SkillType = { }, { Hit = 1 }
local set = { label = "Rune", baseFlags = { }, stats = marked == "yes" and { "is_area_damage" } or { } }
data = { skills = { TriggeredFistOfKalguurPlayer = { skillTypes = { [1] = true }, statSets = { set } } } }
assert(loadstring("local function rules10_on() return true end\n" .. block .. "\ninstallAttackSetFlags()", "=rune"))()
os.getenv = saved
return tostring(set.baseFlags.area) .. " " .. tostring(set.baseFlags.melee) .. " " .. tostring(set.baseFlags.ledgerNoAreaDamage or false)
"""


@pytest.fixture(scope="module")
def run():
    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building here")
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")

    def part(start, name):
        at = bridge.index(start)
        return bridge[at:bridge.index("\nend\n", bridge.index(name, at)) + 5]

    slow = part('local FREEZE_SHARE_INPUT = "mechFreezeShare"', "local function installBossSlow()")
    rune = part("function bridge.hitsNoArea(effect, set)", "function bridge.hitsNoArea") + part("local ATTACK_SET_FLAGS = {", "local function installAttackSetFlags()")
    lua = LuaState(POB_DIR / "runtime")
    yield (lambda *args: float(lua.run(SLOW, "slow", slow, *map(str, args))[0])), (lambda *args: lua.run(RUNE, "rune", rune, *args)[0].decode())
    lua.close()


@pytest.mark.parametrize("shocks", [0, 1, 2])
def test_two_chills_slow_the_same_at_any_number_of_shocks(run, shocks):
    """A boss takes half a Slow: a Chill of 30 % leaves 0.85 of his speed, two leave 0.85 x 0.85."""
    assert run[0](30, 2, shocks, "1") == pytest.approx(0.85 ** 2, abs=1e-4)


def test_one_chill_is_one_chill(run):
    assert run[0](30, 1, 2, "1") == pytest.approx(0.85, abs=1e-4)
    assert run[0](30, 0, 2, "1") == pytest.approx(0.85, abs=1e-4)  # (without the line)


def test_switched_off_the_shocks_multiply_it_again(run):
    assert run[0](30, 2, 2, "0") == pytest.approx(0.7 ** 2, abs=1e-4)


def test_the_rune_has_an_area_and_deals_no_area_damage(run):
    assert run[1]("no", "1") == "true true true"
    assert run[1]("yes", "1") == "true true false"  # (if a patch marks it, it takes them again)
    assert run[1]("no", "0") == "true true false"


PARTS = r"""
local block, mended = ...
local saved = os.getenv
os.getenv = function(name) return name == "POE2_COMPANION_GEM_PARTS" and mended or saved(name) end
bridge = { }
assert(loadstring(block, "=parts"))()
local spell, second, support = { spell = true }, { }, { support = true, spell = true }
local function judge(effect) return effect.spell == true end
local function ask(effect, first) return tostring(bridge.gemTaken({ activeEffect = { grantedEffect = effect, srcInstance = { gemData = { grantedEffect = first } } } }, judge)) end
local out = ask(second, spell) .. " " .. ask(spell, spell) .. " " .. ask(second, { }) .. " " .. ask(second, support)
    .. " " .. tostring(bridge.gemTaken({ activeEffect = { grantedEffect = second } }, judge))
os.getenv = saved
return out
"""


def test_a_companions_gem_goes_to_him_with_all_its_skills():
    """(U865) The second skill of a gem goes off with the first; a support's own skill and a gem he doesn't take stay."""
    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building here")
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    at = bridge.index("function bridge.gemTaken(activeSkill, judge)")
    lua = LuaState(POB_DIR / "runtime")
    try:
        block = bridge[at:bridge.index("\nend\n", at) + 5]
        assert lua.run(PARTS, "parts", block, "1")[0].decode() == "true false false false false"
        assert lua.run(PARTS, "parts", block, "0")[0].decode() == "false false false false false"
    finally:
        lua.close()
