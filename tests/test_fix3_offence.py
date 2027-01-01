"""FIX3: faults in the middle of Path of Building's calcs.offence, mended in its source as the bridge loads (engine/bridge.lua,
OFFENCE_MENDS). Pieces of that source, before and after the mend, run in a bare LuaJIT state with small stand-ins: no engine."""
from __future__ import annotations

import pytest

LIST = """
local block, source, perform = ...
bridge, engineLog = { }, { }
assert(loadstring(block, "=mends"))()
function copyTable(t, flat)
    local out = { }
    for k, v in pairs(t) do out[k] = not flat and type(v) == "table" and copyTable(v) or v end
    return out
end
SkillType = { CreatesCompanion = 7, Triggered = 8, Spell = 9, CrossbowSkill = 10, Grenade = 11, Wolf = 12, Hazard = 13,
    Attack = 14, Hit = 15, Buff = 16, Minion = 17, Persistent = 18, CreatesMinion = 19 }
ModFlag = { Attack = 1, Spell = 2, Thorns = 4, Melee = 8 }
function band(a, b) return bit.band(a, b) end
function bor(...) return bit.bor(...) end
function bnot(a) return bit.bnot(a) end
function newList(mods)  -- (Path of Building's own rules: a line's flags are all in the question's; its conditions and types hold there)
    local l = { }
    for i, m in ipairs(mods) do l[i] = m end
    local function met(m, cfg)
        cfg = cfg or { }
        if bit.band(m.flags or 0, cfg.flags or 0) ~= (m.flags or 0) then return false end
        for _, tag in ipairs(m) do
            if tag.type == "Condition" and not (cfg.skillCond and cfg.skillCond[tag.var]) then return false end
            if tag.type == "SkillType" and not (cfg.skillTypes and cfg.skillTypes[tag.skillType]) then return false end
        end
        return true
    end
    function l:Tabulate(kind, cfg, ...)
        local out = { }
        for i = 1, select("#", ...) do
            for _, m in ipairs(self) do
                if m.type == kind and m.name == select(i, ...) and met(m, cfg) then out[#out + 1] = { value = m.value, mod = m } end
            end
        end
        return out
    end
    function l:Sum(kind, cfg, ...)
        local sum = 0
        for _, row in ipairs(self:Tabulate(kind, cfg, ...)) do sum = sum + row.value end
        return sum
    end
    function l:More(cfg, ...)
        local more = 1
        for _, row in ipairs(self:Tabulate("MORE", cfg, ...)) do more = more * (1 + row.value / 100) end
        return more
    end
    function l:Flag(cfg, ...) return #self:Tabulate("FLAG", cfg, ...) > 0 end
    function l:Override(cfg, ...) local row = self:Tabulate("OVERRIDE", cfg, ...)[1] return row and row.value end
    function l:NewMod(name, kind, value, from, flags, words, ...)
        self[#self + 1] = { name = name, type = kind, value = value, source = from, flags = flags or 0, keywordFlags = words or 0, ... }
    end
    return l
end
function cut(text, first, last)  -- (the piece from `first` up to and with `last`)
    local from = assert(text:find(first, 1, true), first)
    local _, to = text:find(last, from, true)
    return text:sub(from, assert(to, last))
end
function lineOf(text, words)  -- (the whole line that holds `words`)
    local at = assert(text:find(words, 1, true), words)
    while text:sub(at - 1, at - 1) ~= "\\n" do at = at - 1 end
    return text:sub(at, text:find("\\n", at, true)), at
end
source = source:gsub("\\r\\n", "\\n")
mended = bridge.mendOffenceSource(source)
perform = perform:gsub("\\r\\n", "\\n")
performed = bridge.mendOffenceSource(perform, nil, bridge.PERFORM_MENDS)
"""


# Path of Building's reader as the bridge meets it: one line it knows, the rest left over.
READER = """
function bridge_env() end
modLib = { createMod = function(name, kind, value, from, flags, ...)
    if type(flags) == "table" then return { name = name, type = kind, value = value, source = from, flags = 0, flags, ... } end
    return { name = name, type = kind, value = value, source = from, flags = flags or 0, ... }
end, parseMod = function(line) if line == "Unaffected by Ignite" then return { "its own" } end return { }, line end }
"""


