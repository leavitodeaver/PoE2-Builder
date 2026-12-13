"""R10 MODEL24 (the manager 13 Dec 04:18 / 06:35 (4): ITEMS11's Reins of the Lord Spark read 0 DPS once part of its cost
became a Life cost): the cost cap's Life pool, pinned. It already pays Life costs from a FULL starting pool, spread over
the fight (models.cost_pace's start), and from every Life recovery source (objective.SUSTAIN_POOLS["Life"]: regeneration,
leech, on hit, flasks, recoup ...). A pool with income waits between uses (THE USER's rule: the pool regenerates, the next
use waits): the pace is income / (spend - the starting pool's share), never 0. With NO Life income at all (ITEMS11's probe
build: PoB's LifeRegenRecovery 0, no leech / flask / recoup), the starting Life pays its casts and nothing refills it, so
a main that is the build's damage never finishes the fight at any pace: x0, the same reading mom21's casts-between rule
gives at zero income (casts = h / (e^(hc/I) - 1) -> 0 as I -> 0). Pure."""
from __future__ import annotations

import pytest

from builder.search import models


def test_a_life_cost_with_income_waits_and_never_reads_zero():
    # (10 Life/s of costs, 2 Life/s of recovery, a 2,000 Life pool spread over a fight of 0.001 fights a second)
    steady = models.cost_pace(2.0, 10.0)
    paced = models.cost_pace(2.0, 10.0, start=2000.0, ratio=0.001)
    assert steady == pytest.approx(0.2) and paced == pytest.approx(2.0 / (10.0 - 2.0)) and paced > steady > 0


def test_the_starting_life_pays_a_fight_it_covers_in_full():
    assert models.cost_pace(0.0, 10.0, start=2000.0, ratio=0.01) == 1.0  # (k = 20 a second >= the 10 spent)


def test_no_life_income_at_all_never_finishes_a_fight_the_pool_cannot_cover():
    assert models.cost_pace(0.0, 10.0, start=2000.0, ratio=0.001) == 0.0
    scale, row = models.mana_cap_row({"Life": (0.0, "none", 10.0)}, "Spark", [], False, starts={"Life": 2000.0},
                                     fight=(0.001, "the boss's pool over the build's DPS"))
    assert scale == 0.0 and row["label"].startswith("Life paid a second")
    assert "runs dry and no income refills it" in row["basis"]
    assert "add Life recovery" in row["play"]


# (R10 MODEL24, the manager 13 Dec 07:08 (2): models' FIGHT_SPLIT note) the other skills keep their pace


def test_a_dry_pool_never_reads_zero_when_the_other_skills_end_the_fight():
    # (no income; the main half of the build's full-pace DPS: k = 2,000 x 0.001 = 2, split 1 / 1)
    s = models.cost_pace(0.0, 10.0, start=2000.0, ratio=0.001, main=0.5)
    assert s == pytest.approx(1.0 / (10.0 - 1.0)) and s > 0
    assert models.cost_pace(0.0, 10.0, start=2000.0, ratio=0.001, main=1.0) == 0.0  # (the main alone: as before)


def test_main_share_one_is_the_old_reading_everywhere():
    for args in [(2.0, 10.0, 2000.0, 0.001, 0.5), (0.0, 10.0, 2000.0, 0.01, 0.0), (5.0, 10.0, 500.0, 0.002, 1.0)]:
        assert models.cost_pace(*args) == models.cost_pace(*args, main=1.0)
    phases = [(0.5, 10.0), (0.5, None)]
    old_like = models.phase_pace(2.0, 10.0, 2000.0, 0.001, phases, 1.0, 0.0)[0]
    assert old_like == pytest.approx(models.phase_pace(2.0, 10.0, 2000.0, 0.001, phases, 1.0, 0.0, 1.0)[0])


