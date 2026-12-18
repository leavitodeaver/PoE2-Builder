"""GEMR26 round 2 row 1 (an UNDERCOUNT): Maligaro's Extraction's Blades set carries Blade Vortex's poisoned-blades stat
(500% more Poison Magnitude, Poison on Hit, while the target is Poisoned): read the same way, with the same seed gate,
only where blades are made. Pure."""
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import r10_gemr1 as g

ROW = {"Speed": 1.25, "HitChance": 80, "LedgerImpaleExtract": 1, "LedgerImpaleExtractEach": 1}
SIDE = {"name": "Spearfield", "speed": 1.0, "TotalDPS": 50.0, "AverageHit": 100.0, "LedgerImpaleChance": 100,
        "LedgerImpaleChanceCrit": 100, "LedgerImpaleCount": 1, "LedgerImpaleExtract": 0, "CritChance": 0,
        "PhysicalHitAverage": 100.0}
MAIN = SimpleNamespace(name="Maligaro's Extraction", group=1)


def _asm(seed):
    def call(what, **kw):
        if what == "poisonChanceLeftOut":
            return {"chance": seed}
        return ROW
    return SimpleNamespace(build=SimpleNamespace(call=call))


@pytest.mark.parametrize("seed, sources, poisoned", [(20.0, True, True), (0.0, True, False), (20.0, False, False)])
def test_maligaro_poisoned_blades(monkeypatch, seed, sources, poisoned):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(g, "maligaro_sources", lambda b, br=None: [("Spearfield", 1.0, SIDE)] if sources else [])
    mods, notes = g.maligaro_for(_asm(seed), MAIN)
    names = [(m["name"], m.get("enemyCondition")) for m in mods]
    assert (("PoisonChance", "Poisoned") in names) is poisoned
    assert (("AilmentMagnitude", "Poisoned") in names) is poisoned
    if poisoned:
        assert "500% more Magnitude" in notes[0]["basis"]
    elif sources:
        assert "no other Poison source" in notes[0]["basis"]
