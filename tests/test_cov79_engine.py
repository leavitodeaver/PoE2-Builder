"""COV79 on real PoB: the campaign quest-reward lines the coverage audit listed as "PoB ignores the line" (it looked
only in ModCache) parse in PoB's own parser (ModParser's scan lowercases each line), and a default-on quest box applies
its line (ConfigOptions.addQuestModsRewardsConfigOptions)."""
from __future__ import annotations

from tests.test_covp1_engine import engine  # noqa: F401 (the module fixture)

QUEST_LINES = {  # (the exact strings of PoB's Data/QuestRewards.lua; the mod each must give)
    "30% increased Charm Charges Gained": ("CharmChargesGained", "INC", 30),
    "20% increased Presence Area Of Effect": ("PresenceArea", "INC", 20),
    "20% reduced Presence Area Of Effect": ("PresenceArea", "INC", -20),
    "5% increased Maximum Mana": ("Mana", "INC", 5),
    "5% reduced Attributes": ("Str", "INC", -5),
}


def test_quest_reward_lines_parse_in_pob(engine):  # noqa: F811
    results = engine.call("parseLines", lines=list(QUEST_LINES))["results"]
    print("PARSE", results)
    for r in results:
        name, kind, value = QUEST_LINES[r["line"]]
        assert r["supported"], r
        assert any(p["name"] == name and p["type"] == kind and p["value"] == value for p in r["parsed"]), r


def test_the_silent_hall_box_is_on_by_default_and_adds_its_mana(engine):  # noqa: F811
    var = "questAct 4Eye of HinekoraSilent Hall"
    on = engine.call("setConfig", vars={var: True}, fields=["Mana"])["stats"]
    off = engine.call("setConfig", vars={var: False}, fields=["Mana"])["stats"]
    engine.call("setConfig", vars={var: True}, fields=["Mana"])
    print("MANA", on, off)
    assert on["Mana"] > off["Mana"]


LIVING_WEAPON = 47184  # Smith of Kitava, "Grants Skill: Manifest Weapon"
CLUB = ["Rarity: Rare", "Test Club", "Wooden Club", "Item Level: 82", "Quality: 0"]


def test_manifest_weapon_fights_with_a_copy_of_your_main_hand(engine):
    """(COV79) PoB's ManifestWeaponPlayer carries minionUses Weapon 1 / minionHasItemSet: the companion takes the first
    item set's main hand and its mods (CalcActiveSkill 990-1031, CalcPerform 1122-1137), so a stronger club, a stronger
    companion; the innate monster_gets_item_stats row closes as PoB-handled."""
    engine.call("newBuild")
    engine.call("setClass", className="Warrior", ascendancy="Smith of Kitava")
    engine.call("setLevel", level=90)
    engine.call("allocate", add=[LIVING_WEAPON])
    (index,) = [g["index"] if "index" in g else i + 1 for i, g in enumerate(engine.call("groups")["groups"])
                if any(gem.get("skillId") == "ManifestWeaponPlayer" for gem in g["gems"])]
    engine.call("setGroup", index=index, main=True)

    def dps(lines):
        engine.call("equip", slot="Weapon 1", raw="\n".join(CLUB + ["Implicits: 0", *lines]), fields=[])
        return engine.call("stats", fields=["Minion.TotalDPS"])["Minion.TotalDPS"]

    plain, strong = dps([]), dps(["Adds 100 to 200 Physical Damage"])
    assert plain and plain > 0
    assert strong > 1.5 * plain


def test_every_minion_immune_to_your_auras_is_hidden_from_them(engine):
    """(COV79) The Minions.lua minions with immune_to_auras_from_other_entities carry PoB's HiddenMonster flag (the bridge
    adds it to the Corpse Beetle; the others have it from PoB), so no aura reaches them (CalcPerform). (E0, 25 Dec: the
    Artillery Squad, TacticianMinion, was the fourth in 0.5; the live 1.0.1 data gives it neither stat, so auras reach it.)"""
    code = """
        local out = { }
        for _, id in ipairs({ "BeetleMinion", "TacticianMinion", "MistRaven", "AzmerianSwarm", "Demon" }) do
            local mon = id == "Demon" and data.spectres["Metadata/Monsters/LeagueDelirium/DeliriumDemonColdIceSpear"]
                or data.minions[id]
            local hidden = false
            for _, m in ipairs(mon.modList) do hidden = hidden or m.name == "HiddenMonster" end
            out[#out + 1] = id .. "=" .. tostring(hidden)
        end
        return table.concat(out, ",")"""
    answer = engine.lua.run(code, "cov79_hidden")[0]
    answer = answer.decode() if isinstance(answer, bytes) else str(answer)
    assert answer == "BeetleMinion=true,TacticianMinion=false,MistRaven=true,AzmerianSwarm=true,Demon=true"


def test_innate_damage_mods_reach_the_spectres_mod_lists(engine):
    """(COV79) The bridge puts three untranslated innate mods into their monsters' modLists as PoB's own mods."""
    code = """
        local out = { }
        for _, id in ipairs({ "ChimeraWetlandsBoss/ChimeraWetlandsBossMinion1", "Ultimatum/ChimeraUltimatumBossMinion2",
                "TwilightOrder/TwilightOrderExcavators/Cleaver/ExcavatorCleaver" }) do
            for _, m in ipairs(data.spectres["Metadata/Monsters/" .. id].modList) do
                if m.source == "Innate (COV79)" then out[#out + 1] = m.name .. ":" .. m.value end
            end
        end
        return table.concat(out, ",")"""
    answer = engine.lua.run(code, "cov79_innate")[0]
    answer = answer.decode() if isinstance(answer, bytes) else str(answer)
    assert answer.split(",") == ["DamageGainAsRandom:25", "AilmentMagnitude:200", "EnemyShockMagnitude:200",
                                 "EnemyChillMagnitude:200", "DamageGainAsRandom:50", "PhysicalDamageConvertToLightning:50"]
