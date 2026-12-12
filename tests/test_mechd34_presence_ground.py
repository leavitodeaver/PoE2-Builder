"""(MECHD34; the manager 10 Dec 13:35 (3), POBAFIX3's named UNDERCOUNT) Sacred Flame's lowest-resistance line reaches
your Burning Ground (Fire damage over time, resisted with the boss's Fire resistance: PoB CalcOffence 6020-6024), except
a ground made from the Ignite, which the Ignite's AilmentMagnitude mod already scales (CalcOffence 5353-5412)."""
import pytest

from builder.search import models

LINE = "Enemies in your Presence Resist Elemental Damage based on their Lowest Resistance"
RESISTS = {"found": True, "Fire": 50, "Cold": 20, "Lightning": 40}
INSIDE = {"_boss_in_presence": True, "_boss_presence_how": "t"}


def test_a_dropped_burning_ground_meets_the_lowest_resistance():
    mods, notes = models.presence_lowest_ignite([LINE], RESISTS, INSIDE, "Flame Wall",
                                                dots={"BurningGroundDPS": 300.0, "BurningGroundFromIgnite": False})
    ground = [m for m in mods if "PresenceLowestGround" in str(m)]
    assert len(ground) == 1 and models.added_total(ground) == pytest.approx(300 * (0.8 / 0.5 - 1), rel=1e-3)
    assert any("Burning Ground" in n["basis"] for n in notes)
    assert not [m for m in mods if "PresenceLowestDot" in str(m)]  # (no TotalDot of its own: no division by 0)


def test_a_ground_made_from_the_ignite_is_left_to_the_ignite_mod():
    mods, _ = models.presence_lowest_ignite([LINE], RESISTS, INSIDE, "Flame Wall",
                                            dots={"BurningGroundDPS": 300.0, "BurningGroundFromIgnite": True})
    assert not [m for m in mods if "PresenceLowestGround" in str(m)]
    assert any("AilmentMagnitude" in str(m) for m in mods)


def test_fire_the_lowest_or_outside_presence_adds_nothing_to_the_ground():
    mods, _ = models.presence_lowest_ignite([LINE], {"found": True, "Fire": 10, "Cold": 40, "Lightning": 40}, INSIDE,
                                            "Flame Wall", dots={"BurningGroundDPS": 300.0})
    assert mods == []
    out_mods, out_notes = models.presence_lowest_ignite([LINE], RESISTS, {"_boss_in_presence": False}, "Flame Wall",
                                                        dots={"BurningGroundDPS": 300.0})
    assert out_mods == [] and any("Burning Ground" in n["basis"] for n in out_notes)
