"""FIX3 on real PoB (the newest 1.0 overlay): each mend of tests/test_fix3_offence.py, asked of Path of Building itself."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27643583"
MACE = "Rarity: Rare\nProbe Mace\nSlim Mace\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"
SPEAR = "Rarity: Rare\nProbe Spear\nHardwood Spear\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"
SWORD = "Rarity: Rare\nProbe Sword\nCorroded Longsword\nImplicits: 0\nAdds 40 to 80 Physical Damage\n"


@pytest.fixture(scope="module")
def engine():
    if not (OVERLAY / "stubs.tsv").exists():
        pytest.skip("no 1.0 PoB data overlay 27643583")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_TREE")}
    os.environ.pop("POE2_RULES", None)
    os.environ.update({"POE2_TREE": "1.0", "POE2_POB_DATA": "1.0", "POE2_POB_DATA_DIR": str(OVERLAY)})
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        made = PobEngine()
        try:
            yield made
        finally:
            made.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def fresh(engine, weapon, *gems, lines=()):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    if weapon:
        engine.call("equip", slot="Weapon 1", raw=weapon)
    wear(engine, *lines)
    engine.call("addSkillGroup", text="\n".join(gems), main=True)


def wear(engine, *lines):
    engine.call("equip", slot="Ring 1", raw="Rarity: Rare\nProbe Ring\nIron Ring\nImplicits: 0\n" + "\n".join(lines) + "\n")


def told(engine, *fields):
    return engine.call("stats", fields=list(fields))


def lua(engine, code: str) -> str:
    got = engine.lua.run(code, "fix3_pob")
    said = got[0] if isinstance(got, (list, tuple)) else got
    return said.decode("utf-8") if isinstance(said, bytes) else str(said)


def test_every_mend_is_in(engine):
    assert lua(engine, """return #bridge.offenceMends .. " " .. #bridge.OFFENCE_MENDS .. " " .. #bridge.performMends .. " " .. #bridge.PERFORM_MENDS""").split() \
        == lua(engine, """return #bridge.OFFENCE_MENDS .. " " .. #bridge.OFFENCE_MENDS .. " " .. #bridge.PERFORM_MENDS .. " " .. #bridge.PERFORM_MENDS""").split()


def test_inspiring_ally_leaves_your_skill_its_own_types(engine):
    """(U369) 40 % for Companions reaches your Slam; the Slam is no skill that creates a Companion."""
    fresh(engine, MACE, "Rolling Slam 20/0 1")
    plain = told(engine, "TotalDPS")["TotalDPS"]
    wear(engine, "Increases and Reductions to Companion Damage also apply to you", "Companions deal 40% increased Damage")
    lent = told(engine, "TotalDPS")["TotalDPS"]
    marked = lua(engine, """local main = build.calcsTab.mainEnv.player.mainSkill
        return tostring(main.skillTypes[SkillType.CreatesCompanion] or main.skillCfg.skillTypes[SkillType.CreatesCompanion] or false)""")
    print("FIX3 companion", plain, lent, marked, flush=True)
    assert plain > 0 and lent / plain == pytest.approx(1.4, abs=0.02) and marked == "false"


@pytest.mark.parametrize("line", [
    "Your Skills treat Electrocuted targets as though also Frozen", "Critical Hits have Culling Strike", "Physical Spell Hits inflict Bleeding",
    "35% increased Hazard Critical Hit Damage Bonus", "The final bolt of Crossbow Attacks inflicts Bleeding on Hit", "You are Unaffected by Ignite",
    "100% of damage with Werewolf and Ice Fragment Skills Converted to Lightning Damage"])
def test_a_text_that_nothing_read_is_read(engine, line):
    """(U363)"""
    assert lua(engine, f"""local list, extra = modLib.parseMod([[{line}]]) return (list and #list or 0) .. " " .. tostring(extra)""").split()[1] == "nil"


def test_an_ignite_you_are_unaffected_by_has_no_effect(engine):
    """(U363) Path of Building's own field for it."""
    fresh(engine, MACE, "Rolling Slam 20/0 1")
    assert told(engine, "SelfIgniteEffect")["SelfIgniteEffect"] == 100
    wear(engine, "You are Unaffected by Ignite")
    assert told(engine, "SelfIgniteEffect")["SelfIgniteEffect"] == 0


