"""FIX3, 31 Dec 2026: mistakes of the live tool that the new engine's writer found (U391 to U399). Pieces of engine/bridge.lua and of
Path of Building's own source, before and after the mend, run in a bare LuaJIT state with small stand-ins: no engine."""
from __future__ import annotations

import pytest

from tests.test_fix3_offence import _run as mends

START = """
local switched = { }
bridge = { }
function bridge_env(name) return switched[name] end
local function num(value) return type(value) == "number" and value == value and value or 0 end
"""


def bridge_text() -> str:
    from builder import ENGINE_DIR

    return (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")


def cut(text: str, first: str, last: str) -> str:
    """The piece from `first` up to and with `last`."""
    start = text.index(first)
    return text[start:text.index(last, start) + len(last)]


def run(code: str) -> list[str]:
    from builder import POB_DIR
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building here")
    lua = LuaState(POB_DIR / "runtime")
    try:
        return [part.decode("utf-8") for part in lua.run(START + code, "fix3_e6_finds")]
    finally:
        lua.close()


HANDS = "function bridge.ofBothHands(output, field)"


def test_the_off_hands_cold_damage_chills():
    """U392: Magma Spray is the shield's hit alone: 67 Cold damage, none of it could Chill. With two weapons, the hands' mean."""
    text = bridge_text()
    code = cut(text, HANDS, "\nend\n") + cut(text, "local CHILL_TYPES = {", "output.ChillHitDamage, output.ChillCritDamage = hit, crit\nend\n") + """
local function chills(main, off, whole)
    local output = { MainHand = main and { ColdHitAverage = main, ColdCritAverage = 2 * main, FireHitAverage = 5 },
        OffHand = off and { ColdHitAverage = off, ColdCritAverage = 2 * off }, ColdHitAverage = whole }
    local mods = { Flag = function() return false end }
    setChillDamage({ player = { output = output, mainSkill = { skillModList = mods } } })
    return output.ChillHitDamage .. " " .. output.ChillCritDamage
end
local now = chills(nil, 67) .. ", " .. chills(40, nil) .. ", " .. chills(40, 60) .. ", " .. chills(nil, nil, 30)
switched.POE2_OFFHAND_CHILL = "0"
return now, chills(nil, 67) .. ", " .. chills(40, nil) .. ", " .. chills(40, 60) .. ", " .. chills(nil, nil, 30)
"""
    assert run(code) == ["67 134, 40 80, 50 100, 30 0", "0 0, 40 80, 40 80, 30 0"]


def test_impales_of_both_weapons():
    """U399: each hit Impales and Extracts, whichever weapon deals it: 30 % of the mean Physical part, at the mean of both hits."""
    text = bridge_text()
    code = "local DERIVED = { }\nfunction rules10_on() return true end\n" + cut(text, HANDS, "\nend\n") \
        + cut(text, "function DERIVED.impale(out, a)", "\nend\n") + """
local function hand(hit, physical) return { AverageHit = hit, CritChance = 0, PhysicalHitAverage = physical, PhysicalCritAverage = 0 } end
local function added(main, off)
    return DERIVED.impale({ MainHand = main, OffHand = off, TotalDPS = 300, LedgerImpaleExtract = 1, LedgerImpaleCount = 1,
        LedgerImpaleChance = 100, LedgerImpaleChanceCrit = 100, LedgerImpaleEffect = 1 }, { base = 0.3 }) / 100
end
local now = added(hand(200, 50), hand(100, 100)) .. " " .. added(hand(200, 50)) .. " " .. added(nil, hand(100, 100))
switched.POE2_IMPALE_HANDS = "0"
return now, added(hand(200, 50), hand(100, 100)) .. " " .. added(hand(200, 50)) .. " " .. added(nil, hand(100, 100))
"""
    assert run(code) == ["45 22.5 90", "22.5 22.5 0"]  # (300 a second at a mean hit of 150: two hits, each 30 % of 75)


def test_an_equipped_item_counts_by_lines_its_wearer_has():
    """U394: a jewel, a Flask and a Charm aren't Equipped; a Bonded line counts for who may use it alone."""
    text = bridge_text()
    code = cut(text, 'local RESIST_ELEMENTS = {', "}\n") + cut(text, "local function hasResistance(item, element)", "\nend\n") \
        + cut(text, "local function resistItems(env, element)", "\nend\n") + cut(text, "local function runeLineApplies(item, modLine)", "\nend\n") + """
bridge.bondedLineApplies = runeLineApplies
local function item(kind, line, bonded, state, augment)
    return { type = kind, activeBondedState = state, runeModLines = { { line = line, bonded = bonded, augmentType = augment } } }
end
local cold, both = "Bonded: +12% to Cold Resistance", "+20% to all Elemental Resistances"
local function count(...)
    local list = { }
    for i, one in ipairs({ ... }) do list["Slot " .. i] = one end
    return resistItems({ player = { itemList = list } }, "Cold")
end
local function all()
    return count(item("Helmet", both), item("Ring", "+30% to Cold and Chaos Resistances")) .. " " .. count(item("Jewel", both), item("Flask", both), item("Charm", both))
        .. " " .. count(item("Boots", cold, true)) .. " " .. count(item("Boots", cold, true, "all")) .. " " .. count(item("Boots", cold, true, "idol", "Rune"))
        .. " " .. count(item("Boots", cold, true, "idol", "Idol")) .. " " .. count(item("Belt", "+5% to Maximum Cold Resistance"))
end
local now = all()
switched.POE2_EQUIPPED_RESIST = "0"
return now, all()
"""
    assert run(code) == ["2 0 0 1 0 1 0", "2 3 1 1 1 1 0"]


AILMENTS = """
local function stands(text, cooldown, passes, hand, whole)
    local piece = "local output, globalOutput, skillModList, skillData, m_max = ... local ailment, ailmentStacks, skillCfg = 'Ignite', 1, { } "
        .. cut(text, "if not skillData.triggeredOnDeath then\\n\\t\\t\\t\\tif output.Cooldown", "* (globalOutput.HitSpeed or globalOutput.Speed)\\n\\t\\t\\t\\tend") .. " end return ailmentStacks"
    return assert(loadstring(piece))({ Cooldown = cooldown, Time = hand }, { IgniteDuration = 8, Speed = 1 / whole, Time = whole },
        newList({ passes and { name = "CooldownDoesNotLimitSkillSpeed", type = "FLAG", value = true } or nil }), { }, math.max)
end
local function all(text)
    return string.format("%.3f %.3f %.3f %.3f %.3f", stands(text, 4, true, 1.6, 1.6), stands(text, 4, false, 1.6, 1.6), stands(text, nil, false, 1.6, 1.6),
        stands(text, 1, false, 2.5, 2), stands(text, 1, false, 2, 2))
end
return all(source), all(mended)
"""


def test_a_skill_that_passes_its_cooldown_lays_its_ailments_as_often_as_it_hits():
    """U395: Perfect Draw and Stormhunt, timed perfectly: 8 s of Ignite at a use of 1.6 s are 5, not 8 / 4. Without the line the cooldown holds.
    Two weapons that take turns (2.5 s the off hand's, 2 s both): the time of both."""
    before, after = mends(AILMENTS).split(";")
    assert before == "2.000 2.000 5.000 3.200 4.000"
    assert after == "5.000 2.000 5.000 4.000 4.000"


NEED = """
local function need(text, ...)
    local piece = "local out, output, rows, m_max = ... local highestAttributeValue, attr = 90, 'Int' for _, reqSource in ipairs(rows) do local req = reqSource.req "
        .. "local gemAttributeRequirementsSatisfiedByHighestAttribute, strengthSatisfiesMelee = true, reqSource.melee "
        .. cut(text, "local satisfyingAttributeValue = ", "out.source = reqSource") .. " end end return out.val"
    return assert(loadstring(piece))({ val = 0 }, { Str = 120 }, { ... }, math.max)
end
local item, gem, small = { source = "Item", req = 157 }, { source = "Gem", req = 103 }, { source = "Gem", req = 60 }
local blade = { source = "Item", req = 110, melee = true }
local function all(text) return need(text, item, gem) .. " " .. need(text, gem, item) .. " " .. need(text, small) .. " " .. need(text, small, gem) .. " " .. need(text, blade) end
return all(perform), all(performed)
"""


def test_the_greatest_need_of_an_attribute_stays():
    """U397, Adaptive Capability: a gem over your highest Attribute (90) asks 103, the item before it 157. A gem under it asks nothing, and
    Strength still pays for a melee weapon (Jarngreipr)."""
    assert mends(NEED).split(";") == ["103 157 0 103 0", "157 157 0 103 0"]


FLASKS = """
calcLib = { mod = function(list, cfg, ...) return (1 + list:Sum("INC", cfg, ...) / 100) * list:More(cfg, ...) end }
local function filled(text, buffs, own, mode)
    local db = newList(own or { { name = "FlaskLifeRecovery", type = "INC", value = 20 } })
    function db:EvalMod(mod) return mod.value end
    local list = { }
    for i, buff in ipairs(buffs) do
        local skill = newList(buff.lines or { })
        function skill:GetCondition(name) return name == "true" end
        list[i] = { skillModList = skill, skillCfg = { }, buffList = { buff }, activeEffect = { statSet = { skillFlags = { totem = buff.totem } } } }
        buff.modList = { { name = "FlaskLifeRecovery", type = "INC", value = buff.value }, { name = "Damage", type = "INC", value = 99 } }
    end
    local env = { mode = "MAIN", mode_buffs = mode ~= false, player = { modDB = db, activeSkillList = list }, enemyDB = { GetCondition = function() return false end } }
    local line = lineOf(text, 'local flaskRecInc = modDB:Sum("INC", nil, "Flask"..type.."Recovery")')
    return assert(loadstring("local modDB, env, type = ... " .. line .. " return flaskRecInc"))(db, env, "Life")
end
local function buff(value, name, more)
    local b = more or { }
    b.type, b.name, b.value = b.type or "Buff", name or "Herbalism I", value
    return b
end
local function all(text)
    return filled(text, { }) .. " " .. filled(text, { buff(30) }) .. " " .. filled(text, { buff(30), buff(30) }) .. " " .. filled(text, { buff(30), buff(50, "Herbalism II") })
        .. " " .. filled(text, { buff(30, nil, { cond = "false" }) }) .. " " .. filled(text, { buff(30, nil, { totem = true }) })
        .. " " .. filled(text, { buff(30, nil, { type = "Aura" }) }) .. " " .. filled(text, { buff(30) }, nil, false)
        .. " " .. filled(text, { buff(30) }, { { name = "BuffEffectOnSelf", type = "INC", value = 50 } })
        .. " " .. filled(text, { buff(30, nil, { activeSkillBuff = true, lines = { { name = "Magnitude", type = "MORE", value = 100 } } }) })
end
return all(perform), all(performed)
"""


def test_a_flask_that_stays_on_has_herbalism():
    """U396: 30 % (one name counts once, the greatest) on top of your own 20 %; not without its Buff on you; its Effect and Magnitude count."""
    before, after = mends(FLASKS).split(";")
    assert before == "20 20 20 20 20 20 20 20 0 20"
    assert after == "20 50 50 100 20 20 20 20 45 80"


def test_what_the_bridge_says_of_two_monsters():
    """U391: half of the Demon Magus's Life is Energy Shield (EnergyShieldFromLife 50). U399: the Comet-Spawn reaches 9."""
    text = bridge_text()
    magus = cut(text, 'data = { name = "Demon Magus"', 'monsterCategory = "Demon" } }').rsplit("}", 1)[0].removeprefix("data = ")
    spawn = cut(text, 'name = "Verisium Comet-Spawn", monsterTags', "critChance = 5,")
    code = f"""
local function both() local magus, spawn = {magus}, {{ {spawn} }} return tostring(magus.energyShield) .. " " .. magus.life .. " " .. spawn.attackRange end
local now = both()
switched.POE2_MAGUS_SHIELD, switched.POE2_SPAWN_REACH = "0", "0"
return now, both()
"""
    assert run(code) == ["0.5 3 9", "nil 3 15"]


def test_a_weapons_parry_has_its_gem():
    """U393: "+N to Level of all Melee Skills" reaches a granted skill through its gem; the two-handed sword's and the dagger's had none."""
    from builder import ENGINE_DIR

    text = (ENGINE_DIR / "data10_patch.lua").read_text(encoding="utf-8")
    code = """
local gems = { buckler = { name = "Parry", grantedEffectId = "ParryPlayer", tags = { melee = true }, additionalStatSet1 = "ParryDashPlayer" } }
local function added(off)
    switched.POE2_PARRY_GEMS = off
    local M = { applied = { weaponParryGems = 0 }, addedParry = { ParrySwordTwoHandPlayer = true, ParryDaggerPlayer = true, ParrySwordPlayer = true } }
    local function copy(t) if type(t) ~= "table" then return t end local o = { } for k, v in pairs(t) do o[k] = copy(v) end return o end
    local parry = PARRY
    local function parryData() return parry end
""" + cut(text, "function M.gems(gems)", "\nend\n") + """
    local all, names = copy(gems), { }
    M.gems(all)
    for id, gem in pairs(all) do
        if id ~= "buckler" then names[#names + 1] = gem.grantedEffectId .. (gem.tags.melee and gem.name == "Parry" and not gem.additionalStatSet1 and "" or "?") end
    end
    table.sort(names)
    return table.concat(names, " ")
end
return added(), added("0")
"""
    table = (ENGINE_DIR / "data10_parry.lua").read_text(encoding="utf-8")
    code = "PARRY = (function() " + table + " end)()\n" + code
    assert run(code) == ["ParryDaggerPlayer ParrySwordPlayer ParrySwordTwoHandPlayer", "ParrySwordPlayer"]


def test_one_supports_debuff_counts_once():
    """U399, Blinding Potency on Raise Zombie: by the summoning skill and by the Zombie's own. The greatest holds, whichever comes first;
    another support's, a line with other words and what isn't a support's stay."""
    code = """
modLib = { compareModParams = function(a, b) return a.name == b.name and a.type == b.type end }
""" + cut(bridge_text(), "function bridge.supportsDebuffsOnce(debuffs)", "\nend\n") + """
local function blind(value, source, name) return { name = name or "BlindEffect", type = "INC", value = value, source = source or "Skill:SupportBlindPlayerTwo" } end
local function sum(debuffs)
    local all, rows = 0, 0
    for _, list in pairs(bridge.supportsDebuffsOnce(debuffs)) do
        for _, mod in ipairs(list) do all, rows = all + mod.value, rows + 1 end
    end
    return all .. "/" .. rows
end
return sum({ ["Raise Zombie"] = { blind(40) }, ["Zombie Slam"] = { blind(40) } }) .. " " .. sum({ A = { blind(40) }, B = { blind(60) } })
    .. " " .. sum({ A = { blind(60) }, B = { blind(40), blind(5, "Skill:SupportOther") } }) .. " " .. sum({ A = { blind(40) }, B = { blind(40, nil, "Other") } })
    .. " " .. sum({ A = { blind(40, "Skill:Smoke") }, B = { blind(40, "Skill:Smoke") } }) .. " " .. sum({ A = { blind(20), blind(20) } })
"""
    assert run(code) == ["40/1 60/1 65/2 80/2 80/2 40/2"]


def test_a_part_leaves_out_what_the_game_leaves_out():
    """U399, Acidic Concoction: the flask 1.8 m, its cloud and the cloud's Explosion 1.5 m."""
    from builder import ENGINE_DIR

    text = (ENGINE_DIR / "data10_patch.lua").read_text(encoding="utf-8")
    piece = cut(text, "	for id, want in pairs(extraSets().skills) do", "M.applied.sets = M.applied.sets + 1") + "\n end end end"
    code = "SETS = (function() " + (ENGINE_DIR / "data10_sets.lua").read_text(encoding="utf-8") + " end)()\n" + """
local function radii(off)
    switched.POE2_PART_IGNORES = off
    local M, file = { applied = { sets = 0 } }, "other"
    local function copy(t) if type(t) ~= "table" then return t end local o = { } for k, v in pairs(t) do o[k] = copy(v) end return o end
    local function extraSets() return SETS end
    local skills = { AcidicConcoctionPlayer = { statSets = { { constantStats = { { "active_skill_base_area_of_effect_radius", 18 }, { "flask_throw_base_charges_used", 5 } }, levels = { } } } } }
""" + piece + """
    local out = { }
    for _, set in ipairs(skills.AcidicConcoctionPlayer.statSets) do
        for _, row in ipairs(set.constantStats) do if row[1] == "active_skill_base_area_of_effect_radius" or row[1]:find("charges_used") then out[#out + 1] = row[2] end end
    end
    return table.concat(out, " ")
end
return radii(), radii("0")
"""
    assert run(code) == ["18 5 15 5 15 5", "18 5 18 5 18 5"]
