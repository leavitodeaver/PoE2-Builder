"""MECHC79: RESEARCH73's R73-8 (Rite of Restoration and Sigil of Power share one Sigil limit: each half the time when a
build has both; the row, both up) and the relabels of R73-6 (Warding Rune of Annihilation: one summed spend) and R74-3
(Boon of the Beast: whole seconds, MEDIUM)."""
import pytest

from builder.search import conditions, models

LEVEL = {models.RITE_REGEN: 600, models.RITE_DEFENCE: 15}


def test_rite_with_sigil_of_power_stands_half_the_time():
    alone, alone_notes = models.rite_of_restoration(LEVEL, 10.0, 1000, 100.0, 0.75)
    both, notes = models.rite_of_restoration(LEVEL, 10.0, 1000, 100.0, 0.75, sigil=True)
    assert both[0]["scale"] == pytest.approx(alone[0]["scale"] * models.SIGIL_SHARED)
    assert "one Sigil at a time" in notes[0]["basis"] and "R73-8" in notes[0]["basis"]
    assert "one Sigil at a time" not in alone_notes[0]["basis"]


def test_sigil_of_power_with_rite_counts_half_its_stages():
    alone, _ = conditions.sigil_stages([], {"_sigil": (10.0, 1000.0, 100.0, 1.0)})
    both, how = conditions.sigil_stages([], {"_sigil": (10.0, 1000.0, 100.0, 1.0, True)})
    assert alone > 0 and both == pytest.approx(alone * models.SIGIL_SHARED)
    assert "Rite of Restoration" in how and f"{alone:.2f}" in how
    assert conditions.sigil_stages([], {"_sigil": (10.0, 1000.0, 100.0, 1.0, False)})[0] == pytest.approx(alone)


def test_two_annihilation_runes_are_one_summed_spend():
    line = "Attacks spend 5% of your maximum Runic Ward if possible to gain that much added Physical damage"
    mods, notes = models.ward_spend_added([line, line], 1000.0, 1000.0, 0.0, 1.0, "x", True)
    assert mods[0]["scale"] == pytest.approx(100.0)  # 10% of 1,000 a use, the Ward keeps up
    assert "R73-6" in notes[0]["basis"]