def test_a_line_for_critical_hits_counts_for_their_share(engine):
    """(U364) 80 % more Shock from Critical Hits alone, for the share of the Shocks that they inflict. (An Attack's Critical Hit must pass the
    boss's Evasion a second time, so +100 % makes 80 % of the hits critical here.)"""
    fresh(engine, MACE, "Rolling Slam 20/0 1", lines=("Adds 200 to 400 Lightning Damage to Attacks",))
    fields = [f"MainHand.{f}" for f in ("ShockEffectMod", "CritChance", "ShockChanceOnHit", "ShockChanceOnCrit")]
    before = told(engine, *fields)
    wear(engine, "Adds 200 to 400 Lightning Damage to Attacks", "80% increased Magnitude of Shock you inflict with Critical Hits")
    few = told(engine, *fields)
    wear(engine, "Adds 200 to 400 Lightning Damage to Attacks", "80% increased Magnitude of Shock you inflict with Critical Hits",
         "+100% to Critical Hit Chance")
    many = told(engine, *fields)
    print("FIX3 critical", before, few, many, flush=True)

    def right(got):
        _, crit, on_hit, on_crit = (got[f] for f in fields)
        plain, critical = on_hit * (100 - crit), on_crit * crit
        return (plain + 1.8 * critical) / (plain + critical)

    assert before[fields[0]] == pytest.approx(1.0) and few["MainHand.CritChance"] < 10 and many["MainHand.CritChance"] > 60
    assert few[fields[0]] == pytest.approx(right(few), abs=0.001) and many[fields[0]] == pytest.approx(right(many), abs=0.001)
    assert few[fields[0]] < 1.2 and many[fields[0]] > 1.5


def test_worldcutter_takes_its_own_time(engine):
    """(U365) 2.67 s a use with a sword of any speed, before Attack Speed; Attack Speed still counts."""
    fresh(engine, SWORD, "Worldcutter 20/0 1")
    one = told(engine, "Speed")["Speed"]
    wear(engine, "50% increased Attack Speed")
    fast = told(engine, "Speed")["Speed"]
    print("FIX3 worldcutter", one, fast, flush=True)
    assert one == pytest.approx(1000 / 2666, rel=0.02) and fast / one == pytest.approx(1.5, rel=0.02)


def test_charged_staffs_buff_takes_no_impale_out(engine):
    """(U366) a Buff in the game, an attack in Path of Building's export; an Attack still does."""
    fresh(engine, "Rarity: Rare\nProbe Staff\nWrapped Quarterstaff\nImplicits: 0\nAdds 40 to 80 Physical Damage\n", "Charged Staff 20/0 1")
    assert told(engine, "LedgerImpaleExtract")["LedgerImpaleExtract"] == 0
    fresh(engine, MACE, "Rolling Slam 20/0 1")
    assert told(engine, "LedgerImpaleExtract")["LedgerImpaleExtract"] == 1


def test_an_increase_of_all_damage_counts_once_for_brambleslam(engine):
    """(U360) "Increases and reductions to Thorns Damage apply to Hit Damage with this skill"."""
    fresh(engine, MACE, "Earthquake 20/0 1", "Brambleslam 1/0 1")
    group = next(g for g in engine.call("groups")["groups"] if "Brambles" in str(g["skills"]))  # (the first is the weapon's own attack)
    skills, index = [s["name"] for s in group["skills"]], group["index"]
    at = next(i for i, name in enumerate(skills, 1) if "Brambles" in name)
    engine.call("setGroup", index=index, main=True, mainActiveSkill=at)
    hit = lambda: (lambda got: got.get("AverageHit") or got.get("MainHand.AverageHit"))(told(engine, "AverageHit", "MainHand.AverageHit"))
    plain = hit()
    wear(engine, "100% increased Damage")
    all_damage = hit()
    wear(engine, "100% increased Thorns Damage")
    thorns = hit()
    print("FIX3 thorns", skills, plain, all_damage, thorns, flush=True)
    assert plain > 0 and all_damage / plain == pytest.approx(2, abs=0.03) and thorns / plain == pytest.approx(2, abs=0.03)


