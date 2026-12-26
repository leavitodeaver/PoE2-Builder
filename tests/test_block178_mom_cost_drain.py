"""BLOCK178 (TRAIN178's blocker, 12 Dec): MODEL13 5e0b8625c charged Mind over Matter's drain on the casts as a steady
flow, so a build with one "10% of Damage is taken from Mana before Life" passive under a heavy boss read 1,360 Mana/s
against 85 of regeneration: pace 0, NO damage (the hard-stop and jewel-unlock real-PoB tests). A hit takes only the Mana
in the pool: a player who casts as soon as a cost is paid loses at most one cost a landed hit (recovery.mom_cost_drain).
Pure."""
from __future__ import annotations

from types import SimpleNamespace

import math

import pytest

from builder.search import models, objective, recovery


@pytest.fixture(autouse=True)
def _defence_cadence(monkeypatch):
    """(R10 MODEL22) these figures are the drain's mechanics at the defence cadence (objective.boss_taken); the cap's
    headline landed hits (recovery.mom_hit_reading) are tests/test_model22_mom_headline_hits.py's."""
    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)


def _renewal(income, cost, hits):
    """(R10 MODEL21) the casts' Mana a second when every landed hit (random in time) empties the pool."""
    return cost * hits / math.expm1(hits * cost / income)


def test_the_hits_take_at_most_one_cost_a_hit_and_no_more_than_comes_in():
    assert recovery.mom_cost_drain(0.0, 85.0, 20.0, 1.4) == (0.0, False)
    # (R10 MODEL21: recovery.mom_cast_mana) a small hit (d = 7.1 < the 20 cost): the income less each hit's expected
    # take of an even pool (the larger of that and the every-hit-empties renewal)
    d = 10.0 / 1.4
    assert recovery.mom_cost_drain(10.0, 85.0, 20.0, 1.4) == (pytest.approx(1.4 * (d - d * d / 40)), True)
    # a big hit empties the pool: the renewal (Poisson hits), about half a cost a hit
    assert recovery.mom_cost_drain(1360.0, 85.0, 20.0, 1.4) == (pytest.approx(85.0 - _renewal(85.0, 20.0, 1.4)), True)
    # (R10 MODEL21; the manager's 11:14 ruling) a hit's interval brings in less than one cost: a cast still fires
    # whenever a gap between hits is long enough; never 0 while income is left (BLOCK178 read the casts 0 here)
    charged, bound = recovery.mom_cost_drain(1360.0, 10.0, 20.0, 1.4)
    assert bound and charged == pytest.approx(10.0 - _renewal(10.0, 20.0, 1.4)) and charged < 10.0
    assert recovery.mom_cost_drain(1360.0, -5.0, 20.0, 1.4) == (0.0, True)
    # no per-use cost or no hit rate read: the whole drain (the steady flow, the low side for the casts)
    assert recovery.mom_cost_drain(1360.0, 85.0, 0.0, 1.4) == (1360.0, False)
    assert recovery.mom_cost_drain(1360.0, 85.0, 20.0, 0.0) == (1360.0, False)


def _stats(**extra) -> dict:
    # the hard-stop test's build: 10% Mind over Matter, 85 Mana regeneration, a 13,600/s boss (enemySkillTime 1 s here)
    stats = {"ManaPerSecondCost": 80.0, "ManaCost": 20.0, "ManaRegenRecovery": 85.0, "sharedMindOverMatter": 10,
             "enemySkillTime": 1.0, "PhysicalTakenHit": 13600.0, "Life": 1400.0, "Mana": 560.0}
    stats.update(extra)
    return stats


def _fake(stats):
    build = SimpleNamespace(stats=stats, call=lambda method, **kw: {"lines": []})
    return SimpleNamespace(build=build)


def test_a_little_mind_over_matter_under_a_heavy_boss_no_longer_reads_no_damage():
    from builder.search.assumptions import Assumptions

    main = models.Skill("Explosive Spear", group=1, triggered=True)
    stats = _stats()
    drain = recovery.mom_mana_drain(stats)[0]
    hits = objective.boss_taken(stats)[1]
    assert drain > 85.0 and hits > 0, (drain, hits)  # (the steady flow alone would leave the casts nothing)
    mods, notes = Assumptions.mana_cap(_fake(stats), main, {})
    assert mods, notes
    part = recovery.mom_drain_parts(stats)[0]
    cast = recovery.mom_cast_mana(85.0, 20.0, hits, part / hits)  # (R10 MODEL21)
    assert cast == pytest.approx(min(_renewal(85.0, 20.0, hits), 85.0))
    assert 1 + mods[0]["value"] / 100 == pytest.approx(cast / 80.0, abs=1e-3), (mods, notes)
    assert any("a hit takes only the Mana in the pool" in str(n) for n in notes), notes


def test_a_cost_above_what_a_hit_interval_brings_in_reads_the_gaps_casts():
    """(R10 MODEL21; the manager 11:14, THE LAUNCH BLOCKER) 85 Mana a second, a 200 cost: a cast needs 2.35 s without a
    landed hit. BLOCK178 read x0; the boss's hits random in time leave such gaps now and then."""
    from builder.search.assumptions import Assumptions

    main = models.Skill("Explosive Spear", group=1, triggered=True)
    stats = _stats(ManaCost=200.0, ManaPerSecondCost=200.0)
    hits = objective.boss_taken(stats)[1]
    mods, notes = Assumptions.mana_cap(_fake(stats), main, {})
    pace = 1 + mods[0]["value"] / 100
    assert pace == pytest.approx(_renewal(85.0, 200.0, hits) / 200.0, abs=1e-3), (mods, notes)
    assert 0 < pace < 0.5