def _run(code: str) -> str:
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    runtime, offence = POB_DIR / "runtime", POB_DIR / "src/Modules/CalcOffence.lua"
    perform = POB_DIR / "src/Modules/CalcPerform.lua"
    if not runtime.exists() or not offence.exists():
        pytest.skip("no Path of Building here")
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    words = bridge.index("bridge.WORDS_10 = {")
    start = bridge.index("bridge.OFFENCE_MENDS = {")
    own = bridge.index("function bridge.fixedAttackTime(activeSkill)")
    hits = bridge.index("local IMPALE_NO_EXTRACT")
    part = bridge.index("function bridge.dropPart(effect, at, label)")
    traps, crits, lines = (bridge.index(f"function bridge.{name}(") for name in ("trapsOwnCopy", "critOfEveryLevel", "multiplierLines"))
    block = (READER + bridge[words:bridge.index("-- (PBEXPORT3, BRIDGE_POB_DATA_10) 1.0's Stone Runes", words)]
             + bridge[own:bridge.index("function bridge.installFixedAttackTime()", own)]
             + bridge[hits:bridge.index("local function setImpale(env)", hits)]
             + bridge[part:bridge.index("if BRIDGE_DATA10 and", part)]
             + bridge[traps:bridge.index("\ndo\n", traps)] + "\n"
             + bridge[crits:bridge.index("if BRIDGE_DATA10 and", crits)]
             + bridge[lines:bridge.index("\nend\n", lines) + 5]
             + bridge[start:bridge.index("-- (as installCharmCap does with calcs.perform", start)])
    lua = LuaState(runtime)
    try:
        return b";".join(lua.run(LIST + code, "fix3_offence", block, offence.read_text(encoding="utf-8"),
                                 perform.read_text(encoding="utf-8"))).decode("utf-8")
    finally:
        lua.close()


def test_every_mend_finds_its_place_and_the_module_still_loads():
    told = _run("""
local _, done = bridge.mendOffenceSource(source)
assert(loadstring(source, "=before"))
local chunk, why = loadstring(mended, "=after")
local _, others = bridge.mendOffenceSource(perform, nil, bridge.PERFORM_MENDS)
local second, whyNot = loadstring(performed, "=perform")
return #done .. " of " .. #bridge.OFFENCE_MENDS, tostring(why), #others .. " of " .. #bridge.PERFORM_MENDS, tostring(whyNot), table.concat(engineLog, " / ")
""")
    count, why, others, why_not, log = told.split(";")
    assert count.split(" of ")[0] == count.split(" of ")[1] and why == "nil" and log == ""
    assert others.split(" of ")[0] == others.split(" of ")[1] and why_not == "nil"


def test_a_mend_can_be_switched_off_and_a_lost_place_is_told():
    assert _run("""
local as_before, none = bridge.mendOffenceSource(source, function() return true end)
local _, lost = bridge.mendOffenceSource("nothing of it")
return tostring(as_before == source), #none, #lost, #engineLog == #bridge.OFFENCE_MENDS and "told" or "silent"
""") == "true;0;0;told"


COMPANION = """
local function lent(text)
    local list = newList({ { name = "CompanionDamageAppliesToPlayer", type = "FLAG", value = true },
        { name = "MinionModifier", type = "LIST", value = { mod = { name = "Damage", type = "INC", value = 40 } }, { type = "SkillType", skillType = 7 } },
        { name = "MinionModifier", type = "LIST", value = { mod = { name = "Damage", type = "INC", value = 9 } } } })
    local cfg = { skillTypes = { [9] = true } }
    function modHasSkillType(mod, kind) return mod[1] and mod[1].skillType == kind end
    local piece = cut(text, 'if skillModList:Flag(nil, "CompanionDamageAppliesToPlayer") then', "\\n\\tend\\n")
    assert(loadstring("local skillModList, skillCfg = ... " .. piece))(list, cfg)
    return list:Sum("INC", cfg, "Damage") .. (cfg.skillTypes[7] and " a Companion's" or " its own") .. (cfg.skillTypes[9] and " Spell" or "")
end
return lent(source), lent(mended)
"""


def test_inspiring_ally_leaves_the_skill_what_it_is():
    """U369: the increases for Companions reach you either way; a Spell isn't a skill that makes a Companion for it."""
    before, after = _run(COMPANION).split(";")
    assert before == "40 a Companion's Spell"
    assert after == "40 its own Spell"