def test_exsanguinate_has_one_part(engine):
    """(U367) and a build that was set to the second one is scored on the first."""
    fresh(engine, None, "Exsanguinate 20/0 1")
    group = engine.call("groups")["groups"][0]
    assert [s.get("statSets") for s in group["skills"]] == [["Tendrils"]] or not group["skills"][0].get("statSets")
    first = told(engine, "TotalDPS")["TotalDPS"]
    engine.call("setGroup", index=group["index"], main=True, mainActiveSkill=1, statSet=2)
    assert first > 0 and told(engine, "TotalDPS")["TotalDPS"] == pytest.approx(first)


def test_a_mark_is_no_curse(engine):
    """(U368) "Targets Cursed by you have at least 15% of Life Reserved" needs a Curse."""
    seen = []
    for gem in ("Sniper's Mark", "Despair"):
        fresh(engine, MACE, "Rolling Slam 20/0 1", lines=("Targets Cursed by you have at least 15% of Life Reserved",))
        engine.call("addSkillGroup", text=f"{gem} 20/0 1", main=False)
        seen.append(told(engine, "ReservationDpsMultiplier")["ReservationDpsMultiplier"])
    assert seen[0] == pytest.approx(1) and seen[1] == pytest.approx(1 / 0.85, abs=0.001), seen


def test_each_hands_rolls_are_its_own(engine):
    """(U372) two weapons alike have one Critical Damage Bonus: the off hand's no longer holds the main hand's rolls as well."""
    for line in ("Inevitable Critical Hits", "Bifurcates Critical Hits"):
        fresh(engine, MACE, "Rolling Slam 20/0 1", lines=(line, "20% increased Critical Hit Chance"))
        engine.call("equip", slot="Weapon 2", raw=MACE)
        got = told(engine, "MainHand.CritMultiplier", "OffHand.CritMultiplier")
        print("FIX3 hands", line, got, flush=True)
        assert got["OffHand.CritMultiplier"] > 1
        assert got["MainHand.CritMultiplier"] == pytest.approx(got["OffHand.CritMultiplier"])


def test_converted_damage_arrives_whole(engine):
    """(U373) what the skill leaves of each kind and 75 % of all of it: the parts of Physical add up to all of it, Fire at 75 % of the whole at least."""
    fresh(engine, SPEAR, "Shattering Spite 20/0 1", lines=("75% of Damage Converted to Fire Damage",))
    parts = lua(engine, """local row, out = build.calcsTab.mainEnv.player.mainSkill.conversionTable.Physical, { }
        for _, kind in ipairs({ "Fire", "Lightning", "Cold", "Chaos", "mult" }) do out[#out + 1] = tostring(row[kind] or 0) end return table.concat(out, " ")""").split()
    print("FIX3 conversion", parts, flush=True)
    fire, *others = (float(v) for v in parts)
    assert fire + sum(others) == pytest.approx(1, abs=0.011) and fire >= 0.75


def test_a_command_counts_the_kinds_of_persistent_minions(engine):
    """(U374) two kinds: 20 % more of what the Command does alone; the minion's other skills gain nothing."""
    ids = None
    found = []
    for lines in ((), ("Minions deal 10% increased Damage with Command Skills for each different type of Persistent Minion in your Presence",)):
        fresh(engine, None, "Skeletal Sniper 20/0 1", lines=lines)
        engine.call("addSkillGroup", text="Skeletal Warrior 20/0 1", main=False)
        ids = ids or lua(engine, "return table.concat(build.calcsTab.mainEnv.minion.minionData.skillList, ' ')").split()
        index = next(g["index"] for g in engine.call("groups")["groups"] if "Sniper" in str(g))
        found.append({i: engine.call("minionSkillHit", index=index, skill=i).get("AverageDamage") or 0 for i in ids})
    ratios = {i: found[1][i] / found[0][i] for i in ids if found[0][i]}
    print("FIX3 kinds", ratios, found, flush=True)
    best = max(ratios, key=ratios.get)  # (its Hits are counted in whole points: one point more or less of a small one)
    assert ratios[best] == pytest.approx(1.2, abs=1.1 / found[0][best]) and min(ratios.values()) == pytest.approx(1)