def test_the_tree_judges_every_mana_before_life_passive_resolved():
    from types import SimpleNamespace

    from builder.search import tree as tree_mod

    lines = {1: ["All Damage is taken from Mana before Life", "50% less Mana Recovery Rate"],
             2: ["10% of Damage is taken from Mana before Life"],
             3: ["30% of Lightning Damage is taken from Mana before Life"],
             4: ["+10 to maximum Mana"], 5: []}
    fake = SimpleNamespace(ctx=SimpleNamespace(nodes={i: {"stats": v} for i, v in lines.items()}),
                           conquered_lines=lambda: {5: ["8% of Damage is taken from Mana before Life"]})
    assert tree_mod.Tree.mana_before_life(fake, [1, 2, 3, 4, 5, 6]) == {1, 2, 3, 5}
    assert tree_mod.MANA_BEFORE_LIFE_JUDGED


def test_damage_over_time_through_mind_over_matter_is_charged_in_full():
    """(AUDIT89 A67-185) A 300 Mana/s degen, 1 hit/s, cost 20, income 100: the steady part comes off first, the hits get
    what is left (nothing): the casts get nothing. Pass 1 bounded it all at one cost a hit (pace 0.8)."""
    assert recovery.mom_cost_drain(50.0, 100.0, 20.0, 1.0, 300.0) == (300.0, True)
    assert recovery.mom_cost_drain(50.0, 100.0, 20.0, 1.0, 30.0) == (
        pytest.approx(30.0 + 70.0 - _renewal(70.0, 20.0, 1.0)), True)  # (R10 MODEL21: 30 in full + the hits' renewal)
    assert recovery.mom_cost_drain(0.0, 100.0, 20.0, 1.0, 300.0) == (300.0, False)
    assert recovery.mom_cost_drain(50.0, 100.0, 0.0, 1.0, 300.0) == (350.0, False)


def test_the_cost_cap_charges_the_degen_part_in_full(monkeypatch):
    from builder.search.assumptions import Assumptions

    main = models.Skill("Explosive Spear", group=1, triggered=True)
    stats = _stats(ManaRegenRecovery=100.0, ManaCost=20.0, ManaPerSecondCost=50.0)
    monkeypatch.setattr(recovery, "mom_mana_drain", lambda s: (350.0, "350 Mana/s through Mind over Matter"))
    monkeypatch.setattr(recovery, "mom_drain_parts", lambda s: (50.0, 300.0))
    monkeypatch.setattr(objective, "boss_taken", lambda s, every=None: ({t: 0.0 for t in objective.RECOVERY_DAMAGE_TYPES}, 1.0, 1.0))
    mods, notes = Assumptions.mana_cap(_fake(stats), main, {})
    assert mods and 1 + mods[0]["value"] / 100 == pytest.approx(0.0, abs=1e-9), (mods, notes)


def test_the_drain_parts_add_up(monkeypatch):
    stats = _stats()
    hits, steady = recovery.mom_drain_parts(stats)
    assert hits + steady == pytest.approx(recovery.mom_mana_drain(stats)[0]) and steady >= 0
    monkeypatch.setattr(objective, "own_nonhit_loss", lambda s: 500.0)
    hits2, steady2 = recovery.mom_drain_parts(stats)
    assert hits2 == pytest.approx(hits) and steady2 > steady
    assert recovery.mom_drain_parts(_stats(sharedMindOverMatter=0)) == (0.0, 0.0)


def test_a_removal_that_takes_out_a_mana_before_life_passive_re_reads_the_cap():
    """(the manager 08:35) remove_branch / kick / reset resolve when a removed passive put damage on Mana first."""
    import random

    from builder.search import tree as tree_mod

    resolved, removed = [], []
    lines = {1: ["10% of Damage is taken from Mana before Life"], 2: ["+10 to maximum Mana"]}
    build = SimpleNamespace(allocate=lambda remove=(), **kw: removed.append(list(remove)))
    tree = tree_mod.Tree.__new__(tree_mod.Tree)
    tree.build, tree.ctx, tree.round, tree.allocations_since_full = build, SimpleNamespace(
        nodes={i: {"stats": v} for i, v in lines.items()}), 0, 0
    tree.conquered_lines = lambda: {}
    tree.required, tree.sources = set(), set()
    tree.resolve = lambda: resolved.append(1)
    tree.remove_branch(frozenset({2}))
    assert removed == [[2]] and resolved == []
    tree.remove_branch(frozenset({1, 2}))
    assert resolved == [1]
    tree.rng, tree.candidates = random.Random(0), {}
    branches = [[frozenset({1})], []]
    tree.branches = lambda: branches.pop(0) if branches else []
    tree.reset()
    assert resolved == [1, 1]
    tree.branches = lambda: [frozenset({2})]
    tree.kick(5)
    assert resolved == [1, 1]