CRITICAL = """
calcLib = { mod = function(list, cfg, ...) return (1 + list:Sum("INC", cfg, ...) / 100) * list:More(cfg, ...) end }
data = { gameConstants = { HeavyStunDamageScale = 2, PinDamageScale = 1, FreezeDamageScale = 1, ElectrocuteDamageScale = 1 },
    monsterPoiseThresholdTable = { 1000 }, buildupTypes = { } }
for _, a in ipairs({ "Freeze", "Electrocute", "HeavyStun", "Pin" }) do data.buildupTypes[a] = { ScalesFrom = { Physical = a == "HeavyStun" } } end
local ONLY = { type = "Condition", var = "CriticalStrike" }
local function hit(text)
    local list = newList({ { name = "EnemyShockMagnitude", type = "INC", value = 40, ONLY }, { name = "EnemyHeavyStunBuildup", type = "MORE", value = 20, ONLY },
        { name = "PoisonChance", type = "BASE", value = 50, ONLY }, { name = "CanPin", type = "FLAG", value = true, ONLY } })
    local cfg = { skillCond = { CriticalStrike = false } }
    local out = { CritChance = 25, ShockChanceOnHit = 10, ShockChanceOnCrit = 30 }
    local chances = cut(text, 'for _, val in ipairs({"OnHit", "OnCrit"}) do', text == mended
        and 'output[flatAilment.."Chance" .. val] = bridge.lastBoltBleed(activeSkill, flatAilment, chance)\\n'
        or 'output[flatAilment.."Chance" .. val] = chance\\n') .. " end "
    local built = cut(text, 'for _, ailment in ipairs({"Freeze", "Electrocute", "HeavyStun", "Pin"}) do',
        'globalOutput[ailment .. "BuildupAvg"] = 0\\n') .. " end end "
    local shock = cut(text, 'output[ailment.."EffectMod"] = ' .. (text == mended and "bridge" or "calcLib.mod"), "\\n")
    assert(loadstring([[local skillModList, cfg, output, enemyDB, globalOutput, skillFlags, env = ...
        local m_min, m_floor, flatAilment = math.min, math.floor, "Poison"
        local activeSkill = { skillModList = skillModList, skillCfg = cfg, skillTypes = { } }
        -- (Path of Building's own shape: 100 a hit, 200 a Critical one, only of what can build it up)
        local function calcMinMaxPoiseSourceDamage(ailment, from)
            local on = from.Physical or skillModList:Flag(cfg, "Can" .. ailment)
            local plain, crit = on and 100 or 0, on and 200 or 0
            return plain, plain, plain, crit, crit, crit, plain * (1 - output.CritChance / 100) + crit * output.CritChance / 100
        end
        ]] .. chances .. built .. ' local ailment = "Shock" ' .. shock, "=piece"))(list, cfg, out, newList({ }), out, { hit = true }, { enemyLevel = 1 })
    return string.format("poison %g %g shock %.4f stun %.4f pin %.4f mark %s", out.PoisonChanceOnHit, out.PoisonChanceOnCrit, out.ShockEffectMod,
        out.HeavyStunBuildupAvg, out.PinBuildupAvg, tostring(cfg.skillCond.CriticalStrike))
end
return hit(source), hit(mended)
"""


def test_what_holds_with_critical_hits_counts_for_their_share():
    """U364: a quarter of the hits are Critical Hits (200 for 100). Before, every hit had what only they have."""
    before, after = _run(CRITICAL).split(";")
    assert before == "poison 0 50 shock 1.4000 stun 30.0000 pin 12.5000 mark true"
    # Shocks: 10 % of three quarters, 30 % of a quarter: half of them by Critical Hits. Stun: (75 + 50 x 1.2) x 2 / 1000; Pin: 50 of 125
    assert after == "poison 0 50 shock 1.2000 stun 27.0000 pin 5.0000 mark false"


WORDS = """
local function told(line)
    local list, extra = modLib.parseMod(line)
    if extra then return "left" end
    local out = { }
    for i, m in ipairs(list) do
        if type(m) == "string" then out[i] = m else
            local inner = type(m.value) == "table" and m.value.mod
            local by = inner or m
            local tags = { }
            for t, tag in ipairs(by) do tags[t] = (tag.neg and "not " or "") .. tostring(tag.var or tag.skillName or tag.skillType) end
            out[i] = (inner and "boss " or "") .. by.name .. " " .. by.type .. " " .. tostring(by.value) .. (by.flags ~= 0 and " flags " .. by.flags or "")
                .. (#tags > 0 and " (" .. table.concat(tags, ", ") .. ")" or "")
        end
    end
    return out[1] .. (out[2] and " + " .. out[2] or "")
end
return told("Unaffected by Ignite"), told("You are Unaffected by Ignite"), told("You are Unaffected by Bleeding"),
    told("Your Skills treat Electrocuted targets as though also Frozen"), told("Critical Hits have Culling Strike"),
    told("Physical Spell Hits inflict Bleeding"), told("35% increased Hazard Critical Hit Damage Bonus"),
    told("The final bolt of Crossbow Attacks inflicts Bleeding on Hit"),
    told("100% of damage with Werewolf and Ice Fragment Skills Converted to Lightning Damage")
"""


def test_texts_that_nothing_read():
    """U363: what Path of Building reads itself stays its own; an unknown ailment stays unread."""
    said = _run(WORDS).split(";")
    assert said[:3] == ["its own", "SelfIgniteEffect MORE -100", "left"]
    assert said[3] == "boss Condition:Frozen FLAG true (Electrocuted)"
    assert said[4:6] == ["CritCanCull FLAG true", "BleedChance BASE 100 flags 2"]
    assert said[6] == "CritMultiplier INC 35 (13)" and said[7] == "LedgerLastBoltBleeds FLAG true"
    assert said[8] == ("PhysicalDamageConvertToLightning BASE 100 (12) + "
                       "PhysicalDamageConvertToLightning BASE 100 (Ice Fragments, not 12)")


BOLTS = """
local function skill(types, saved, on)
    return { skillTypes = types, skillCfg = { }, skillModList = newList({ { name = "CrossbowBoltCount", type = "BASE", value = 5 },
        { name = "ChanceToNotConsumeAmmo", type = "BASE", value = saved }, on and { name = "LedgerLastBoltBleeds", type = "FLAG", value = true } or nil }) }
end
local function chance(...) return string.format("%g", bridge.lastBoltBleed(...)) end
return chance(skill({ [10] = true }, 0, true), "Bleed", 0), chance(skill({ [10] = true }, 50, true), "Bleed", 50),
    chance(skill({ [10] = true, [11] = true }, 0, true), "Bleed", 10), chance(skill({ [10] = true }, 0, false), "Bleed", 10),
    chance(skill({ [10] = true }, 0, true), "Poison", 10)
"""