def test_a_gated_fight_with_a_dry_pool_ends_on_the_other_damage():
    pace, words = models.phase_pace(0.0, 10.0, 2000.0, 0.001, [(0.5, None), (0.5, None)], 0.0, 0.0, 0.5)
    assert 0 < pace < 1 and "never finished" not in " ".join(words)


def test_the_cap_row_says_the_other_skills_keep_their_pace():
    scale, row = models.mana_cap_row({"Life": (0.0, "none", 10.0)}, "Spark", [], False, starts={"Life": 2000.0},
                                     fight=(0.001, "the boss's pool over the build's DPS"), main_share=0.5,
                                     main_share_how="test")
    assert scale == pytest.approx(1.0 / 9.0)
    assert "the fight ends on the build's other damage too: Spark is 50% of its full-pace DPS (test)" in row["basis"]
    assert "runs dry" not in row["basis"]


# (R10 MODEL24, the manager 13 Dec 07:08 (1): recovery.life_drain_parts, Assumptions.mana_cap's Life block) the boss's
# damage to Life comes off the Life that pays Life costs, as Mind over Matter's drain comes off the Mana


def _life_stats(**extra) -> dict:
    stats = {"LifePerSecondCost": 80.0, "LifeCost": 20.0, "LifeRegenRecovery": 85.0, "enemySkillTime": 1.0,
             "PhysicalTakenHit": 50.0, "Life": 1400.0, "Mana": 100.0}
    stats.update(extra)
    return stats


def _fake(stats):
    from types import SimpleNamespace

    build = SimpleNamespace(stats=stats, call=lambda method, **kw: {"lines": []})
    return SimpleNamespace(build=build)


def test_the_boss_hits_share_the_life_that_pays_life_costs(monkeypatch):
    from builder.search import objective, recovery
    from builder.search.assumptions import Assumptions

    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)  # (the defence cadence: objective.boss_taken)
    stats = _life_stats()
    hit, steady = recovery.life_drain_parts(stats)
    hits = objective.boss_taken(stats)[1]
    assert hit > 0 and steady == 0 and hits > 0
    main = models.Skill("Spark", group=1)
    mods, notes = Assumptions.mana_cap(_fake(stats), main, {})
    cast = recovery.mom_cast_mana(85.0, 20.0, hits, hit / hits)
    assert cast < 80.0  # (the hits leave the casts less than the 85 regenerated: before, x1 here)
    assert 1 + mods[0]["value"] / 100 == pytest.approx(cast / 80.0, abs=1e-3), (mods, notes)
    assert any("the boss's damage takes from that Life" in str(n) for n in notes), notes


def test_no_damage_taken_leaves_the_life_costs_their_whole_income(monkeypatch):
    from builder.search import recovery
    from builder.search.assumptions import Assumptions

    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)
    stats = _life_stats(PhysicalTakenHit=0.0)
    assert recovery.life_drain_parts(stats) == (0.0, 0.0)
    mods, notes = Assumptions.mana_cap(_fake(stats), models.Skill("Spark", group=1), {})
    assert not mods  # (85 regenerated pays the 80 spent)


def test_mind_over_matter_s_share_goes_to_mana_not_life():
    from builder.search import recovery

    full = recovery.life_drain_parts(_life_stats())[0]
    half = recovery.life_drain_parts(_life_stats(sharedMindOverMatter=50))[0]
    assert half == pytest.approx(full / 2)


def test_a_life_pool_with_no_income_names_the_drain_without_a_leading_comma(monkeypatch):
    """(MODEL25, POE2T26057's Reins Spark: "against -2,487.7 a second of Life income (, less ...") a Life cost with no
    Life income of its own: the row's income words begin at the drain."""
    from builder.search import recovery
    from builder.search.assumptions import Assumptions

    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)
    mods, notes = Assumptions.mana_cap(_fake(_life_stats(LifeRegenRecovery=0.0)), models.Skill("Spark", group=1), {})
    text = " ".join(str(n) for n in notes)
    assert "the boss's damage takes from that Life" in text, notes
    assert "(, less" not in text and "income (less " in text, text
