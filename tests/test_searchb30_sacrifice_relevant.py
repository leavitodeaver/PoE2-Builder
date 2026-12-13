"""SEARCHB30 (SYNERGY8's bt7 Raise Zombie, the manager 12 Dec 09:00): Sacrifice's effect (its undead Reviving minions
stand in for corpses) lives in the assumptions only, so the persistent round must give it a real trial
(Assumptions.relevant), not PoB's what-if alone, which reads no change. Pure."""
from types import SimpleNamespace

from builder.search import models
from builder.search.assumptions import Assumptions

DESCRIPTION = ("While active, your undead Reviving Minions can be used in place of Corpses by your skills, but your "
               "Minions Revive more slowly.")


ZOMBIE = {"name": "Raise Zombie", "group": 1, "summon": {"persistent": True, "undead": True, "limit": 6}}
WOLF = {"name": "Summon Wolf", "group": 2, "summon": {"persistent": True, "limit": 2}}
SKELETONS = {"name": "Unearth", "group": 3, "summon": {"persistent": True, "undead": True, "duration": 12, "limit": 4}}


def _assumptions(skills=(ZOMBIE,)):
    gems = {models.SACRIFICE: {"description": DESCRIPTION}, "Plain Aura": {"description": "Grants a buff."}}
    rows = [{"disabled": False, **x} for x in skills]
    build = SimpleNamespace(ctx=SimpleNamespace(all_gems=gems), call=lambda name, **_: {"skills": rows})
    return SimpleNamespace(mods=None, build=build)


def test_sacrifice_gets_a_real_trial():
    assert Assumptions.relevant(_assumptions(), models.SACRIFICE)


def test_sacrifice_needs_an_undead_reviving_minion_a67_202():
    """(SEARCHB31; AUDIT89 A67-202) with no undead Reviving minion, Sacrifice changes nothing the assumptions read: no
    real trial (each one is a full uncached trial_new_group)."""
    assert not Assumptions.relevant(_assumptions(()), models.SACRIFICE)
    assert not Assumptions.relevant(_assumptions((WOLF,)), models.SACRIFICE)  # (not undead)
    assert not Assumptions.relevant(_assumptions((SKELETONS,)), models.SACRIFICE)  # (a duration: not Reviving)
    assert Assumptions.relevant(_assumptions((WOLF, ZOMBIE)), models.SACRIFICE)
    disabled = _assumptions()
    disabled.build.call("activeSkills")["skills"][0]["disabled"] = True
    assert not Assumptions.relevant(disabled, models.SACRIFICE)


def test_a_gem_no_assumption_reads_still_does_not():
    assert not Assumptions.relevant(_assumptions(), "Plain Aura")
