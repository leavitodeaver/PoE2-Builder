"""MECHR31: Instilled Venom's Wither per Necrotic Poison (conditions._withered_stacks) and Kaom's Roar's line."""
import pytest

from builder.search import conditions, mechr1

VENOM = "10% chance to Wither on Hit for 4 seconds per Necrotic Poison on targets"


def test_venom_stacks_scale_with_the_necrotic_poisons():
    stats = {"Speed": 2.0, "HitChance": 100.0, conditions.NECROTIC_COUNT_KEY: (3.0, "3 Necrotic")}
    got = conditions._withered_stacks([VENOM], stats)
    # 30% a hit x 2 hits/s x 4 s = 2.4 stacks (PoB reads the whole count: 2)
    assert float(got[0]) == 2.0 and "30% a hit" in got[1] and "2.4 stacks" in got[1]


def test_venom_chance_caps_at_100_percent():
    stats = {"Speed": 1.0, "HitChance": 100.0, conditions.NECROTIC_COUNT_KEY: (20.0, "20 Necrotic")}
    assert float(conditions._withered_stacks([VENOM], stats)[0]) == pytest.approx(4.0)


def test_venom_without_necrotic_poison_is_zero_and_flags_can_wither():
    stats = {"Speed": 2.0, "HitChance": 100.0}
    assert float(conditions._withered_stacks([VENOM], stats)[0]) == 0
    flags = conditions.wither_source_flags([VENOM], {"Attack"})
    assert flags and flags[0]["name"] == "Condition:CanWither"


def test_kaoms_roar_line_is_matched():
    assert mechr1.KAOMS_ROAR.match("Your Warcries cause your Molten Fissures to Aftershock")
    assert not mechr1.KAOMS_ROAR.match("Your Warcries cause your Fissures to Aftershock")


SAND = "5% increased Physical Damage per Blinded Enemy in your Presence"


def test_blistering_sandstorm_inside_and_outside_presence():
    mods, notes = mechr1.blinded_presence_mods([SAND], 2.0, 4.0)
    assert mods[0]["line"] == "1% increased Physical Damage against Blinded Enemies" and mods[0]["scale"] == 5
    mods, notes = mechr1.blinded_presence_mods([SAND], 6.0, 4.0)
    assert mods == [] and notes[0]["value"] == 0
    assert mechr1.blinded_presence_mods(["5% increased Physical Damage"], 2.0, 4.0) == ([], [])
