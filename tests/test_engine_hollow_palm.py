"""U216 (real PoB, on the live 1.0 tree): Hollow Palm Technique's Attack Speed from Item Evasion and Critical Hit Chance from Item Energy Shield.
The tree starts the keystone's lines with a list bullet, and PoB's sentence for it has none, so the node gave neither."""
from __future__ import annotations

import faulthandler

import pytest

from builder import rules10
from builder.data import GameData
from tests.test_engine_mechr67 import item, stats

KEYSTONE = 64601  # (Hollow Palm Technique)
SKILL = "Tempest Flurry 20/0 1"  # (an Attack that needs a Quarterstaff)
COAT, ROBE = "Smuggler Coat", "Tattered Robe"  # (Body Armours with Evasion alone, with Energy Shield alone)


@pytest.fixture(scope="module")
def engine():
    if not rules10.on():
        pytest.skip("the 1.0 tree")
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("POE2_TREE", "1.0")  # (the live tool's tree; the engine reads it at boot)
        yield PobEngine()
    if enabled:
        faulthandler.enable()


def monk(engine, keystone=True, *items):
    engine.call("newBuild")
    engine.call("setLevel", level=92)
    engine.call("setClass", className="Monk", ascendancy="Invoker")
    for slot, raw in items:
        engine.call("equip", slot=slot, fields=[], raw=raw)
    if keystone:
        engine.call("allocate", add=[KEYSTONE], fields=[])
    engine.call("addSkillGroup", text=SKILL, main=True, fullDPS=True)
    # (Path of Building's CritChance is what is left after your chance to hit: 79% here, so 5.0 read 3.95; before it, as the line gives it)
    speed, crit, hit, evasion, shield = stats(engine, "Speed", "CritChance", "AccuracyHitChance", "EvasionOnAllArmourItems",
                                              "EnergyShieldOnAllArmourItems")
    return speed, crit / (hit / 100) if hit else 0, evasion or 0, shield or 0  # (no hit: empty hands without the keystone)


def body(engine, base, stat, line, wanted):
    """A Body Armour of `base` holding `wanted` (a little over at most) of its defence, whatever its base and quality add."""
    at = 2 if stat == "Evasion" else 3
    low, high = (monk(engine, True, ("Body Armour", item(base, "Quality: 0", line.format(n))))[at] for n in (100, 1100))
    n = 100 + round((wanted - low) * 1000 / (high - low)) + 1
    return ("Body Armour", item(base, "Quality: 0", line.format(n)))


def test_1500_item_evasion_is_20_percent_more_attack_speed(engine):
    plain, _, none, _ = monk(engine)
    coat = body(engine, COAT, "Evasion", "+{} to Evasion Rating", 1500)
    speed, _, evasion, _ = monk(engine, True, coat)
    assert plain > 0 and not none and 1500 <= evasion < 1575
    assert speed / plain == pytest.approx(1.20, abs=0.002)


def test_500_item_energy_shield_is_5_percent_critical_hit_chance(engine):
    _, plain, _, none = monk(engine)
    robe = body(engine, ROBE, "EnergyShield", "+{} to maximum Energy Shield", 500)
    half = body(engine, ROBE, "EnergyShield", "+{} to maximum Energy Shield", 250)
    _, crit, _, shield = monk(engine, True, robe)
    _, mid, _, _ = monk(engine, True, half)
    assert not none and 500 <= shield < 510
    assert crit - plain == pytest.approx(shield // 10 / 10, abs=0.01) and crit - plain == pytest.approx(2 * (mid - plain), rel=0.02)


def test_without_the_keystone_the_same_coat_gives_no_speed(engine):
    """(and a Quarterstaff skill can't be used with empty hands)"""
    coat = body(engine, COAT, "Evasion", "+{} to Evasion Rating", 1500)
    assert monk(engine, False, coat)[0] == monk(engine, False)[0]


def test_an_item_that_grants_the_keystone_gives_both(engine):
    """(a Runemastered Treefingers: the keystone's own passive isn't taken)"""
    gloves = ("Gloves", item("Stocky Mitts", "Hollow Palm Technique"))
    coat = body(engine, COAT, "Evasion", "+{} to Evasion Rating", 1500)
    plain, with_coat = monk(engine, False, gloves), monk(engine, False, gloves, coat)
    more = 1 + (with_coat[2] // 75) / 100
    assert plain[0] > 0 and more >= 1.2 and plain[2] < 1500
    assert with_coat[0] / plain[0] == pytest.approx(more / (1 + (plain[2] // 75) / 100), abs=0.002)
    # ... and its Critical Hit Chance, from an Energy Shield robe
    robe = body(engine, ROBE, "EnergyShield", "+{} to maximum Energy Shield", 500)
    with_robe = monk(engine, False, gloves, robe)
    assert with_robe[1] - plain[1] == pytest.approx((with_robe[3] // 10 - plain[3] // 10) / 10, abs=0.01) and with_robe[3] >= 500


def test_a_bullet_under_another_heading_still_counts_for_nothing_alone(engine):
    """Wildsurge Incantation's "deal 50% more damage" is Storm and Plant Spells' alone (the ledger reads it with its heading)."""
    read = engine.call("parseLines", lines=["\u2022 deal 50% more damage", "\u2022First Trap: 50% increased Damage"])["results"]
    assert not any(r["supported"] for r in read)