def test_one_bolt_of_a_loading_bleeds():
    """U363: one of five; with half the shots using none up, one of ten, on top of the chance there is; a Grenade is no bolt."""
    assert _run(BOLTS).split(";") == ["20", "55", "10", "10", "10"]


def test_an_ignite_that_does_nothing_burns_nothing():
    """U363, Goldshaper: "You are Unaffected by Ignite": still Ignited, no burn, and nothing that holds Energy Shield back."""
    from builder.search import boss_hits, bosses

    assert boss_hits.ignite_effect_on_you({}) == 1 and boss_hits.ignite_effect_on_you({"SelfIgniteEffect": 60}) == 0.6
    you = {"Life": 2000, "EnergyShield": 3000, "AilmentThreshold": 1000, "FireTakenHit": 900, "enemySkillTime": 0.7, "SelfIgniteDuration": 100}
    burning = [name for name in bosses.REAL if boss_hits.boss_ailments_on_you({**you, "_boss": name})["ignite"] > 0]
    assert burning, "no boss that Ignites"
    for name in burning:
        plain, safe = ({**you, "_boss": name, "SelfIgniteEffect": effect} for effect in (100, 0))
        before, after = boss_hits.boss_ailments_on_you(plain), boss_hits.boss_ailments_on_you(safe)
        assert after["ignite"] == 0 < before["ignite"] and after["ignited"] == before["ignited"] > 0
        assert any("Unaffected by Ignite" in note["play"] for note in after["notes"])
        assert any(what == "Ignite" for _, _, what in boss_hits.es_dot(plain, land=1.0))
        assert not any(what == "Ignite" for _, _, what in boss_hits.es_dot(safe, land=1.0))


TIMES = """
local function rate(text, time, types, data)
    local piece = cut(text, "local source = copyTable(actor.weaponData1)", 'output = output.MainHand,') .. " }) end return passList[1].source.AttackRate"
    local skillData = data or { }
    skillData.attackTime = time
    local skill = { skillData = skillData, skillTypes = types or { }, weapon1Cfg = { }, activeEffect = { grantedEffect = { } } }
    return string.format("%.4f", assert(loadstring([[local actor, activeSkill, skillData, output, skillFlags = ...
        local passList, t_insert = { }, table.insert
        do ]] .. piece, "=piece"))({ weaponData1 = { AttackRate = 1.25 } }, skill, skillData, { }, { }))
end
local function fixed(time, shortest, ...)
    return tostring(bridge.fixedAttackTime({ skillData = { attackTime = time }, activeEffect = { grantedEffect = { statSets = {
        { stats = { ... }, constantStats = { shortest and { "base_minimum_channel_time_ms", shortest } or { "other", 1 } } } } } } }))
end
return rate(source, 2666), rate(mended, 2666), rate(mended, nil), rate(mended, 1, { [8] = true }), rate(mended, 600, { }, { triggered = true }),
    fixed(500, 500, "display_charge_speed_is_move_speed"), fixed(600, 1300, "display_charge_speed_is_move_speed"),
    fixed(2666, 100), fixed(1500, 3000, "attack_speed_cannot_be_modified")
"""


def test_a_skill_with_its_own_attack_time_keeps_it_with_the_main_hand():
    """U365: Worldcutter takes 2.67 s, not the sword's 0.8 s; what isn't used by you keeps the weapon's. No Attack Speed on the Chariot,
    whose shortest channel is its attack time; Shield Charge's is longer, so it stays as it was."""
    said = _run(TIMES).split(";")
    assert said[:5] == ["1.2500", "0.3751", "1.2500", "1.2500", "1.2500"]
    assert said[5:] == ["500", "nil", "nil", "1500"]


HITS = """
local function asks(flagged, types, ...)
    local sets = { }
    for i, marked in ipairs({ ... }) do sets[i] = { stats = marked and { "display_statset_no_hit_damage" } or { } } end
    return bridge.attackHits({ skillTypes = types, activeEffect = { grantedEffect = { statSets = sets } } }, { attack = flagged }) and "hits" or "none"
end
return asks(true, { [16] = true }, false), asks(true, { [14] = true, [15] = true }, false), asks(true, { [14] = true }, true),
    asks(true, { [14] = true, [15] = true }, true, false), asks(true, { [9] = true, [15] = true }, false), asks(nil, { [9] = true, [15] = true }, false)
"""


def test_a_buff_that_is_marked_as_an_attack_makes_no_attack_hits():
    """U366: Ritual Sacrifice (a Buff) and Dreamer's Wrath (no part of it Hits) take no Impale out; an Attack with one part that Hits does."""
    assert _run(HITS).split(";") == ["none", "hits", "none", "hits", "hits", "none"]


