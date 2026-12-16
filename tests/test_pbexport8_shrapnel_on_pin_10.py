"""PBEXPORT8 (the manager 16 Dec 05:26 (c)): the Conqueror mod "Trigger Bone Shrapnel when Pinning an enemy"
(ConquerorsGrantsTriggerBoneShrapnelOnPin1; its skill is not in PoB's overlay): an explosion each Pin of the boss (the
build's own Pin rate), the skill's base Physical at the level the character reaches, x2 vs a Unique, through the boss's
Physical reduction; no Pins: 0. Pure."""
import pytest

from builder.search import models

LINE = ["Trigger Bone Shrapnel when Pinning an enemy"]


def test_each_pin_explodes_at_the_character_s_level():
    assert models.shrapnel_pin_level(90) == 18 and models.shrapnel_pin_level(1) == 1 and models.shrapnel_pin_level(0) == 20
    dps, notes = models.bone_shrapnel_on_pin_model(LINE, 0.5, 90, 10.0)
    assert dps == pytest.approx(0.5 * (279 + 419) / 2 * 2 * 0.9)
    assert notes[0]["entry"] == models.SHRAPNEL_PIN_ENTRY and "level 18" in notes[0]["basis"]


def test_no_line_no_pins_or_0_5_rules_give_nothing(monkeypatch):
    assert models.bone_shrapnel_on_pin_model(["Adds 1 to 2 Physical Damage"], 0.5, 90, 0.0) == (0.0, [])
    dps, notes = models.bone_shrapnel_on_pin_model(LINE, 0.0, 90, 0.0)
    assert dps == 0.0 and "doesn't Pin the boss" in notes[0]["basis"]
    assert models.bone_shrapnel_on_pin_model(LINE, 0.5, 90, 0.0, forbidden={models.SHRAPNEL_PIN_ENTRY}) == (0.0, [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.bone_shrapnel_on_pin_model(LINE, 0.5, 90, 0.0) == (0.0, [])