def test_broken_armour_is_one_state_of_the_boss(engine):
    """(U375, U376) Fully Broken Armour: 20 % more Physical damage taken by Path of Building's rule, once; broken below 0 also for a minion's hit."""
    taken = """local boss, sum = build.calcsTab.mainEnv.enemyDB, 0
        for _, row in ipairs(boss:Tabulate("INC", { flags = ModFlag.Hit }, "PhysicalDamageTaken")) do if row.mod.source == "Fully Broken Armour" then sum = sum + row.value end end
        return tostring(sum)"""
    hits = []
    for lines in ((), ("You can Break Enemy Armour to below 0",)):
        fresh(engine, None, "Skeletal Warrior 20/0 1", lines=lines)
        engine.call("setConfig", vars={"enemyArmour": 5000, "conditionEnemyArmourBroken": True})
        hits.append(told(engine, "Minion.PhysicalHitAverage", "Minion.MainHand.PhysicalHitAverage"))
        assert lua(engine, taken) == "20"
    print("FIX3 armour", hits, flush=True)
    plain, below = (h.get("Minion.PhysicalHitAverage") or h.get("Minion.MainHand.PhysicalHitAverage") for h in hits)
    assert below > plain * 1.02


def test_what_the_data_says_of_traps_runes_and_fixed_times(engine):
    """(U377, U380) as the bridge leaves Path of Building's data. (U378) Black Powder Blitz's own 0.7 s."""
    said = lua(engine, """local function cools(gem)
            for _, g in pairs(data.gems) do
                if g.name == gem then
                    for _, e in ipairs(g.additionalGrantedEffects) do if e.id == "EngulfedInDarknessPlayer" then return tostring(e.levels[20].cooldown) end end
                end
            end
        end
        return table.concat({ cools("Null Trap"), cools("Blade of Night"), cools("Duplicity"), tostring(data.skills.FireRuneFireDjinn.levels[2].critChance) }, " ")""").split()
    assert said == ["5", "nil", "nil", "7"], said
    fresh(engine, MACE, "Black Powder Blitz 20/0 1")
    got = told(engine, "CastRate", "Time", "Speed")
    print("FIX3 fixed", got, flush=True)
    assert got["CastRate"] == pytest.approx(1 / 0.7, rel=0.01)


def test_a_skills_own_counting_lines_are_told(engine):
    """(U379) "5% more ... per Raven" stands in the skill's own list."""
    fresh(engine, None, "Spiralling Conspiracy 20/0 1")
    got = engine.call("multiplierLines", vars=["MistRavenCount"])
    print("FIX3 counts", got, flush=True)
    assert {(line["name"], line["value"]) for line in got["lines"] if line.get("skill")} >= {("Damage", 5), ("AreaOfEffect", 5)}


def test_wayfarer_counts_every_waypoint_at_level_90(engine):
    """(U310) The Wanderer's keystone: 103 waypoints, so +103 % to each Elemental Resistance."""
    fresh(engine, MACE, "Rolling Slam 20/0 1")
    fields = ("FireResistTotal", "ColdResistTotal", "LightningResistTotal", "Armour", "Evasion")
    before = told(engine, *fields)
    wear(engine, "Wayfarer")
    after = told(engine, *fields)
    print("FIX3 wayfarer", before, after, flush=True)
    assert all(after[f] - before[f] == pytest.approx(103) for f in fields[:3]) and after["Armour"] > before["Armour"]


def test_a_skill_that_cannot_inflict_an_ailment_inflicts_none(engine):
    """(U260) Elemental Focus on a skill whose every damage type could Chill and Shock."""
    lines = ("Adds 200 to 400 Lightning Damage to Attacks", "All Damage from Hits Contributes to Shock Chance",
             "All Damage from Hits Contributes to Chill Magnitude")
    fields = ("MainHand.ShockChanceOnHit", "ChillHitDamage", "TotalDPS")
    fresh(engine, MACE, "Rolling Slam 20/0 1", lines=lines)
    free = told(engine, *fields)
    fresh(engine, MACE, "Rolling Slam 20/0 1", "Elemental Focus 1/0 1", lines=lines)
    held = told(engine, *fields)
    print("FIX3 cannot", free, held, flush=True)
    assert free[fields[0]] > 0 and free[fields[1]] > 0 and free[fields[2]] > 0 and held[fields[2]] > 0
    assert not held[fields[0]] and not held[fields[1]]


