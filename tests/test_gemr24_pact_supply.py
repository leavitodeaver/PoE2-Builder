"""GEMR24 (AUDIT104 A67-416, an OVERCOUNT on GEMR22's pact_for): Dark Pact / Abyssal Pact as the main skill add a
minion's Life only on the casts the Reviving minions can supply (count x casts a Kill / revive, models.pact_casts_per_kill);
the rest use your own Life (Dark Pact, 100% more) or the base alone (Abyssal Pact); the minions' lost damage while dead
comes off as a negative added source. Pure: stand-in build, no PoB."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import models
from builder.search import r10_gemr1 as g


def test_supply_bounds_the_minion_share():
    f, k, supply = g.pact_supply(1.4, 0.13, 2000.0, 0.0, 1.0, 7.5)
    assert k == 8.0  # (ceil(1 / 0.13))
    # (MECHR60) 8 casts at 1.4 a second, the last kills it 5 s after the first, then 7.5 s with none to cast at (before: 8 a
    # 7.5 s, casts landing on a dead minion)
    assert supply == pytest.approx(8 / (7 / 1.4 + 7.5))
    assert f == pytest.approx(supply / 1.4)


def test_supply_is_whole_when_plenty_of_minions():
    f, _, supply = g.pact_supply(1.4, 0.13, 2000.0, 0.0, 10.0, 7.5)
    assert f == 1.0 and supply > 1.4


def test_regeneration_paying_each_cast_means_no_limit():
    f, k, supply = g.pact_supply(1.0, 0.13, 1000.0, 500.0, 1.0, 7.5)
    assert (f, k, supply) == (1.0, math.inf, math.inf)


def test_mix_expected_hit_matches_the_branches():
    base, am, own, more, f = 74.5, 260.0, 650.0, 100.0, 0.6
    added, more_pct, expected = g.pact_mix(base, am, own, more, f)
    assert expected == pytest.approx(f * (base + am) + (1 - f) * 2 * (base + own))
    assert (base + added) * (1 + more_pct / 100) == pytest.approx(expected)


def test_mix_without_self_branch_is_added_only():
    added, more_pct, expected = g.pact_mix(59.5, 400.0, 650.0, 0.0, 0.25)
    assert added == pytest.approx(100.0) and more_pct == pytest.approx(0.0) and expected == pytest.approx(159.5)


class _Build:
    def __init__(self, life=5000.0, pct=13.0, name="Dark Pact"):
        self.life, self.pct, self.name = life, pct, name

    def groups(self):
        return [{"index": 1, "enabled": True}, {"index": 2, "enabled": True}]

    def call(self, name, **kw):
        if name == "activeSkills":
            stat = g.PACTS[self.name][1]
            return {"skills": [{"name": self.name, "levelStats": {stat: self.pct}}]}
        if name == "stats":
            return {"Life": self.life}
        raise AssertionError(name)


def _run(minions, name="Dark Pact", pct=13.0, speed=1.4, life=5000.0):
    build = _Build(life, pct, name)
    main = SimpleNamespace(name=name, group=1)
    group = {"index": 1, "gems": [{"name": name, "level": 20}]}
    # (U413: the Life you cast at is what your recovery holds; 100,000 a second holds all of it)
    return g.pact_for(SimpleNamespace(build=build), main, group, {"Life": life, "Speed": speed, "LifeRegenRecovery": 1e5},
                      minions=minions)


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_dark_pact_one_minion_is_bounded_and_the_rest_is_self():
    mods, notes = _run([("Raise Zombie", 8000.0, 1.0, 7.5, 50.0, 0.0)])
    by = {(m["name"], m["type"]): m for m in mods if m.get("kind") != "Derived"}
    f = 8 / (7 / 1.4 + 7.5) / 1.4
    base = sum(models.PACT_DAMAGE["Dark Pact"][20]) / 2
    added, more_pct, expected = g.pact_mix(base, 0.13 * 8000.0, 650.0, 100.0, f)
    assert by[("ChaosMin", "BASE")]["value"] == pytest.approx(added, abs=0.01)
    assert by[("Damage", "MORE")]["value"] == pytest.approx(more_pct, abs=0.01)
    # before A67-416 every cast took the minion's 1,040; now only f of them, the rest your own Life at 100% more
    assert expected == pytest.approx(f * (base + 1040.0) + (1 - f) * 2 * (base + 650.0))
    lost = [m for m in mods if m.get("kind") == "Derived"]
    assert lost and lost[0]["value"] == pytest.approx(-100 * 50.0 * 7.5 * (f * 1.4) / 8)
    assert "A67-416" in notes[0]["basis"] and "unbounded row" in notes[0]["basis"]


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_abyssal_pact_casts_without_a_minion_deal_nothing():
    mods, notes = _run([("Raise Zombie", 8000.0, 1.0, 7.5, 0.0, 0.0)], name="Abyssal Pact", pct=20.0)
    by = {(m["name"], m["type"]): m["value"] for m in mods if m.get("kind") != "Derived"}
    k = models.pact_casts_per_kill(0.2, 8000.0, 0.0, 1.4)
    f = k / ((k - 1) / 1.4 + 7.5) / 1.4
    assert by[("PhysicalMin", "BASE")] == pytest.approx(f * 1600.0, abs=0.01)
    assert by[("Damage", "MORE")] == pytest.approx(-6.3778, abs=1e-3)  # (U420: the damage comes around the minion; base only before)


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_dark_pact_takes_the_minion_in_range_and_names_the_own_life_row():
    mods, notes = _run([("Skeletal Warrior", 300.0, 1.0, 7.5, 10.0, 0.0)])  # (39 a hit vs your 650 x2)
    assert "standing away to use only your own Life" in notes[0]["basis"]
    assert [m for m in mods if m.get("kind") == "Derived"]  # (its lost damage taken off)


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_many_minions_give_every_cast():
    mods, _ = _run([("Raise Zombie", 8000.0, 12.0, 7.5, 0.0, 0.0)])
    by = {(m["name"], m["type"]): m["value"] for m in mods if m.get("kind") != "Derived"}
    assert by[("ChaosMin", "BASE")] == pytest.approx(1040.0) and ("Damage", "MORE") not in by


class _TempBuild(_Build):
    def __init__(self, zombie_life, **kw):
        super().__init__(**kw)
        self.zombie_life = zombie_life

    def call(self, name, **kw):
        if name == "useRates":
            return {"rates": [{"index": 2, "name": "Raise Zombie", "minionLife": self.zombie_life}]}
        return super().call(name, **kw)


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
@pytest.mark.parametrize("zombie_life, on_zombie", [(1743.0, True), (20000.0, False)])
def test_temporary_minions_take_the_lower_branch(zombie_life, on_zombie):
    """1.0's Raise Zombie makes Temporary minions (duration 20 s, not persistent: POE2T31371): not a supply, but the game
    takes one in range before your Life, so the headline is the lower of the two branches."""
    build = _TempBuild(zombie_life)
    zombie = SimpleNamespace(name="Raise Zombie", group=2, summon={"persistent": False, "duration": 20, "limit": 10})
    main = SimpleNamespace(name="Dark Pact", group=1)
    group = {"index": 1, "gems": [{"name": "Dark Pact", "level": 20}]}
    mods, notes = g.pact_for(SimpleNamespace(build=build), main, group, {"Life": 5000.0, "Speed": 1.0, "LifeRegenRecovery": 1e5},
                             found=[zombie], rows={})
    by = {(m["name"], m["type"]): m["value"] for m in mods}
    if on_zombie:
        assert by[("ChaosMin", "BASE")] == pytest.approx(0.13 * 1743.0, abs=0.01) and ("Damage", "MORE") not in by
        assert "the game takes one before your Life" in notes[0]["basis"]
    else:
        assert by[("ChaosMin", "BASE")] == pytest.approx(650.0) and by[("Damage", "MORE")] == pytest.approx(100.0)
    assert "Temporary minions (Raise Zombie)" in notes[0]["basis"]
