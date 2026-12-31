"""FIX3: faults in the middle of Path of Building's calcs.offence, mended in its source as the bridge loads (engine/bridge.lua,
OFFENCE_MENDS). Pieces of that source, before and after the mend, run in a bare LuaJIT state with small stand-ins: no engine."""
from __future__ import annotations

import pytest

LIST = """
local block, source = ...
bridge, engineLog = { }, { }
assert(loadstring(block, "=mends"))()
function copyTable(t, flat)
    local out = { }
    for k, v in pairs(t) do out[k] = not flat and type(v) == "table" and copyTable(v) or v end
    return out
end
SkillType = { CreatesCompanion = 7, Triggered = 8, Spell = 9 }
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
"""


def _run(code: str) -> str:
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    runtime, offence = POB_DIR / "runtime", POB_DIR / "src/Modules/CalcOffence.lua"
    if not runtime.exists() or not offence.exists():
        pytest.skip("no Path of Building here")
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    start = bridge.index("bridge.OFFENCE_MENDS = {")
    block = bridge[start:bridge.index("-- (as installCharmCap does with calcs.perform", start)]
    lua = LuaState(runtime)
    try:
        return b";".join(lua.run(LIST + code, "fix3_offence", block, offence.read_text(encoding="utf-8"))).decode("utf-8")
    finally:
        lua.close()


def test_every_mend_finds_its_place_and_the_module_still_loads():
    told = _run("""
local _, done = bridge.mendOffenceSource(source)
assert(loadstring(source, "=before"))
local chunk, why = loadstring(mended, "=after")
return #done .. " of " .. #bridge.OFFENCE_MENDS, tostring(why), table.concat(engineLog, " / ")
""")
    count, why, log = told.split(";")
    assert count.split(" of ")[0] == count.split(" of ")[1] and why == "nil" and log == ""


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
    local chances = cut(text, 'for _, val in ipairs({"OnHit", "OnCrit"}) do', 'output[flatAilment.."Chance" .. val] = chance\\n') .. " end "
    local built = cut(text, 'for _, ailment in ipairs({"Freeze", "Electrocute", "HeavyStun", "Pin"}) do',
        'globalOutput[ailment .. "BuildupAvg"] = 0\\n') .. " end end "
    local shock = cut(text, 'output[ailment.."EffectMod"] = ' .. (text == mended and "bridge" or "calcLib.mod"), "\\n")
    assert(loadstring([[local skillModList, cfg, output, enemyDB, globalOutput, skillFlags, env = ...
        local m_min, m_floor, flatAilment = math.min, math.floor, "Poison"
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