def test_the_two_storm_lines_count_at_their_share(engine):
    """(U370) the ledger's stand-ins: Skill Speed while you stand in your own Storm, the boss's Elemental Resistances while he does."""
    from builder.search import models

    def dps(line, var, share, field):
        fresh(engine, None, "Spark 20/0 1", lines=(line,))
        engine.call("setAssumptions", mods=[models.raw_mod(f"Multiplier:LedgerShare{var}", "BASE", share)], fields=[])
        return told(engine, field)[field]

    speed = [dps("LedgerShare:OwnStorm 10% increased Skill Speed", "OwnStorm", s, "Speed") for s in (0, 50, 100)]
    hurt = [dps("LedgerShare:BossInOwnStorm Nearby Enemies have -20% to all Elemental Resistances", "BossInOwnStorm", s, "TotalDPS")
            for s in (0, 50, 100)]
    plain = dps("Nearby Enemies have -20% to all Elemental Resistances", "BossInOwnStorm", 0, "TotalDPS")
    engine.call("setAssumptions", mods=[], fields=[])
    print("FIX3 storm", speed, hurt, plain, flush=True)
    assert speed[1] / speed[0] == pytest.approx(1.05, abs=0.005) and speed[2] / speed[0] == pytest.approx(1.10, abs=0.005)
    assert hurt[0] < hurt[1] < hurt[2] and hurt[2] == pytest.approx(plain, rel=0.001)


def test_rage_regenerated_is_a_share_of_the_maximum(engine):
    """(U431) Furious Wellspring's line gives the same at any Rage held."""
    def income(held):
        fresh(engine, MACE, "Boneshatter 20/0 1", lines=("Regenerate 6% of your maximum Rage per second", "Skills have +5 to Rage cost"))
        engine.call("setConfig", vars={"multiplierRage": held})
        return told(engine, "RageRegenRecovery", "MaximumRage", "Rage")

    some, none = income(30), income(1)
    print("FIX3 rage", some, none, flush=True)
    assert some["Rage"] > none["Rage"] and none["RageRegenRecovery"] == pytest.approx(some["RageRegenRecovery"], abs=0.051)
    assert some["RageRegenRecovery"] == pytest.approx(some["MaximumRage"] * 0.06, abs=0.051)


def test_what_low_mana_would_change_is_told(engine):
    """(U286) the cost, the regeneration and Mind over Matter's share with Low Mana flipped (bridge.regenFlips)."""
    fresh(engine, None, "Spark 20/0 1", lines=("25% increased Mana Cost Efficiency while on Low Mana",
                                              "50% increased Mana Regeneration Rate while on Low Mana"))
    got = engine.call("regenFlips", vars=["LowMana"])
    print("FIX3 flips", got, flush=True)
    assert got["state"]["LowMana"] is False and got["cost"]["LowMana"] == pytest.approx(0.8, abs=0.001)
    assert got["flips"]["Mana"]["LowMana"] > 0 and got["mom"]["LowMana"] == 0


def test_a_monsters_skill_is_what_the_games_table_says(engine):
    """(U366) the Spearfisher's Spear Throw is a Spell with its own damage, a Parasite's leaps hit nothing, the Vaal Skeletal Archer's
    Burning Arrow is an Attack."""
    ids = {"Spearfisher": "MPSSpearfisherSpearThrow", "Kreth Parasite": "DTTParasiteSwarmLeap", "Vaal Skeletal Archer": "MPSBoneRabbleBurningArrow"}
    fresh(engine, None, "Summon Spectre 20/0 1")
    rows = {}
    for name, skill in ids.items():
        mid = lua(engine, f"""for id, m in pairs(data.minions) do if m.name == [[{name}]] and type(id) == "string" and id:match("^Metadata") then
            for _, s in ipairs(m.skillList) do if s == [[{skill}]] then return id end end end end return "none" """)
        got = engine.call("monsterRates", index=1, ids=[mid], skills=True)["rates"][0]["skills"]  # (those it can use, by name)
        rows[name] = {row["name"]: float(row.get("TotalDPS") or 0) for row in got}
        print("FIX3 monster", name, mid, rows[name], flush=True)
    leaps = [dps for name, dps in rows["Kreth Parasite"].items() if "Leap" in name]
    assert rows["Spearfisher"]["Spear Throw"] > 0 and rows["Vaal Skeletal Archer"]["Burning Arrow"] > 0
    assert leaps and not any(leaps) and rows["Kreth Parasite"]["Basic Attack"] > 0
    flags = lua(engine, """local f = data.skills.MPSSpearfisherSpearThrow.statSets[1].baseFlags return tostring(f.attack) .. " " .. tostring(f.spell)""")
    assert flags == "nil true"


