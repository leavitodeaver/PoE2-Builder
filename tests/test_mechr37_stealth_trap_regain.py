"""MECHR37 row 4 (RESEARCH127 E1; KeywordPopups Trap: "Entering Stealth causes Traps to regain a cooldown use"): a
cooldown-bound Trap main throws once more each Stealth entry, less the cooldown paused for the throw made in Stealth,
capped at its use rate (mechr1.stealth_trap_regain). Pure tests."""
import pytest

from builder.search import mechr1

# (real PoB POE2T32807: Fire Trap's row, cooldown 6 s, 3 stored uses; its throw skill's cast rate 1.091/s)
FIRE = {"name": "Fire Trap", "speed": 1 / 6, "castRate": 1.091286, "cooldown": 6.0, "storedUses": 3}


def test_each_entry_a_throw_less_the_paused_cooldown():
    mods, (note,) = mechr1.stealth_trap_regain("Fire Trap", True, FIRE, 0.1, "Shroud (its cooldown)")
    each = 1 - (1 / 1.091286) / 6
    k = (1 / 6 + 0.1 * each) / (1 / 6)
    assert len(mods) == 1 and mods[0]["name"] == "DPS" and mods[0]["type"] == "MORE"
    assert mods[0]["value"] == pytest.approx(100 * (k - 1), abs=0.01) and mods[0]["skill"] == "Fire Trap"
    assert note["value"] == f"x{k:.3f} throws" and "RESEARCH127 E1" in note["basis"]


def test_capped_at_the_use_rate():
    mods, (note,) = mechr1.stealth_trap_regain("Fire Trap", True, FIRE, 5.0, "many entries")
    assert mods[0]["value"] == pytest.approx(100 * (1.091286 * 6 - 1), abs=0.01)


def test_no_stealth_or_no_cooldown_binding_or_not_a_trap():
    mods, (note,) = mechr1.stealth_trap_regain("Fire Trap", True, FIRE, 0.0, "")
    assert mods == [] and note["value"] == "x1.000" and "no Stealth" in note["basis"]
    free = {**FIRE, "speed": 1.091286}  # (its throws not held back by the cooldown)
    mods, (note,) = mechr1.stealth_trap_regain("Fire Trap", True, free, 0.1, "Shroud")
    assert mods == [] and "doesn't hold" in note["basis"]
    assert mechr1.stealth_trap_regain("Spark", False, FIRE, 0.1, "Shroud") == ([], [])
