"""FIX2 (U359): damage gained as extra damage in the game's two steps. The bridge's own block, run in a bare LuaJIT state over
Path of Building's own conversion and gain code (cut from its CalcOffence.lua) and a stub list of modifiers: no engine.

The game: KeywordPopups 273 ("Conversion inherent to Skills occurs first, then Conversion from all other sources") and 274
("Damage Gain occurs in the same two step process"); patch 0.2.0 on Detonating Arrow; its stats are named active_skill_... and
non_skill_... for the two."""
from __future__ import annotations

import pytest

OWN, OTHER = "Skill:OwnSkill", "Item:Ring"

STUB = """
local block, pob, given, off = ...
bridge, engineLog = { }, { }
if off == "1" then
    local getenv = os.getenv
    os.getenv = function(name) return name == "POE2_SKILL_GAIN_CONVERSION" and "0" or getenv(name) end
end
assert(loadstring(block, "=gain_block"))()
function wipeTable(t) t = t or { }; for k in pairs(t) do t[k] = nil end; return t end
function round(v) return math.floor(v + 0.5) end
local function newList(mods, parent)
    local l = { parent = parent or false }
    for i, m in ipairs(mods) do l[i] = m end
    function l:Tabulate(t, cfg, ...)
        local out, n = { }, select("#", ...)
        assert(n <= 8, "ModStore:Tabulate reads at most 8 names")
        local at = self
        while at do
            for _, m in ipairs(at) do
                for i = 1, n do
                    if m.type == t and m.name == select(i, ...) then out[#out + 1] = { value = m.value, mod = m } end
                end
            end
            at = at.parent
        end
        return out
    end
    function l:Sum(t, cfg, ...)
        local names, sum = { }, 0
        for i = 1, select("#", ...) do names[#names + 1] = (select(i, ...)) end
        assert(#names <= 8 or select("#", ...) <= 8, "ModStore:Sum reads at most 8 names")
        for _, name in ipairs(names) do
            for _, row in ipairs(self:Tabulate(t, cfg, name)) do sum = sum + row.value end
        end
        return sum
    end
    function l:Flag(cfg, name) return #self:Tabulate("FLAG", cfg, name) > 0 end
    return l
end
local calcs = assert(loadstring(pob, "=pob_offence"))()
local base, mods = { }, { }
for word in given:gmatch("[^;]+") do
    local name, value, source = word:match("^([^=]+)=([^@]+)@?(.*)$")
    if source == "" then
        base[name] = tonumber(value)
    else
        mods[#mods + 1] = { name = name, type = name == "DamageGainIsOnlyCold" and "FLAG" or "BASE", value = tonumber(value),
            source = source, flags = 0, keywordFlags = 0 }
    end
end
local below = newList(mods)  -- (PoB puts the skill's finished list over its first one)
local skill = { skillModList = newList({ }, below), skillCfg = { },
    activeEffect = { grantedEffect = { modSource = "Skill:OwnSkill" } }, base = base }
for _ = 1, 3 do  -- (other wrappers of ours stand over PoB's function)
    local offence = calcs.offence
    calcs.offence = function(...) return offence(...) end
end
bridge.installGainInSteps(calcs)
bridge.installGainInSteps(calcs)
calcs.offence(nil, nil, skill)
local first = calcs.offence(nil, nil, skill)  -- (asked twice: the same)
return first .. ";found=" .. (bridge.gainInStepsFound and 1 or 0)
"""


def _pob() -> str:
    """Path of Building's own conversion and gain, as one small calcs.offence that returns each type's damage."""
    from builder import POB_DIR

    path = POB_DIR / "src/Modules/CalcOffence.lua"
    if not path.exists():
        pytest.skip("no Path of Building source here")
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")

    def cut(start: str, end: str) -> str:
        at = text.index(start)
        return text[at:text.index(end, at)]

    convert = cut("local function processDamageConversion(", "local selfHitHandlers")
    gained = cut("local function calcConvertedDamage(", "-- Calculate min/max damage for the given damage type")
    tables = cut("\t-- Calculate damage conversion percentages\n", "\t-- Configure damage passes")
    sums = cut("\t\tfor _, damageType in ipairs(dmgTypeList) do\n\t\t\tactiveSkill.gainTable[damageType] = {}",
               "\t\t-- Calculate base hit damage")
    return f"""
local m_min, m_max, calcs, tempTable1 = math.min, math.max, {{ }}, {{ }}
local isElemental = {{ Fire = true, Cold = true, Lightning = true }}
local dmgTypeList = {{ "Physical", "Lightning", "Cold", "Fire", "Chaos" }}
{convert}
{gained}
function calcs.offence(env, actor, activeSkill)
    local skillModList, skillCfg, output = activeSkill.skillModList, activeSkill.skillCfg, {{ }}
    for _, t in ipairs(dmgTypeList) do
        output[t .. "MinBase"], output[t .. "MaxBase"] = activeSkill.base[t] or 0, 2 * (activeSkill.base[t] or 0)
    end
{tables}
    do
{sums}
    end
    local out = {{ }}
    for i, t in ipairs(dmgTypeList) do
        local low, high = calcConvertedDamage(activeSkill, output, skillCfg, t)
        local more, most = calcGainedDamage(activeSkill, output, skillCfg, t)
        local mult = activeSkill.conversionTable[t].mult
        low, high = output[t .. "MinBase"] * mult + low + more, output[t .. "MaxBase"] * mult + high + most
        assert(math.abs(high - 2 * low) < 1e-6)
        out[i] = t .. "=" .. string.format("%.4f", low)
    end
    return table.concat(out, ";")
end
return calcs
"""