def test_a_hidden_half_as_the_main_skill_goes_at_the_rate_it_is_given(engine):
    """(U407 to U411: follow_ups.at_rate, at_share) Path of Building uses the rate as its own speed, and the Ignites of its Hits follow it;
    at a rate of 0 nothing is left."""
    from builder.search import follow_ups

    fresh(engine, MACE, "Arcane Parry 20/0 1", lines=("Adds 200 to 400 Fire Damage to Attacks",))
    engine.call("equip", slot="Weapon 2", raw="Rarity: Rare\nProbe Buckler\nIron Buckler\nImplicits: 0\n")  # (a Shield Skill)
    group = next(g for g in engine.call("groups")["groups"] if "Arcane Wave" in str(g["skills"]))
    at = next(i for i, s in enumerate(group["skills"], 1) if s["name"] == "Arcane Wave")
    engine.call("setGroup", index=group["index"], main=True, mainActiveSkill=at)
    fields = ("Speed", "TotalDPS", "WithIgniteDPS", "CombinedDPS")

    def under(mods):
        engine.call("setAssumptions", mods=mods, fields=[])
        return told(engine, *fields)

    plain = under([])
    some = under(follow_ups.at_rate("Arcane Wave", 0.2, group["index"]))
    none = under(follow_ups.at_rate("Arcane Wave", 0.0, group["index"]))
    half = under(follow_ups.at_share("Arcane Wave", 0.5, group["index"]))
    under([])
    print("FIX3 half", group["skills"], plain, some, none, half, flush=True)
    assert plain.get("TotalDPS", 0) > 0 and some["Speed"] == pytest.approx(0.2, abs=0.001)
    assert some["TotalDPS"] / plain["TotalDPS"] == pytest.approx(0.2 / plain["Speed"], rel=0.01)
    assert (none["CombinedDPS"] or 0) < 0.001 * plain["CombinedDPS"]
    assert half["TotalDPS"] == pytest.approx(plain["TotalDPS"] / 2, rel=0.01)


def test_a_totem_attacks_on_in_the_time_that_you_lose(engine):
    """U434: 30% of the fight lost to rolls and stuns is off your own skill, not off the Totem's."""
    from builder.search import models

    fresh(engine, MACE, "Boneshatter 20/0 1")
    engine.call("addSkillGroup", text="Shockwave Totem 20/0 1")

    def speeds(*lines):
        engine.call("setAssumptions", mods=list(lines), fields=[])
        out = {}
        for group in engine.call("groups")["groups"]:
            for i, skill in enumerate(group["skills"], 1):
                row = engine.call("useRates", indices=[group["index"]], actives=[i])["rates"][0]
                out[group["index"], i, skill["name"]] = row.get("speed") or 0
        return out

    plain = speeds()
    before = speeds(models.your_time(0.3, "RedFlashMoves"))
    after = speeds(models.your_time(0.3, "RedFlashMoves", True))
    print("U434", plain, before, after)
    mine = next(k for k in plain if k[2] == "Boneshatter")
    totem = [k for k in plain if k[2].startswith("Shockwave") and plain[k] > 0]  # (the Totem and its Slam, not your plain Mace Strike)
    assert totem and before[mine] == pytest.approx(0.7 * plain[mine]) == pytest.approx(after[mine])
    assert any(before[k] == pytest.approx(0.7 * plain[k], rel=0.02) for k in totem)
    assert all(after[k] == pytest.approx(plain[k]) for k in totem)


