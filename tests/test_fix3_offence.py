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
    Attack = 14, Hit = 15, Buff = 16 }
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
    block = (READER + bridge[words:bridge.index("-- (PBEXPORT3, BRIDGE_POB_DATA_10) 1.0's Stone Runes", words)]
             + bridge[own:bridge.index("function bridge.installFixedAttackTime()", own)]
             + bridge[hits:bridge.index("local function setImpale(env)", hits)]
             + bridge[part:bridge.index("if BRIDGE_DATA10 and", part)]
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
    """U362: the increases for Companions reach you either way; a Spell isn't a skill that makes a Companion for it."""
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
