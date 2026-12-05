"""COVP2 on real PoB: Blade Catcher's "Defend with 200% of Armour against Critical Hits" and Mending Deflection's
Recoup reach PoB through models.part_hits_defence_model (before / after on one carrier)."""
from __future__ import annotations

from builder.search import models
from tests.test_covp1_engine import _search, engine  # noqa: F401 (the module fixture)

BLADE_CATCHER, MENDING_DEFLECTION = 17029, 9652


def test_blade_catcher_and_mending_deflection_reach_pob(engine):  # noqa: F811
    search = _search(engine, "Boneshatter")
    build = search.build
    fields = ["RawArmourDefense", "PhysicalTakenHitMult", "LifeRecoup", "DeflectChance", "EnemyCritChance"]
    before = build.call("stats", fields=fields)
    build.call("allocate", add=[BLADE_CATCHER, MENDING_DEFLECTION], remove=[], attribute=1, fields=[])
    search.settle()
    after = build.call("stats", fields=fields)
    _, notes = search.assumptions.wanted()
    found = [n for n in notes if n.get("entry") == models.PART_HITS_ENTRY]
    print("PART_HITS", before, after, found)
    assert found and "crit" in found[0]["basis"]
    assert models.number(after.get("RawArmourDefense")) > models.number(before.get("RawArmourDefense"))