def test_the_demon_magus_has_energy_shield(engine):
    """U391: EnergyShieldFromLife 50 in the game's table: half of his Life."""
    fresh(engine, None, "Demon Magus 20/0 1", "Fireball 5/0 1")
    got = told(engine, "Minion.Life", "Minion.EnergyShield")
    print("U391", got)
    assert got["Minion.EnergyShield"] > 0.3 * got["Minion.Life"] > 0


def test_a_shields_own_hit_chills(engine, monkeypatch):
    """U392: Magma Spray strikes with the off hand alone; Cold damage added to Attacks can Chill."""
    fresh(engine, MACE, "Magma Barrier 20/0 1", lines=["Adds 40 to 60 Cold Damage to Attacks"])
    engine.call("equip", slot="Weapon 2", raw="Rarity: Rare\nProbe Shield\nSplintered Tower Shield\nImplicits: 0\n")
    group = next(g for g in engine.call("groups")["groups"] if any(s["name"] == "Magma Spray" for s in g["skills"]))
    engine.call("setGroup", index=group["index"], main=True, mainActiveSkill=[s["name"] for s in group["skills"]].index("Magma Spray") + 1)
    got = told(engine, "ChillHitDamage", "OffHand.ColdHitAverage", "MainHand.ColdHitAverage")
    monkeypatch.setenv("POE2_OFFHAND_CHILL", "0")
    engine.call("setAssumptions", mods=[], fields=[])
    before = told(engine, "ChillHitDamage")
    print("U392", got, before)
    assert got["ChillHitDamage"] == pytest.approx(got["OffHand.ColdHitAverage"]) and got["ChillHitDamage"] > 0
    assert not before.get("ChillHitDamage")


def test_a_two_handed_swords_parry_rises_with_your_levels(engine):
    """U393: 50 % of the weapon's damage at level 1, 76 % at level 6."""
    fresh(engine, "Rarity: Rare\nProbe Blade\nFlourished Longsword\nImplicits: 1\nGrants Skill: Parry\n", "Boneshatter 20/0 1")
    group = next(g for g in engine.call("groups")["groups"] if any(s["name"] == "Parry" for s in g["skills"]))
    engine.call("setGroup", index=group["index"], main=True)
    low = told(engine, "MainHand.PhysicalHitAverage")["MainHand.PhysicalHitAverage"]
    wear(engine, "+5 to Level of all Melee Skills")
    high = told(engine, "MainHand.PhysicalHitAverage")["MainHand.PhysicalHitAverage"]
    row = [r for r in engine.call("activeSkills")["skills"] if r.get("skillId") == "ParrySwordTwoHandPlayer"]
    print("U393", low, high, row)
    assert high / low == pytest.approx(0.76 / 0.5, rel=0.01)


def test_a_skill_that_passes_its_cooldown_poisons_as_often_as_it_hits(engine):
    """U395: the Poisons that stand go by the hits' own rate once the cooldown doesn't hold the skill back."""
    from builder.search import models

    fresh(engine, SWORD, "Perfect Draw 20/0 1", lines=["Attacks have 100% chance to Poison on Hit"])
    fields = ("PoisonStackPotential", "PoisonDuration", "Speed", "HitSpeed", "Cooldown", "PoisonChance", "HitChance")
    held = told(engine, *fields)
    engine.call("setAssumptions", mods=[models.raw_mod("CooldownDoesNotLimitSkillSpeed", "FLAG", 1, "Perfect Draw")], fields=[])
    free = told(engine, *fields)
    engine.call("setAssumptions", mods=[], fields=[])
    print("U395", held, free)
    rate = lambda got: got.get("HitSpeed") or got["Speed"]
    assert rate(free) > 2 * rate(held) > 0
    assert free["PoisonStackPotential"] / held["PoisonStackPotential"] == pytest.approx(rate(free) / rate(held), rel=0.05)


