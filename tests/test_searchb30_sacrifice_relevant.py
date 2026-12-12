"""SEARCHB30 (SYNERGY8's bt7 Raise Zombie, the manager 12 Dec 09:00): Sacrifice's effect (its undead Reviving minions
stand in for corpses) lives in the assumptions only, so the persistent round must give it a real trial
(Assumptions.relevant), not PoB's what-if alone, which reads no change. Pure."""
from types import SimpleNamespace

from builder.search import models
from builder.search.assumptions import Assumptions

DESCRIPTION = ("While active, your undead Reviving Minions can be used in place of Corpses by your skills, but your "
               "Minions Revive more slowly.")


def _assumptions():
    gems = {models.SACRIFICE: {"description": DESCRIPTION}, "Plain Aura": {"description": "Grants a buff."}}
    return SimpleNamespace(mods=None, build=SimpleNamespace(ctx=SimpleNamespace(all_gems=gems)))


def test_sacrifice_gets_a_real_trial():
    assert Assumptions.relevant(_assumptions(), models.SACRIFICE)


def test_a_gem_no_assumption_reads_still_does_not():
    assert not Assumptions.relevant(_assumptions(), "Plain Aura")