THORNS = """
local function lent(text)
    local list = newList({ { name = "ThornsDamageApplyToAttackDamage", type = "FLAG", value = true }, { name = "Damage", type = "INC", value = 35, flags = 0 },
        { name = "Damage", type = "INC", value = 20, flags = 4 }, { name = "Damage", type = "INC", value = 7, flags = 1 } })
    local piece = cut(text, 'if skillModList:Flag(nil, "ThornsDamageApplyToAttackDamage") then', "\\n\\tend\\n")
    assert(loadstring("local skillModList = ... " .. piece))(list)
    return list:Sum("INC", { flags = 1 }, "Damage")
end
return lent(source), lent(mended)
"""


def test_an_increase_of_all_damage_is_not_lent_from_thorns_as_well():
    """U360: 35 % increased Damage, 20 % increased Thorns Damage, 7 % increased Attack Damage: 62 %, not 97 %."""
    assert _run(THORNS).split(";") == ["97", "62"]


MARK = """
local function boss(text, ...)
    local enemyDB = { conditions = { }, AddList = function() end }
    local slots = { }
    for i, mark in ipairs({ ... }) do slots[i] = { isMark = mark } end
    local piece = cut(text, "for _, slot in ipairs(curseSlots) do\\n\\t\\tenemyDB", 'enemyDB.conditions["Marked"] = true\\n\\t\\tend\\n') .. " end"
    assert(loadstring("local enemyDB, curseSlots = ... " .. piece))(enemyDB, slots)
    return (enemyDB.conditions.Cursed and "Cursed" or "") .. (enemyDB.conditions.Marked and "Marked" or "")
end
return boss(perform, true), boss(performed, true), boss(performed, true, false), boss(performed, false, true), boss(performed, false)
"""


def test_a_mark_does_not_curse_the_boss():
    """U368: a Mark alone leaves the boss Marked; beside a real Curse he is both, whichever comes first."""
    assert _run(MARK).split(";") == ["CursedMarked", "Marked", "CursedMarked", "CursedMarked", "Cursed"]


PART = """
local function skill(...) return { statSets = { { label = "Tendrils" }, ... } } end
local two, other, one = skill({ label = "Damage over Time" }), skill({ label = "Explosion" }), skill()
local done = tostring(bridge.dropPart(two, 2, "Damage over Time")) .. " " .. tostring(bridge.dropPart(other, 2, "Damage over Time")) .. " "
    .. tostring(bridge.dropPart(one, 2, "Damage over Time")) .. " " .. tostring(bridge.dropPart(nil, 2, "Damage over Time"))
local count = 0
for _ in ipairs(two.statSets) do count = count + 1 end
return done, count .. " " .. #two.statSets, two.statSets[2].label, tostring(two.statSets[3]), #other.statSets
"""


def test_a_part_that_the_game_does_not_have_goes():
    """U367: Exsanguinate's old damage over time; a saved build that was set to it reads the first part."""
    assert _run(PART).split(";") == ["true false false false", "1 1", "Tendrils", "nil", "2"]


HANDS = """
local function hands(text, source)
    local list = newList({ { name = "CritMultiplier", type = "MORE", value = 50, source = "Skill:X" }, { name = "Damage", type = "MORE", value = 9, source = source } })
    local out = { }
    for _, roll in ipairs({ -40, -10 }) do
        assert(loadstring("local skillModList = ... " .. lineOf(text, "local inevitableCrits = false")))(list)
        list:NewMod("CritMultiplier", "MORE", roll, source)
        out[#out + 1] = string.format("%.3f", list:More(nil, "CritMultiplier"))
    end
    return table.concat(out, " ") .. " " .. list:More(nil, "Damage")
end
return hands(source, "Tree:55135"), hands(mended, "Tree:55135"), hands(source, "Bifurcated Crit Damage Bonus"), hands(mended, "Bifurcated Crit Damage Bonus")
"""


def test_each_hand_loses_and_gains_by_its_own_rolls():
    """U372: 40 % less for the main hand's rolls, 10 % less for the off hand's: the off hand had both. The skill's other lines stay."""
    assert _run(HANDS).split(";") == ["0.900 0.810 1.09", "0.900 1.350 1.09"] * 2


