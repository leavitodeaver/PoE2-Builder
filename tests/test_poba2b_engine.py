"""POBA2B: the enemy's "chance to be inflicted with Bleeding when Hit" (SelfBleedChance) through a real engine.
Needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

from builder.search import models

FIELDS = ["BleedChanceOnHit", "BleedChanceOnCrit", "BleedChancePerHit", "CritChance", "EnemySelfBleedChance:Incision",
          "EnemySelfBleedChance:Other"]


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_pob_reads_the_enemys_self_bleed_chance(engine):
    """CalcOffence 5540 adds enemyDB "Self".."Bleed".."Chance" (BASE) to every hitting skill's Bleed chance, before the
    skill's INC / MORE: Serpent Clan's Vulnerability (SelfBleedChance on the cursed enemy) and Incision's stacks
    (CalcPerform 721) both reach BleedChanceOnHit."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Spark", "level": 20}], main=True, fields=[])
    alone = engine.call("stats", fields=FIELDS)
    engine.call("setAssumptions", mods=[models.raw_mod("SelfBleedChance", "BASE", 20, enemy=True)], fields=[])
    serpent = engine.call("stats", fields=FIELDS)
    engine.call("setAssumptions", mods=[models.raw_mod("SelfBleedChance", "BASE", 20, enemy=True),
                                        models.raw_mod("BleedChance", "INC", 100)], fields=[])
    scaled = engine.call("stats", fields=FIELDS)
    engine.call("setAssumptions", mods=[models.raw_mod("Condition:CanInflictIncision", "FLAG", 1)], fields=[])
    zero = engine.call("setConfig", vars={"multiplierIncisionStackCount": 0}, fields=FIELDS)["stats"]
    five = engine.call("setConfig", vars={"multiplierIncisionStackCount": 5}, fields=FIELDS)["stats"]
    engine.call("setConfig", vars={"multiplierIncisionStackCount": 0}, fields=[])
    engine.call("setAssumptions", mods=[], fields=[])
    print("PROBE POBA2B Spark Bleed chance: alone", alone, "| enemy SelfBleedChance 20", serpent,
          "| + 100% increased Bleed chance", scaled, "| Incision 0 stacks", zero, "| 5 stacks", five)
    assert serpent.get("BleedChanceOnHit", 0) == pytest.approx(alone.get("BleedChanceOnHit", 0) + 20)
    assert five.get("BleedChanceOnHit", 0) == pytest.approx(zero.get("BleedChanceOnHit", 0) + 50)
    # the bridge's split (conditions.INCISION_PART_FIELD): Incision's stacks apart from Serpent Clan's chance
    assert five.get("EnemySelfBleedChance:Incision") == pytest.approx(50)
    assert not zero.get("EnemySelfBleedChance:Incision") and not five.get("EnemySelfBleedChance:Other")
    assert serpent.get("EnemySelfBleedChance:Other") == pytest.approx(20)
    assert not serpent.get("EnemySelfBleedChance:Incision")


@pytest.mark.parametrize("name", ["The Coming Calamity", "Cospri's Will", "Sands of Silk"])
def test_unique_granted_skills_reserve_no_spirit_probe(engine, name):
    """POBA1 ranks 568 / 571-573 / 576 (POBA2B): the game's unique variants (UniqueHeraldOf*Player,
    UniqueWitheringPresencePlayer, BlinkSandPlayer) have GrantedEffectsPerLevel Reservation 0 (the gems 30 / 60; poe2db's
    unique cards print no Reservation), but PoB grants the namesake gem (ModCache ExtraSkill HeraldOfAshPlayer /
    WitheringPresencePlayer / BlinkReservationPlayer): PoB reserved 90 / 30 / 60 (POE2T18106); bridge
    .uniqueGrantNoReservation zeroes them."""
    from builder.data import GameData

    raw = next(u["raw"] for u in GameData().uniques if u["name"] == name)
    spirit = "Rarity: Rare\nProbe\nGold Amulet\nImplicits: 0\n+200 to Spirit"
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Amulet", fields=[], raw=spirit)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    before = engine.call("stats", fields=["Spirit", "SpiritUnreserved"])
    engine.call("equip", slot="Body Armour", fields=[], raw=raw)
    after = engine.call("stats", fields=["Spirit", "SpiritUnreserved"])
    rows = [(s["name"], s.get("spiritReserved"), s.get("disabled")) for s in engine.call("activeSkills")["skills"]]
    print("PROBE POBA2B", name, "before", before, "after", after, "skills", rows)
    assert after.get("SpiritUnreserved") == before.get("SpiritUnreserved") == 300