def _hit(given: dict, off: bool = False) -> dict[str, float]:
    """Each type's damage of a hit; `given`: {type: base} and {(name, source): value}. `off`: Path of Building's own order."""
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    runtime = POB_DIR / "runtime"
    if not runtime.exists():
        pytest.skip("no Path of Building runtime (LuaJIT) here")
    source = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8").replace("\r\n", "\n")
    start = source.index("do  -- (SEEDFIX1, RESEARCH114 Q1; FIX2")
    end = source.index("\nlocal function installDerived()", start)
    words = ";".join(f"{k}={v}" if isinstance(k, str) else f"{k[0]}={v}@{k[1]}" for k, v in given.items())
    lua = LuaState(runtime)
    try:
        text = lua.run(STUB, "fix2_gain", source[start:end], _pob(), words, "1" if off else "0")[0].decode("utf-8")
    finally:
        lua.close()
    got = {k: float(v) for k, v in (x.split("=") for x in text.split(";"))}
    assert got.pop("found") == (0 if off else 1)
    return {k: v for k, v in got.items() if v}


def test_what_a_skill_gains_comes_from_its_damage_before_its_own_conversion():
    """Lunar Assault, 20% quality: 80% of Physical made Cold, 20% of Physical gained as Cold."""
    lunar = {"Physical": 100, ("SkillPhysicalDamageConvertToCold", OWN): 80, ("PhysicalDamageGainAsCold", OWN): 20}
    assert _hit(lunar) == pytest.approx({"Physical": 20, "Cold": 100})
    assert _hit(lunar, off=True) == pytest.approx({"Physical": 20, "Cold": 84})  # (Path of Building: of the fifth that stays)


def test_what_a_skill_gains_is_converted_and_gained_from_by_the_others():
    """Tear Through Reality's "Gains 100% of damage as Fire" with 40% of Fire made Chaos and 20% of all gained as Cold."""
    tear = {"Physical": 100, ("DamageGainAsFire", OWN): 100, ("FireDamageConvertToChaos", OTHER): 40,
            ("DamageGainAsCold", OTHER): 20}
    assert _hit(tear) == pytest.approx({"Physical": 100, "Cold": 40, "Fire": 60, "Chaos": 40})
    assert _hit(tear, off=True) == pytest.approx({"Physical": 100, "Cold": 20, "Fire": 100})  # (Path of Building: all at the end)
    # (a gain alone, nothing converted: the others gain from it too)
    assert _hit({"Physical": 100, ("DamageGainAsFire", OWN): 100, ("DamageGainAsCold", OTHER): 20}
                ) == pytest.approx({"Physical": 100, "Fire": 100, "Cold": 40})


def test_the_gained_damage_converts_once_as_the_base_does():
    """(FIXUP2, AUDIT97 NIT A67-321) One conversion in the second step, never a chain."""
    got = _hit({"Physical": 100, ("DamageGainAsCold", OWN): 50, ("ColdDamageConvertToFire", OTHER): 50,
                ("FireDamageConvertToChaos", OTHER): 100})
    assert got == pytest.approx({"Physical": 100, "Cold": 25, "Fire": 25})


def test_the_others_convert_and_gain_from_the_same_damage():
    """A gain "from Physical" beside a full conversion of Physical finds all of it; a gain "from Fire" doesn't find the
    Physical that the same step makes Fire, but does find what the skill itself made Fire."""
    turned = {"Physical": 100, ("PhysicalDamageConvertToFire", OTHER): 100}
    assert _hit({**turned, ("PhysicalDamageGainAsCold", OTHER): 50}) == pytest.approx({"Fire": 100, "Cold": 50})
    assert _hit({**turned, ("PhysicalDamageGainAsCold", OTHER): 50}, off=True) == pytest.approx({"Fire": 100})
    assert _hit({**turned, ("FireDamageGainAsChaos", OTHER): 50}) == pytest.approx({"Fire": 100})
    own = {"Physical": 100, ("SkillPhysicalDamageConvertToFire", OWN): 100}
    assert _hit({**own, ("FireDamageGainAsChaos", OTHER): 50}) == pytest.approx({"Fire": 100, "Chaos": 50})
    assert _hit({**own, ("ElementalDamageGainAsChaos", OTHER): 50}) == pytest.approx({"Fire": 100, "Chaos": 50})


def test_a_supports_gain_is_another_sources():
    """Its stats are named non_skill_..., as an item's are: from the damage after the skill's own step, not converted."""
    got = _hit({"Physical": 100, ("SkillPhysicalDamageConvertToFire", OWN): 100, ("DamageGainAsFire", "Skill:Support"): 30,
                ("FireDamageConvertToChaos", OTHER): 100})
    assert got == pytest.approx({"Fire": 30, "Chaos": 100})


def test_a_gain_from_all_damage_is_the_same_in_either_order():
    plain = {"Lightning": 100, ("LightningDamageConvertToFire", OTHER): 50, ("DamageGainAsCold", OTHER): 25}
    assert _hit(plain) == pytest.approx({"Lightning": 50, "Fire": 50, "Cold": 25}) == _hit(plain, off=True)
    bare = {"Lightning": 100, "Physical": 40, ("PhysicalDamageGainAsCold", OTHER): 25}  # (nothing to order)
    assert _hit(bare) == _hit(bare, off=True) == pytest.approx({"Physical": 40, "Lightning": 100, "Cold": 10})


def test_only_cold_gains_go_to_cold_in_both_steps():
    got = _hit({"Physical": 100, ("DamageGainAsFire", OWN): 50, ("DamageGainAsLightning", OTHER): 10,
                ("DamageGainIsOnlyCold", OTHER): 1})
    assert got == pytest.approx({"Physical": 100, "Cold": 50 + 10 + 5})