CONVERTED = """
local function converted(text, backwards)
    local list = newList({ { name = "SkillPhysicalDamageConvertToFire", type = "BASE", value = 40 }, { name = "SkillPhysicalDamageConvertToLightning", type = "BASE", value = 40 },
        { name = "DamageConvertToFire", type = "BASE", value = 75 } })
    local skill = { }
    local piece = "local skillModList, skillCfg, activeSkill, pairs = ... local m_max, m_min, tempTable1 = math.max, math.min, { } "
        .. "local dmgTypeList, isElemental = { 'Physical', 'Lightning', 'Cold', 'Fire', 'Chaos' }, { Lightning = true, Cold = true, Fire = true } "
        .. "local function round(v) return math.floor(v + 0.5) end local function wipeTable(t) for k in next, t or { } do t[k] = nil end return t or { } end "
        .. cut(text, "local function processDamageConversion(", "\\nend\\n") .. " activeSkill.gainTable = { } "
        .. cut(text, "activeSkill.conversionTable = wipeTable(activeSkill.conversionTable)", "activeSkill.conversionTable[damageType].mult = 1 - m_min(convertedTotal / 100, 1)\\n\\n\\tend\\n")
    assert(loadstring(piece))(list, { }, skill, function(t)  -- (the kinds in one order, then in the other: Lua's own order is no rule)
        local names, at = { }, 0
        for name in next, t do names[#names + 1] = name end
        table.sort(names, function(a, b) if backwards then return tostring(a) > tostring(b) end return tostring(a) < tostring(b) end)
        return function() at = at + 1 if names[at] ~= nil then return names[at], t[names[at]] end end
    end)
    local row = skill.conversionTable.Physical
    return string.format("%.2f %.2f %.2f", row.Fire, row.Lightning, row.mult)
end
return converted(source), converted(source, true), converted(mended), converted(mended, true)
"""


def test_converted_damage_arrives_whole():
    """U373: 40 % of Physical becomes Fire and 40 % Lightning by the skill, then 75 % of all of it Fire: 40 + 30 + 15 = 85 %, 10 % Lightning,
    5 % Physical, in whatever order the kinds come."""
    before, turned, after, after_turned = _run(CONVERTED).split(";")
    assert after == after_turned == "0.85 0.10 0.05"
    assert before != turned  # (one build, two numbers)


KINDS = """
local function kinds(text)
    local function skill(id, minion, ...)
        local types = { }
        for _, t in ipairs({ ... }) do types[SkillType[t]] = true end
        return { activeEffect = { grantedEffect = { id = id } }, skillTypes = types, minion = minion and { modDB = { multipliers = { } } } }
    end
    local list = { skill("Raven", true, "Minion", "Persistent", "CreatesMinion"), skill("Djinn", true, "Minion", "Persistent", "CreatesMinion"),
        skill("Djinn", true, "Minion", "Persistent", "CreatesMinion"), skill("Sacrifice", false, "Minion", "Persistent"),
        skill("Wolf", true, "Minion", "CreatesMinion"), skill("Spark", false, "Spell") }
    local env = { player = { activeSkillList = list }, modDB = { multipliers = { } } }
    for _, one in ipairs(list) do
        assert(loadstring("local env, activeSkill, minionTypeCount = ... " .. lineOf(text, 'env.modDB.multipliers["PersistentMinionTypes"]')))(env, one, 3)
    end
    return env.modDB.multipliers.PersistentMinionTypes .. " " .. tostring(list[1].minion.modDB.multipliers.PersistentMinionTypes)
        .. " " .. tostring(list[5].minion.modDB.multipliers.PersistentMinionTypes)
end
return kinds(perform), kinds(performed)
"""


def test_a_minion_knows_how_many_kinds_of_persistent_minions_you_have():
    """U374: two kinds (two Djinns are one, Sacrifice makes no minion of its own, a Wolf that isn't Persistent is none), on each minion's
    list; your own count, which Muster asks, stays."""
    assert _run(KINDS).split(";") == ["3 nil nil", "3 2 2"]


RAGE = """
local function regen(text, held)
    local db = newList({ { name = "RageRegenPercent", type = "BASE", value = 6 }, { name = "RageRegenPercent", type = "BASE", value = 0 } })
    function db:NewMod(name, kind, value) self.added = (self.added or 0) + value assert(name == "RageRegen" and kind == "BASE") end
    local output = { }
    assert(loadstring("local modDB, output, stacks, maxStacks = ... " .. lineOf(text, "output.MaximumRage = maxStacks")))(db, output, held, 43)
    assert(output.MaximumRage == 43)
    return string.format("%.2f", (db.added or 0) + held * 6 / 100)  -- (PoB's own part comes from the Rage held)
end
return regen(perform, 3) .. " " .. regen(perform, 43), regen(performed, 3) .. " " .. regen(performed, 43) .. " " .. regen(performed, 0)
"""


def test_rage_regenerated_is_a_share_of_the_maximum():
    """U431: Furious Wellspring's 6 % of 43 Rage, however much of it is held."""
    assert _run(RAGE).split(";") == ["0.18 2.58", "2.58 2.58 2.58"]


BROKEN = """
local function has(yes) return { GetCondition = function(_, name) return yes and name == "CanArmourBreakBelowZero" end } end
local function below(text, hitters, yours)
    return assert(loadstring("local modDB, env, cfg = ... " .. lineOf(text, 'GetCondition("CanArmourBreakBelowZero"') .. " return 'below' end return 'plain'"))(
        has(hitters), { player = { modDB = has(yours) } })
end
local function taken(text, broken)
    local you, minion, boss = { }, { }, newList({ broken and { name = "Condition:ArmourFullyBroken", type = "FLAG", value = true } or nil })
    local _, at = lineOf(text, 'enemyDB:Flag(nil, "Condition:ArmourFullyBroken")')
    local piece = text:sub(at, select(2, text:find("\\n\\t\\tend\\n", at, true)))
    for _, actor in ipairs({ you, minion }) do
        assert(loadstring("local actor, env, modDB, enemyDB = ... " .. piece))(actor, { player = you, minion = minion }, newList({ }), boss)
    end
    return boss:Sum("INC", { flags = 1 }, "PhysicalDamageTaken")
end
ModFlag.Hit = 1
return below(source, false, true) .. " " .. below(mended, false, true), below(mended, true, true) .. " " .. below(mended, false, false),
    taken(perform, true) .. " " .. taken(performed, true) .. " " .. taken(performed, false)
"""


