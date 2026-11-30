"""MECHC80 (MECH122's routed item): Repulsion Wave's own Shocks join a side Galvanic Field's Shocks for its Orb's
attached share (Conditions._side_galvanic_wave)."""
from types import SimpleNamespace

import pytest

from builder.search import conditions as C, models


def make(main="Boneshatter", wave=(C.REPULSION_WAVE, 0.5, 0.1, 4.0, 20.0, "how")):
    c = C.Conditions.__new__(C.Conditions)
    c.main_skill = main
    c._repulsion_wave_shock = lambda stats, counted: wave
    return c


def row(shocks=0.0):
    r = {"_galvanic": (1.0 / 0.6, 1.0, shocks, [], 0.1), "how": ""}
    C.Conditions._galvanic_row(r)
    return r


def test_the_wave_raises_the_orbs_attached_share():
    r = row(0.0)
    assert r["hits"] == pytest.approx(0.0)
    make()._side_galvanic_wave([r], {})
    expected = (1 / 0.6) * models.galvanic_orb_uptime(1.0, 0.05)
    assert r["hits"] == pytest.approx(expected) and r["hits"] > 0
    assert "Repulsion Wave 0.05 Shocks/s" in r["how"]


def test_nothing_without_a_wave_or_with_the_wave_as_main():
    r = row(0.2)
    before = r["hits"]
    make(wave=None)._side_galvanic_wave([r], {})
    assert r["hits"] == before
    make(main=C.REPULSION_WAVE)._side_galvanic_wave([r], {})
    assert r["hits"] == before