def test_herbalism_fills_a_flask_that_stays_on(engine):
    """U396: 30 % more from the flask itself, with nothing else that raises it."""
    def filled(*gems):
        fresh(engine, MACE, *gems, lines=["Life Flask Effects are not removed when Unreserved Life is Filled"])
        engine.call("equip", slot="Flask 1", raw="Rarity: Normal\nUltimate Life Flask", active=True, fields=[])
        return told(engine, "LifeRecovery")["LifeRecovery"]

    plain, more = filled("Berserk 20/0 1"), filled("Berserk 20/0 1", "Herbalism I 1/0 1")
    engine.call("equip", slot="Flask 1", raw=None, active=False, fields=[])
    print("U396", plain, more)
    assert plain > 0 and more == pytest.approx(1.3 * plain, rel=0.01)


def test_the_greatest_need_of_an_attribute_stays(engine):
    """U397: the helmet's 115 Intelligence, not the gem's smaller need, though the gem asks more than your highest Attribute."""
    line = "Attribute Requirements of Gems can be satisfied by your highest Attribute"
    fresh(engine, None, "Fireball 10/0 1", lines=[line])
    gem = told(engine, "ReqInt")["ReqInt"]
    engine.call("equip", slot="Helmet", raw="Rarity: Rare\nProbe Tiara\nRuneforged Ancestral Tiara\nImplicits: 0\n")
    both = told(engine, "ReqInt", "Str", "Dex", "Int")
    print("U397", gem, both)
    assert 0 < gem < 115 and both["ReqInt"] == 115


def test_a_what_if_follows_a_steep_slope_to_double_and_no_further(engine):
    """U256: bridge.ownMoved, the engine's own sum: x ^ power near by, in plain proportion past a half and past double."""
    moved = lambda x, power, far=None: engine.call("ownMoved", x=x, power=power, **({"far": far} if far else {}))["moved"]
    got = [moved(3, 5), moved(3, 5, 2), moved(1.5, 5, 2), moved(3, 1, 2), moved(3, -2, 2), moved(0.25, 2, 2), moved(0, 2, 2)]
    print("U256", got)
    assert got == pytest.approx([243, 32 * 1.5, 1.5 ** 5, 3, 0.25 / 1.5, 0.25 * 0.5, 0])


def test_your_general_skill_effect_duration_is_told(engine):
    """U703: what a Shade's six seconds grow with; a line for one kind of skill isn't in it."""
    fresh(engine, MACE, "Boneshatter 20/0 1")
    assert engine.call("playerDuration") == {"found": True, "inc": 0, "more": 1}
    wear(engine, "20% increased Skill Effect Duration", "Marks have 30% increased Skill Effect Duration")
    told(engine, "Speed")
    got = engine.call("playerDuration")
    print("U703", got)
    assert got["inc"] == 20 and got["more"] == 1


def test_a_warcry_that_leaves_its_cooldown_alone_says_so(engine):
    """U443: Warbringer's line on Lunar Blessing, a Warcry of 22 s."""
    def blessing():
        return next(s for s in engine.call("activeSkills")["skills"] if s["name"] == "Lunar Blessing")

    fresh(engine, "Rarity: Rare\nProbe Talisman\nChangeling Talisman\nImplicits: 0\n", "Lunar Blessing 20/0 1")  # (without one it is off)
    plain = blessing()
    wear(engine, "Ignore Warcry Cooldowns")
    told(engine, "Speed")
    free = blessing()
    print("U443", {k: (plain.get(k), free.get(k)) for k in ("cooldown", "computedCooldown", "cooldownRecovery", "noCooldown")})
    assert plain["cooldown"] == 22 and not plain.get("noCooldown") and free.get("noCooldown") is True


def test_embrace_the_night_gives_its_nightguard(engine):
    """U616: 100 + 10 a level while the keystone is taken, and no Spirit; models.night_pool reads it."""
    fresh(engine, MACE, "Boneshatter 20/0 1")
    none = told(engine, "Nightguard", "Spirit", "FireTotalHitPool")
    node = int(lua(engine, """for id, node in pairs(build.spec.tree.nodes) do
        if node.dn == "Embrace the Night" then return tostring(id) end end return "0" """))
    engine.call("allocate", add=[node])
    held = told(engine, "Nightguard", "Spirit", "FireTotalHitPool")
    print("U616", node, none, held)
    assert node and not none["Nightguard"] and held["Nightguard"] == 1000 and not held["Spirit"]
