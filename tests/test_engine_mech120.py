"""MECH120 (MECH-A), through a real engine: the bridge's DualWieldDoubleHits is true only where PoB's main skill hits with
both weapons (bothWeaponAttack + doubleHitsWhenDualWielding: Boneshatter with two One Hand Maces), false with one mace,
and false for a group B skill (Earthshatter: 'both weapons hit with less attack speed', which PoB doesn't double).
Needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

MACE = "\n".join(["Rarity: Normal", "Morning Star"])
FIELDS = ["DualWieldDoubleHits", "Speed", "TotalDPS", "AverageDamage", "HitChance"]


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


def _read(engine, skill: str, off_hand: bool) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=MACE, fields=[])
    if off_hand:
        engine.call("equip", slot="Weapon 2", raw=MACE, fields=[])
    engine.call("addSkillGroup", text=f"{skill} 20/0 1", main=True)
    return engine.call("stats", fields=FIELDS)


def test_boneshatter_with_two_maces_hits_with_both(engine):
    two = _read(engine, "Boneshatter", True)
    assert two["DualWieldDoubleHits"] is True
    # PoB's second hit is its DPS x2 alone; its Speed stays uses a second (AverageDamage already holds the hit chance)
    per_use = two["AverageDamage"] * two["Speed"]
    assert two["TotalDPS"] == pytest.approx(2 * per_use, rel=1e-6)
    one = _read(engine, "Boneshatter", False)
    assert one["DualWieldDoubleHits"] is False


def test_both_hands_heavy_stun_buildup_counts_both_hits(engine):
    """PoB's off-hand pass overwrites HeavyStunBuildupAvg; the bridge rebuilds both hands' buildup a use. Two identical
    maces (Rolling Slam, group A; Boneshatter builds none by design): each hand's hit carries the 30% less, so a use builds about 2 x 0.7 = 1.4 x the one-mace hit's (not 0.7 x)."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=MACE, fields=[])
    engine.call("addSkillGroup", text="Rolling Slam 20/0 1", main=True)
    one = engine.call("stats", fields=["HeavyStunBuildupAvg"])["HeavyStunBuildupAvg"]
    engine.call("equip", slot="Weapon 2", raw=MACE, fields=[])
    two = engine.call("stats", fields=["HeavyStunBuildupAvg"])["HeavyStunBuildupAvg"]
    assert one > 0
    assert two == pytest.approx(1.4 * one, rel=0.05)


def test_a_stun_set_main_skill_starts_no_heavy_stun_itself(engine):
    """Boneshatter's own hits never start a Heavy Stun (its -100% stun multiplier; its Shockwave only after one): the
    evidence's stats carry 0 for the main skill's buildup whichever set PoB scores."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.conditions.evidence()
    assert search.conditions._share_stats["HeavyStunBuildupAvg"] == 0.0


def test_earthshatter_is_not_doubled(engine):
    assert _read(engine, "Earthshatter", True)["DualWieldDoubleHits"] is False
