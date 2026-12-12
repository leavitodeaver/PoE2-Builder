"""BLOCK178 (TRAIN178's blocker, 12 Dec): MODEL13 5e0b8625c charged Mind over Matter's drain on the casts as a steady
flow, so a build with one "10% of Damage is taken from Mana before Life" passive under a heavy boss read 1,360 Mana/s
against 85 of regeneration: pace 0, NO damage (the hard-stop and jewel-unlock real-PoB tests). A hit takes only the Mana
in the pool: a player who casts as soon as a cost is paid loses at most one cost a landed hit (recovery.mom_cost_drain).
Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import models, objective, recovery


def test_the_hits_take_at_most_one_cost_a_hit_and_no_more_than_comes_in():
    assert recovery.mom_cost_drain(0.0, 85.0, 20.0, 1.4) == (0.0, False)
    assert recovery.mom_cost_drain(10.0, 85.0, 20.0, 1.4) == (10.0, False)  # (under the bound: the whole drain)
    assert recovery.mom_cost_drain(1360.0, 85.0, 20.0, 1.4) == (pytest.approx(28.0), True)  # (one cost x 1.4 hits/s)
    # a hit's interval brings in less than one cost: every hit empties the pool, the casts get nothing (as before)
    assert recovery.mom_cost_drain(1360.0, 10.0, 20.0, 1.4) == (10.0, True)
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
    charged = min(85.0, 20.0 * hits)
    assert 1 + mods[0]["value"] / 100 == pytest.approx((85.0 - charged) / 80.0, abs=1e-3), (mods, notes)
    assert any("a hit takes only the Mana in the pool" in str(n) for n in notes), notes


def test_a_cost_above_what_a_hit_interval_brings_in_still_reads_unpaid():
    from builder.search.assumptions import Assumptions

    main = models.Skill("Explosive Spear", group=1, triggered=True)
    stats = _stats(ManaCost=200.0, ManaPerSecondCost=200.0)  # (85 a hit's second in, a 200 cost: never reached)
    mods, notes = Assumptions.mana_cap(_fake(stats), main, {})
    assert mods and 1 + mods[0]["value"] / 100 == pytest.approx(0.0, abs=1e-9), (mods, notes)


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
