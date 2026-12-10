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
