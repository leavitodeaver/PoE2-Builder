"""MECH120 (MECH-A), through a real engine: the bridge's DualWieldDoubleHits is true only where PoB's main skill hits with
both weapons (bothWeaponAttack + doubleHitsWhenDualWielding: Boneshatter with two One Hand Maces), false with one mace,
and (FIXUP15, 21 Dec) TRUE for Earthshatter on 1.0: both its sets carry display_skill_hits_with_both_weapons_when_dual_
wielding beside 30% less attack speed while dual wielding, which MECHR47's data10_patch maps to PoB's own two-hit flag.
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


def test_earthshatter_hits_with_both_maces_at_30_percent_less_speed(engine):
    """FIXUP15 (TRAIN188A's FIX REQUEST 3 to mech-r1; the old test_earthshatter_is_not_doubled was STALE): on 1.0,
    Earthshatter can be dual wielded (weaponTypes One Hand Mace + Two Hand Mace) and both its sets (Slam, Explosion) carry
    display_skill_hits_with_both_weapons_when_dual_wielding plus active_skill_attack_speed_+%_final_while_dual_wielding
    -30. MECHR47's engine/data10_patch.lua maps the display stat to PoB's doubleHitsWhenDualWielding, so a use lands two
    separate hits at 30% less speed (x1.4 a second over one mace's single hit, not x2).
    (checked: game-27491293 and game-27312575 Data/Skills/act_str.lua EarthshatterPlayer; poe2db.tw/us/Earthshatter,
    21 Dec: "Requires: One Hand Maces, Two Hand Maces" and, in both sets, "While Dual Wielding, 30% less attack speed
    and both weapons Hit separately"; 1.0.0 line 599: such skills "perform two separate hits, not a single combined
    hit"; line 577: at the average attack speed of both weapons.) The 29 Nov test read PoB without the 1.0 patch."""
    two = _read(engine, "Earthshatter", True)
    assert two["DualWieldDoubleHits"] is True
    assert two["TotalDPS"] == pytest.approx(2 * two["AverageDamage"] * two["Speed"], rel=1e-6)
    one = _read(engine, "Earthshatter", False)
    assert one["DualWieldDoubleHits"] is False
    # two identical maces: the average speed of both is one mace's, less the skill's own 30% while dual wielding
    assert two["Speed"] == pytest.approx(0.7 * one["Speed"], rel=0.02)
