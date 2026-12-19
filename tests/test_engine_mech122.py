"""MECH122 (MECH-A), through a real engine: the bridge's HeavyStunPerDamage (the boss's Heavy Stun bar a point of
damage, % of the bar, boss side only) is the same whatever the main skill, matches the bar per damage read back from a
stunning skill's own hits (PoB's HeavyStunBuildupAvg over its stun-weighted hit and its own Hit multiplier), and is
there for Boneshatter, whose own Initial Strike builds no stun (HeavyStunBuildupAvg 0). Needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

from builder.search import models

MACE = "\n".join(["Rarity: Normal", "Morning Star"])
FIELDS = ["HeavyStunPerDamage", "HeavyStunBuildupAvg", "HeavyStunHitMult", "CritChance",
          *(f"{t}{k}Average" for t in models.DAMAGE_TYPES for k in ("Hit", "Crit"))]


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


def _read(engine, skill: str) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=MACE, fields=[])
    engine.call("addSkillGroup", text=f"{skill} 20/0 1", main=True)
    return engine.call("stats", fields=FIELDS)


def test_the_bar_per_damage_is_the_boss_side_alone(engine):
    # a spell keeps its per-type hit averages in PoB's global output (an attack keeps them in its hand's pass: the old
    # derivation read 0 there, probe POE2T6859), so the bar per damage read back from its hits is checkable
    spark = _read(engine, "Spark")
    assert spark["HeavyStunPerDamage"] > 0 and spark["HeavyStunBuildupAvg"] > 0
    crit = min(spark["CritChance"], 100) / 100
    weight = sum((spark.get(f"{t}HitAverage", 0) * (1 - crit) + spark.get(f"{t}CritAverage", 0) * crit)
                 * (models.HEAVY_STUN_PHYSICAL if t == "Physical" else 1.0) for t in models.DAMAGE_TYPES)
    assert weight > 0
    derived = spark["HeavyStunBuildupAvg"] / weight / (spark["HeavyStunHitMult"] or 1.0)
    assert spark["HeavyStunPerDamage"] == pytest.approx(derived, rel=0.02)
    # the boss's side alone: the same for an attack, and for Boneshatter, whose Initial Strike builds no stun
    for skill in ("Rolling Slam", "Boneshatter"):
        assert _read(engine, skill)["HeavyStunPerDamage"] == pytest.approx(spark["HeavyStunPerDamage"], rel=1e-9)


COLD_MACE = "Rarity: Rare\nTest Mace\nMorning Star\nItem Level: 82\nImplicits: 0\nAdds 60 to 90 Cold Damage"


def _cold(engine, skill: str, raw: str) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=raw, fields=[])
    engine.call("addSkillGroup", text=f"{skill} 20/0 1", main=True)
    return engine.call("stats", fields=["HeavyStunColdShare", "HeavyStunBuildupAvg", "ColdHitAverage",
                                        "MainHand.ColdHitAverage", "MainHand.PhysicalHitAverage"])


def test_pob_counts_no_cold_in_heavy_stun(engine):
    """(MECH122, an UNDERCOUNT before) PoB gives every actor ColdCannotHeavyStun (CalcSetup 104), so the Cold of an
    attack's hit (its hand) builds none there already: HeavyStunColdShare 0, and the readers take nothing out again."""
    cold = _cold(engine, "Rolling Slam", COLD_MACE)
    assert cold["MainHand.ColdHitAverage"] > 0 and cold["HeavyStunBuildupAvg"] > 0
    # (TRAIN186 train fix, mech-r1 MECHR31 c06fe78bd: an Attack's <Type>HitAverage reaches the top level as the hands'
    # mean, an UNDERCOUNT fix; before it the top level was empty for an attack. One mace: the main hand's own)
    assert cold.get("ColdHitAverage") == pytest.approx(cold["MainHand.ColdHitAverage"])
    assert cold["HeavyStunColdShare"] == pytest.approx(0.0)
    assert models.stun_uncold(cold) == 1.0
