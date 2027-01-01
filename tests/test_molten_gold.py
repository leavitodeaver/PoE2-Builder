"""(OLD1, U482) Goldshaper's Molten Gold: a share of each Physical, Cold and Lightning Hit is taken as Fire. Pure."""
import pytest

from builder.search import mechr1
from builder.search.models import Skill

LINE = "Inflicts Molten Gold on Hit if you have Heavy Stunned a target in the past 10 seconds"


def test_molten_gold_stands_18_s_from_each_heavy_stun():
    sunder = Skill("Sunder", 1, attack=True)
    mods, notes = mechr1.molten_gold_mods([LINE], sunder, (0.02, "one in 50 s"))
    assert mods[0]["name"] == "LedgerHitTakenAsFire" and mods[0]["value"] == pytest.approx(50 * 0.36)  # (10 s to put it on, 8 s of it)
    assert "36% of the fight" in notes[0]["value"]
    assert mechr1.molten_gold_mods([LINE], sunder, (1.0, "often"))[0][0]["value"] == pytest.approx(50)


def test_no_heavy_stun_or_no_attack_puts_none_on():
    none, why = mechr1.molten_gold_mods([LINE], Skill("Sunder", 1, attack=True), (0.0, "no Stun buildup"))
    assert none == [] and "no Heavy Stun of the boss" in why[0]["basis"]
    spell, why = mechr1.molten_gold_mods([LINE], Skill("Spark", 1), (0.5, "x"))
    assert spell == [] and "isn't an Attack" in why[0]["basis"]
    assert mechr1.molten_gold_mods(["+300 to Armour"], Skill("Sunder", 1, attack=True), (0.5, "x")) == ([], [])


TAKEN = """
local function newList(rows, flags, more)
    return { Sum = function(_, kind, cfg, ...) local n = 0 for _, name in ipairs({ ... }) do n = n + ((rows or { })[kind .. " " .. name] or 0) end return n end,
        Flag = function(_, cfg, name) return (flags or { })[name] or false end,
        More = function(_, cfg, ...) local n = 1 for _, name in ipairs({ ... }) do n = n * ((more or { })[name] or 1) end return n end }
end
local function let(kind, share, pen, boss, resist, eff, flags)
    return string.format("%.4f", bridge.takenAsFire(eff, kind, newList({ ["BASE LedgerHitTakenAsFire"] = share, ["BASE FirePenetration"] = pen }, flags),
        newList(boss), { }, { projectile = true, attack = true }, function(what, cfg) return what == "Fire" and type(cfg) == "table" and resist or 99 end,
        function(cfg, what) return type(cfg) == "table" and what == "Fire" end))
end
return let("Physical", 50, 0, { }, 50, 0.7), let("Physical", 50, 40, { }, 50, 0.7), let("Physical", 0, 0, { }, 50, 0.7), let("Fire", 50, 0, { }, 50, 0.7),
    let("Chaos", 50, 0, { }, 50, 0.7), let("Cold", 100, 0, { ["INC FireDamageTaken"] = 20 }, -10, 0.5), let("Physical", 100, 80, { }, 50, 0.7),
    let("Physical", 100, 40, { }, 50, 0.7, { CannotElePenIgnore = true })
"""


def test_the_part_taken_as_fire_meets_his_fire_resistance():
    from tests.test_fix3_offence import _run

    assert _run(TAKEN).split(";") == [
        "0.6000",  # half by his Armour (0.7), half by 50% Fire Resistance
        "0.8000",  # 40% Fire penetration: 0.9 for that half
        "0.7000", "0.7000", "0.7000",  # none on him; Fire and Chaos stay what they are
        "1.3200",  # all of it, at -10% and 20% more Fire damage taken
        "1.0000",  # penetration stops at 0
        "0.5000"]  # (a skill that can't penetrate)


def test_path_of_buildings_module_asks_for_it_once():
    from tests.test_fix3_offence import _run

    # (its two readers of a resistance take their arguments the other way round: takenAsFire asks each as it is written)
    assert _run('return tostring(source:find("function calcResistForType(damageType, cfg)", 1, true) ~= nil), '
                'tostring(source:find("useThisResist = function(cfg, damageType)", 1, true) ~= nil)') == "true;true"
    before, after = _run('return tostring(source:find("bridge.takenAsFire", 1, true)), (select(2, mended:gsub("bridge%.takenAsFire", "")))').split(";")
    assert before == "nil" and after == "1"