def test_the_boss_has_one_armour_whoever_hits():
    """U375: Armour that you can break below 0 is below 0 for a minion's hit too. U376: Fully Broken Armour counts once, not again for the minion."""
    assert _run(BROKEN).split(";") == ["plain below", "below plain", "40 20 0"]


FIXED = """
local function timed(text)
    local output = { }
    assert(loadstring("local skillData, activeSkill, output = ... if false then " .. cut(text, "elseif skillData.fixedCastTime then", "elseif skillData.triggerTime")
        :gsub("elseif skillData.triggerTime$", "end")))({ fixedCastTime = true }, { activeEffect = { grantedEffect = { castTime = 0.5 } } }, output)
    return output.Speed .. " " .. tostring(output.CastRate)
end
return timed(source), timed(mended)
"""


def test_a_skill_with_a_fixed_time_has_a_rate_before_its_cooldown():
    """U378: 0.5 s a use is 2 a second, which its cooldown then holds as any other's."""
    assert _run(FIXED).split(";") == ["2 nil", "2 2"]


TRAPS = """
local dark = { id = "Dark", levels = { { baseMultiplier = 0.5 } } }
local own = { id = "Own", levels = { { } } }
local trap, blade = { grantedEffect = { id = "Throw" }, additionalGrantedEffects = { own, dark } }, { grantedEffect = { id = "Blade" }, additionalGrantedEffects = { dark } }
local gems = { trap = trap, again = trap, blade = blade }
local first, second = bridge.trapsOwnCopy(gems, trap, 1), bridge.trapsOwnCopy(gems, trap, 2)
second.levels[1].cooldown = 5
local rune, none = { levels = { { critChance = 7 }, { cooldown = 8 }, { critChance = 9 } } }, { levels = { { }, { } } }
bridge.critOfEveryLevel(rune) bridge.critOfEveryLevel(none) bridge.critOfEveryLevel(nil)
return tostring(first == own) .. " " .. tostring(trap.additionalGrantedEffects[2] == second) .. " " .. second.id .. " " .. second.levels[1].baseMultiplier,
    tostring(blade.additionalGrantedEffects[1] == dark) .. " " .. tostring(dark.levels[1].cooldown),
    rune.levels[1].critChance .. " " .. rune.levels[2].critChance .. " " .. rune.levels[3].critChance .. " " .. tostring(none.levels[2].critChance)
"""


def test_a_trap_does_not_hand_its_cooldown_to_other_gems():
    """U377: the engulfing that Null Trap shares with Blade of Night: the trap gets a copy for its cooldown. U380: a level that says no
    chance of its own crits as the first one does."""
    assert _run(TRAPS).split(";") == ["true true Dark 0.5", "true nil", "7 7 9 nil"]


COUNTS = """
jsonNumber = function(v) return v end
local function per(name, value, var) return { name = name, type = "MORE", value = value, source = "Skill:W", { type = "Multiplier", var = var } } end
local yours = { mods = { Damage = { per("Damage", 3, "Ravens") } }, GetMultiplier = function() return 29.85 end }
local own = { per("Damage", 5, "Ravens"), per("AreaOfEffect", 5, "Ravens"), per("Damage", 1, "Else"), parent = yours }
local laid = { per("Speed", 2, "Ravens"), parent = own }
build = { calcsTab = { mainEnv = { player = { modDB = yours, activeSkillList = { { activeEffect = { grantedEffect = { name = "Winged Entropy" } }, skillModList = laid } } } } } }
local function told()
    local out = { }
    for _, line in ipairs(bridge.multiplierLines({ vars = { "Ravens" } }).lines) do out[#out + 1] = line.name .. " " .. line.value .. " " .. tostring(line.skill) end
    table.sort(out)
    return table.concat(out, ", ")
end
local after = told()
bridge_env = function() return "0" end
return after, told()
"""


def test_a_skills_own_counting_lines_are_found():
    """U379: the skill's own lines and its supports' stand below the list that calcs.perform lays on them; yours are told once."""
    after, before = _run(COUNTS).split(";")
    assert after == "AreaOfEffect 5 Winged Entropy, Damage 3 nil, Damage 5 Winged Entropy, Speed 2 Winged Entropy"
    assert before == "Damage 3 nil"


