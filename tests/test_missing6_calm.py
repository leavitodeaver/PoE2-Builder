"""(MISSING6, U159) "Reviving Minions will rapidly heal if they have not taken damage for 8 seconds": the Life walk between a boss's hits
with that rule, against a plain simulation, and the Minions it is asked for."""

import random

import pytest

from builder.search import assumptions, bosses, models

ASH = "Arbiter of Ash"
SOFT = {"FireResist": 0, "ColdResist": 0, "LightningResist": 0, "ChaosResist": 0}
MELEE = {"melee": True, "range": 10}


def _simulate(life, shield, hits, heal, calm, uses=400_000):
    rng, left, shell, deaths, waited = random.Random(7), life, shield, 0, 0
    for _ in range(uses):
        waited += 1
        left = min(life, left + heal + min(max(waited - calm[0], 0.0), 1.0) * calm[1])
        x = rng.random()
        for p, d in hits:
            if x < p:
                took = min(shell, d)
                shell, left, waited = shell - took, left - (d - took), 0
                break
            x -= p
        if left <= 1e-9:
            left, shell, deaths, waited = life, shield, deaths + 1, 0
    return deaths / uses


@pytest.mark.parametrize("life, shield, hits, heal, calm", [
    (1.0, 0.0, ((0.1, 0.38), (0.02, 1.0)), 0.0, (3.55, 0.45)),
    (1.0, 0.0, ((0.3, 0.38), (0.02, 1.0)), 0.02, (3.55, 0.45)),
    (0.7, 0.3, ((0.15, 0.31), (0.05, 0.55)), 0.0, (5.9, 0.2)),
    (1.0, 0.0, ((0.2, 0.62),), 0.0, (5.0, 0.25)),
])
def test_the_walk_with_the_quick_heal_matches_a_simulation(life, shield, hits, heal, calm):
    assert models.life_walk_deaths(life, shield, hits, heal, calm) == pytest.approx(_simulate(life, shield, hits, heal, calm), rel=0.08)


def test_the_quick_heal_helps_only_where_hits_are_far_apart():
    rare, often = ((0.1, 0.4),), ((1.0, 0.4),)
    calm = (3.5, 0.45)
    assert models.life_walk_deaths(1.0, 0.0, rare, 0.0, calm) < 0.7 * models.life_walk_deaths(1.0, 0.0, rare, 0.0)
    assert models.life_walk_deaths(1.0, 0.0, often, 0.0, calm) == pytest.approx(models.life_walk_deaths(1.0, 0.0, often, 0.0), rel=1e-6)
    # a one-hit kill stays one, and a rule that never starts changes nothing
    assert models.life_walk_deaths(1.0, 0.0, ((0.25, 1.0),), 0.0, calm) == pytest.approx(0.25)
    assert models.life_walk_deaths(1.0, 0.0, rare, 0.0, (1e6, 0.45)) == pytest.approx(models.life_walk_deaths(1.0, 0.0, rare, 0.0), rel=1e-3)
    assert models.life_walk_deaths(1.0, 0.0, (), 0.0, calm) == 0.0


def test_the_boss_kills_a_reviving_minion_less_often():
    args = (SOFT, 30_000.0, 0.0, {"range": 60, "melee": False}, "Skeletal Sniper Minion", ASH)
    plain, plain_how = models.minion_boss_kills(*args, player=5.0, split=0.1)
    quick, how = models.minion_boss_kills(*args, player=5.0, split=0.1, reviving=True)
    assert 0 < quick < plain
    assert "once 8 s pass without a hit" in how and "once 8 s" not in plain_how
    assert 8.0 / bosses.USE_EVERY[ASH] > 3  # (the uses it must stay unhit)


def test_only_reviving_minions_ask_for_it_and_only_in_1_0(monkeypatch):
    from builder import rules10

    seen = []
    monkeypatch.setattr(assumptions, "boss_kills", lambda *a, **k: seen.append(k) or (0.1, "how"))
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert assumptions.reviving_kills({}, 1.0, split=0.5) == (0.1, "how") and seen == [{"reviving": True, "split": 0.5}]
    monkeypatch.setattr(rules10, "on", lambda: False)
    assumptions.reviving_kills({}, 1.0)
    assert seen[1] == {}
