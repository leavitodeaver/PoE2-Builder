"""(U867, U870, U510) Three of the bridge's readers in a bare LuaJIT state, no engine: Shock "as though dealing N% more damage", the rate of two
weapons that strike in turn, and skills that cannot Impale."""
import pytest

from builder import ENGINE_DIR, POB_DIR
from builder.pob.lua import LuaState

SHOCK = r"""
local block, more, low, high, mended = ...
more, low, high = tonumber(more), tonumber(low), tonumber(high)
local saved = os.getenv
os.getenv = function(name) return name == "POE2_SHOCK_AS_THOUGH" and mended or saved(name) end
bridge = { critCfg = function(cfg) return cfg end }
data = { gameConstants = { ShockChanceMultiplier = 25, IgniteChanceMultiplier = 20 } }
local mods = { Sum = function() return 0 end, Flag = function() return false end,
               More = function(_, cfg, name) return name == "ShockAsThoughDealing" and cfg and cfg.weapon and more or 1 end }
local hand = { ShockLightningMin = low, ShockLightningMax = high, CritChance = 0, EnemyAilmentThreshold = 1000 }
hand.ShockChanceOnHit = math.min(100, (low + high) / 2 / 1000 * 25)
hand.ShockChanceOnCrit = 0
local output = { MainHand = hand, EnemyAilmentThreshold = 1000 }
local read = assert(loadstring(block .. "\nreturn ailmentChancePerHit", "=shock"))()
local got = read(output, { skillModList = mods, skillCfg = { }, weapon1Cfg = { weapon = true } }, nil)
os.getenv = saved
return string.format("%.4f", got)
"""

HANDS = r"""
local block, main, off, mended = ...
local saved = os.getenv
os.getenv = function(name) return name == "POE2_BOTH_HANDS_RATE" and mended or saved(name) end
bridge = { }
assert(loadstring(block, "=hands"))()
local got = bridge.bothHandsRate({ MainHand = { CastRate = tonumber(main) }, OffHand = off ~= "" and { CastRate = tonumber(off) } or nil })
os.getenv = saved
return got and string.format("%.4f", got) or "nil"
"""

IMPALE = r"""
local block, where, mended = ...
local saved = os.getenv
os.getenv = function(name) return name == "POE2_CANNOT_IMPALE" and mended or saved(name) end
bridge, SkillType = { }, { Attack = 1, Hit = 2, Damage = 3 }
local set = { stats = where == "skill" and { "cannot_impale" } or { } }
local own = { grantedEffect = { name = "Batwing Brume", statSets = { set } }, statSet = set }
local other = { grantedEffect = { name = "a support", statSets = { { stats = where == "support" and { "cannot_impale" } or { } } } } }
local mods = { Sum = function(_, _, _, name) return name == "ImpaleChance" and 100 or 0 end, More = function() return 1 end, Flag = function() return false end }
local env = { player = { mainSkill = { skillModList = mods, skillCfg = { }, skillTypes = { [1] = true }, activeEffect = own, effectList = { own, other } },
              output = { CritChance = 0 } } }
local head = "local function num(v) return type(v) == 'number' and v or 0 end\nlocal function copyTable(t) local c = { } for k, v in pairs(t) do c[k] = v end return c end\n"
    .. "local function rules10_on() return true end\nlocal function bridge_env(n) return os.getenv(n) end\n"
local run = assert(loadstring(head .. block .. "\nreturn setImpale", "=impale"))()
pcall(run, env)  -- (what comes after the Extracting share isn't this test's)
os.getenv = saved
return env.player.output.LedgerImpaleChance .. " " .. env.player.output.LedgerImpaleChanceCrit .. " " .. env.player.output.LedgerImpaleExtract
"""


@pytest.fixture(scope="module")
def lua():
    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building here")
    state = LuaState(POB_DIR / "runtime")
    yield state
    state.close()


def part(start, name=None):
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    at = bridge.index(start)
    return bridge[at:bridge.index("\nend\n", bridge.index(name or start, at)) + 5]


def shock(lua, *args):
    return float(lua.run(SHOCK, "shock", part("local function ailmentChancePerHit("), *map(str, args))[0])


def test_as_though_dealing_more_raises_the_chance_to_shock(lua):
    """A hit of 100 to 300 on a threshold of 1,000: 5 % to Shock; as though dealing 50 % more: 7.5 %."""
    assert shock(lua, 1.0, 100, 300, "1") == pytest.approx(5.0)
    assert shock(lua, 1.5, 100, 300, "1") == pytest.approx(7.5)
    assert shock(lua, 1.5, 200, 200, "1") == pytest.approx(7.5)  # (a hit without a roll)
    assert shock(lua, 1.5, 100, 300, "0") == pytest.approx(5.0)


def test_it_stays_a_chance(lua):
    """300 % more on a hit of 1,000 to 3,000: 100 % to 300 %, so always."""
    assert shock(lua, 4.0, 1000, 3000, "1") == pytest.approx(100.0)