def test_arctic_armour_is_never_cast_so_it_costs_no_mana():
    """U361: with a line that gives every Spell a cost (Archmage), a Spell that is always on pays nothing; one that you cast at its
    cooldown (Dancing Mirages) does."""
    from types import SimpleNamespace

    from builder.search import assumptions

    groups = [{"index": i, "gems": [{"name": name, "support": False}]} for i, name in enumerate(("Spark", "Arctic Armour", "Dancing Mirages"), 1)]
    rows = [{"index": 2, "name": "Arctic Armour", "manaCost": 72.0, "cooldown": 0.25},
            {"index": 3, "name": "Dancing Mirages", "manaCost": 72.0, "cooldown": 6.0}]
    build = SimpleNamespace(main_group=lambda: groups[0], groups=lambda: groups, call=lambda name, **kw: {"rates": rows})
    total, how = assumptions.side_mana_spend(build)
    assert total == pytest.approx(72.0 / 6.0) and "Arctic Armour" not in how


@pytest.mark.parametrize("main, off, hits, share", [
    ("One Handed Mace", None, (90, 0), 0), ("Quarterstaff", None, (90, 0), 0), ("Two Handed Axe", None, (90, 0), 1), ("Dagger", "Dagger", (90, 90), 1),
    ("One Handed Sword", "One Handed Mace", (90, 90), 0.5), ("One Handed Sword", "Shield", (90, 0), 1), (None, None, (90, 0), 1)])
def test_wind_blades_come_from_bladed_weapons_only(main, off, hits, share):
    """U298: Swords, Axes and Daggers have blades; with two weapons that both hit, the share of those that have one."""
    from types import SimpleNamespace

    from builder.search import mechr1

    worn = {slot: SimpleNamespace(type=kind) for slot, kind in (("Weapon 1", main), ("Weapon 2", off)) if kind}
    build = SimpleNamespace(equipped=worn, call=lambda name, **kw: dict(zip(("MainHand.AverageHit", "OffHand.AverageHit"), hits)))
    assert mechr1.bladed_share(build) == share


WAYPOINTS = """
local out = { }
for _, mod in ipairs(modLib.parseMod("Wayfarer")) do out[#out + 1] = mod.name .. " " .. mod.value .. " " .. mod[1].var end
table.sort(out)
local env = { modDB = { multipliers = { } }, build = { characterLevel = 90 } }
assert(loadstring("local env = ... " .. lineOf(performed, "env.keystonesAdded = { }")))(env)
return table.concat(out, ", "), bridge.waypoints(1) .. " " .. bridge.waypoints(8) .. " " .. bridge.waypoints(65) .. " " .. bridge.waypoints(nil),
    env.modDB.multipliers.WaypointsDiscovered
"""


def test_wayfarer_counts_the_waypoints_up_to_your_level():
    """U310: +5 Armour and Evasion and +1 % Elemental Resistances for each; 103 once the campaign is done."""
    lines, by_level, at_90 = _run(WAYPOINTS).split(";")
    assert lines == "Armour 5 WaypointsDiscovered, ElementalResist 1 WaypointsDiscovered, Evasion 5 WaypointsDiscovered"
    assert by_level == "0 7 103 103" and at_90 == "103"


CANNOT = """
local cannot = { Chill = true, Shock = true, Ignite = true }  -- (Elemental Focus)
local function asked(text, flags, ailment, kind, default)
    local piece = cut(text, "local function canDoAilment(ailmentType, damageType, defaultDamageTypes)", "\\n\\t\\tend\\n")
    local list = { Flag = function(_, _, name) return flags[name] or false end }
    local can = assert(loadstring("local skillModList, cfg, canDeal, ailmentData = ... " .. piece .. " return canDoAilment"))(
        list, { }, { Fire = true, Cold = true }, { Chill = { associatedType = "Cold" }, Shock = { associatedType = "Lightning" } })
    return can(ailment, kind, default) and "yes" or "no"
end
local focus = { CannotChill = true, CannotShock = true, FireCanChill = true, FireCanShock = true }
local passive = { FireCanChill = true, ColdCannotChill = true }
local function all(text)
    return asked(text, focus, "Chill", "Fire") .. " " .. asked(text, focus, "Shock", "Fire") .. " " .. asked(text, focus, "Chill", "Cold")
        .. " " .. asked(text, passive, "Chill", "Fire") .. " " .. asked(text, passive, "Chill", "Cold") .. " " .. asked(text, { }, "Chill", "Cold")
end
return all(source), all(mended)
"""


def test_a_skill_that_cannot_inflict_an_ailment_inflicts_none():
    """U260: Elemental Focus beside "All Damage from Hits Contributes to Chill Magnitude": no Chill and no Shock from Fire either. A
    type's own "Cold cannot Chill" leaves Fire its Chill, and a skill without the support keeps all."""
    before, after = _run(CANNOT).split(";")
    assert before == "yes yes no yes no yes"
    assert after == "no no no yes no yes"


def test_the_one_boss_is_counted_for_the_new_words_too():
    from builder.search import conditions

    for line in ("3% increased Attack Speed per Enemy within 2 metres", "3% increased Attack Speed per Enemy in Close Range"):
        assert conditions._nearby_enemies([line], {})[0] == 1
    assert conditions._nearby_enemies(["30% increased Stun Buildup against enemies within 2 metres"], {}) == (0, "")
