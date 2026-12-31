"""GEMR22 (MECHR18's rank 197, skeletal_chains_no_minions_targets_self): Dark Pact / Abyssal Pact add the sacrificed Life
as base damage of their type (the toughest minion's; none: Dark Pact uses your own Life at 100% more Hit damage, Abyssal
Pact adds nothing). PoB maps none of the Pact stats. Pure: stand-in build, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import r10_gemr1 as g


def test_pact_added_picks_the_toughest_minion():
    assert g.pact_added([1000.0, 3000.0], 5000.0, 13.0, 100.0) == (390.0, 0.0, "minion")


def test_dark_pact_without_minions_uses_your_life_and_doubles_hits():
    assert g.pact_added([], 5000.0, 13.0, 100.0) == (650.0, 100.0, "self")


def test_abyssal_pact_without_minions_adds_nothing():
    assert g.pact_added([0.0], 5000.0, 20.0, 0.0) == (0.0, 0.0, "none")


class _Build:
    def __init__(self, lives, life=5000.0, pct=None):
        self.lives, self.life, self.pct = lives, life, pct

    def groups(self):
        return [{"index": 1, "enabled": True}, {"index": 2, "enabled": True}]

    def call(self, name, **kw):
        if name == "activeSkills":
            stats = {"skeletal_chains_aoe_%_health_dealt_as_chaos_damage": self.pct} if self.pct else {}
            return {"skills": [{"name": "Dark Pact", "levelStats": stats}]}
        if name == "useRates":
            return {"rates": [{"index": 2, "minionLife": x} for x in self.lives]}
        if name == "stats":
            return {"Life": self.life, "ChaosMinBase": 200.0, "ChaosMaxBase": 300.0}
        raise AssertionError(name)


def _run(build, quality=0):
    main = SimpleNamespace(name="Dark Pact", group=1)
    group = {"index": 1, "gems": [{"name": "Dark Pact", "quality": quality}]}
    # (GEMR24, A67-416: the minions now come as the Reviving supply; a large count gives every cast a minion)
    minions = [("Raise Zombie", x, 50.0, 7.5, 0.0, 0.0) for x in build.lives]
    # (U413: the Life you cast at is what your recovery holds; 100,000 a second holds all of it)
    return g.pact_for(SimpleNamespace(build=build), main, group, {"Life": build.life, "LifeRegenRecovery": 1e5}, minions=minions)


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_pact_for_self_branch_mods():
    mods, notes = _run(_Build([], pct=13.0))
    by = {(m["name"], m["type"]): m for m in mods}
    assert by[("ChaosMin", "BASE")]["value"] == pytest.approx(650.0) and by[("ChaosMax", "BASE")]["value"] == pytest.approx(650.0)
    assert by[("Damage", "MORE")]["value"] == 100.0 and by[("Damage", "MORE")]["modFlags"] == ["Hit"]
    assert "your 5,000 maximum Life" in notes[0]["basis"]


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_pact_for_minion_branch_and_quality_fallback():
    mods, notes = _run(_Build([2000.0], pct=None), quality=20)  # (no levelStats: 13 + 0.125 x 20 = 15.5%)
    by = {(m["name"], m["type"]): m["value"] for m in mods}
    assert by[("ChaosMin", "BASE")] == pytest.approx(310.0)  # (13 + 0.125 x 20 = 15.5% of 2,000)
    assert ("Damage", "MORE") not in by


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_other_mains_untouched():
    main = SimpleNamespace(name="Fireball", group=1)
    assert g.pact_for(SimpleNamespace(build=_Build([])), main, {"index": 1, "gems": []}, {}) == ([], [])