def hands(lua, *args):
    return lua.run(HANDS, "hands", part("function bridge.bothHandsRate(output)"), *args)[0].decode()


def test_two_weapons_in_turn_take_the_mean_of_their_times(lua):
    assert float(hands(lua, "2", "1", "1")) == pytest.approx(2 / (1 / 2 + 1 / 1), abs=1e-4)
    assert float(hands(lua, "1.5", "1.5", "1")) == pytest.approx(1.5)


def test_one_weapon_is_read_as_before(lua):
    assert hands(lua, "2", "", "1") == "nil" and hands(lua, "2", "0", "1") == "nil" and hands(lua, "2", "1", "0") == "nil"


def impale(lua, *args):
    return lua.run(IMPALE, "impale", part("local IMPALE_NO_EXTRACT = {", "local function setImpale(env)"), *args)[0].decode()


def test_a_skill_that_cannot_impale_doesnt_and_may_extract(lua):
    assert impale(lua, "none", "1") == "100 100 0"  # (1.0: a hit that can Impale can't Extract)
    assert impale(lua, "skill", "1") == "0 0 1" and impale(lua, "support", "1") == "0 0 1"
    assert impale(lua, "skill", "0") == "100 100 0"


def test_the_ravens_dive_is_a_command():
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    at = bridge.index('ravenSkill("MistRavenCommandDiveBomb"')
    assert 'table.insert(data.skills.MistRavenCommandDiveBomb.statSets[1].stats, "is_commandable_skill")' in bridge[at:at + 2000]


FREEZE = r"""
local block, written, own, boss, mended = ...
local saved = os.getenv
os.getenv = function(name) return name == "POE2_FREEZE_DURATION" and mended or saved(name) end
local names = { }
local function db(n) return { Sum = function(_, kind, _, ...) for _, name in ipairs({ ... }) do names[#names + 1] = kind .. name end return n end } end
build = { calcsTab = { mainEnv = { player = { mainSkill = { skillModList = db(tonumber(own)) } }, enemyDB = db(tonumber(boss)) } } }
local value = assert(loadstring("local field, value = ...\n" .. block .. "\nreturn value", "=freeze"))("FreezeDurationMod", tonumber(written))
os.getenv = saved
return tostring(value) .. " " .. #names
"""


def freeze(lua, *args):
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    at = bridge.index('\t\tif field == "FreezeDurationMod"')
    return lua.run(FREEZE, "freeze", bridge[at:bridge.index("\n\t\tend\n", at) + 7], *args)[0].decode().split()


def test_freeze_duration_is_worked_out_where_path_of_building_wrote_none(lua):
    """30 % from the build and 20 % on the boss: 1.5 times as long, from three names of the one and four of the other."""
    value, names = freeze(lua, "", "30", "20", "1")
    assert float(value) == pytest.approx(1.5) and names == "7"
    assert float(freeze(lua, "0", "30", "0", "1")[0]) == pytest.approx(1.3)
    assert float(freeze(lua, "1.2", "30", "20", "1")[0]) == pytest.approx(1.2)  # (its own number stays)
    assert freeze(lua, "", "30", "20", "0")[0] == "nil"


KILLS = r"""
local block, field, written, forbidden, mended = ...
local saved = os.getenv
os.getenv = function(name) return name == "POE2_KILL_GAINS" and mended or saved(name) end
bridge = { KILL_GAINS = { LifeOnKill = "CannotGainLife", ManaOnKill = "CannotGainMana" } }
local output = { }
local db = { Flag = function(_, _, name) return name == forbidden end, Sum = function(_, kind, cfg, name) return name == "LifeOnKill" and 25.9 or 7 end }
build = { calcsTab = { mainEnv = { player = { modDB = db, output = output } } } }
local value = assert(loadstring("local field, value, output = ...\n" .. block .. "\nreturn value", "=kills"))(field, tonumber(written), output)
os.getenv = saved
return tostring(value)
"""


def kills(lua, *args):
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    at = bridge.index("\t\tif value == nil and bridge.KILL_GAINS[field]")
    return lua.run(KILLS, "kills", bridge[at:bridge.index("\n\t\tend\n", at) + 7], *args)[0].decode()


def test_kills_give_their_life_where_the_main_skill_cant_be_used(lua):
    """(U868) "Recover 1% of maximum Life on Kill" names no skill: the other skills' kills give it too."""
    assert kills(lua, "LifeOnKill", "", "", "1") == "25" and kills(lua, "ManaOnKill", "", "", "1") == "7"
    assert kills(lua, "LifeOnKill", "0", "", "1") == "0"  # (a trap's, a totem's: Path of Building's own 0)
    assert kills(lua, "LifeOnKill", "", "CannotGainLife", "1") == "nil" == kills(lua, "LifeOnKill", "", "CannotRecoverLifeOutsideLeech", "1")
    assert kills(lua, "LifeOnKill", "", "", "0") == "nil" == kills(lua, "TotalDPS", "", "", "1")
