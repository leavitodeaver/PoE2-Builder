"""MECHC81 (RESEARCH76's R76-2; models.WARD_SHARED's note): the Warding Rune of Annihilation and Fist of Kalguur's Runic
Boost share one Runic Ward leftover in proportion to their asks."""
import pytest

from builder.search import models

RUNE = "Attacks spend 10% of your maximum Runic Ward if possible to gain that much added Physical damage"


def test_alone_unchanged():
    mods, notes = models.ward_spend_added([RUNE], 1000, 500, 0, 2.0, "t", True)
    # asks 2 x 100 = 200 Ward/s against 500 left: every use pays
    assert mods[0]["scale"] == pytest.approx(100.0) and "shared" not in notes[0]["basis"]


def test_shared_with_runic_boost():
    # 200 asked by the rune + 300 by the Boost against 250 left: both paid 50%
    mods, notes = models.ward_spend_added([RUNE], 1000, 250, 0, 2.0, "t", True, shared=(300.0, "Fist of Kalguur's Runic Boost"))
    assert mods[0]["scale"] == pytest.approx(50.0)
    assert "shared with Fist of Kalguur's Runic Boost" in notes[0]["basis"]
