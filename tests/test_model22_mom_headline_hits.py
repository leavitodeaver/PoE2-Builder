"""R10 MODEL22 (the manager 12 Dec 11:56 (2): re-check the boss's landed-hit rate): the cost cap's Mind over Matter drain
reads the boss's HEADLINE landed hits (boss_hits.ailment_hits: each real preset's own cadence, red-flash avoided, 2 in 3
of the rest dodged: the user's rulings), not the defence cadence's every strike undodged (recovery.mom_hit_reading).
Pure."""
from __future__ import annotations

import pytest

from builder.search import boss_hits, objective, recovery

STATS = {"sharedMindOverMatter": 32, "Life": 1874, "Mana": 767, "ManaRegenRecovery": 41.4, "EnergyShield": 0,
         "enemySkillTime": 0.51, **{f"{t}TakenHit": 1500 for t in objective.RECOVERY_DAMAGE_TYPES}}


def test_the_worst_case_reads_its_worst_real_preset_at_the_headline_cadence():
    read, uses, defence, how, _ = recovery.mom_hit_reading(STATS)
    assert defence == pytest.approx(objective.boss_taken(STATS)[1])  # (1.96: the Red Queen's strike pace, undodged)
    strikes = objective.boss_taken(read)[1]
    assert 0 < uses <= strikes < defence / 2
    assert "Atziri, the Red Queen" in how and "row" in how
    # the hits' drain falls with the landed strikes (no Energy Shield here: linear), on that preset's own hit sizes
    queen = dict(boss_hits.real_readings(STATS))["Atziri, the Red Queen"]
    assert recovery.mom_drain_parts(read)[0] == pytest.approx(
        recovery.mom_drain_parts(queen)[0] * strikes / objective.boss_taken(queen)[1], rel=1e-6)
    # it is the real preset whose hits drain the most
    best = max(recovery.mom_drain_parts(recovery.mom_hit_reading(r)[0])[0] for _, r in boss_hits.real_readings(STATS))
    assert recovery.mom_drain_parts(read)[0] == pytest.approx(best)


def test_a_named_preset_reads_its_own_and_the_casts_keep_more():
    named = {**STATS, "_boss": "Olroth, Origin of the Fall", "enemySkillTime": 0.7}
    read, uses, defence, how, _ = recovery.mom_hit_reading(named)
    assert how.startswith("Olroth") and objective.boss_taken(read)[1] < defence
    hit = recovery.mom_drain_parts(named)[0]
    old = recovery.mom_cost_drain(hit, 41.4, 45.0, defence)[0]
    new = recovery.mom_cost_drain(recovery.mom_drain_parts(read)[0], 41.4, 45.0, uses)[0]
    assert new < old


def test_the_switch_and_the_guards(monkeypatch):
    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)
    assert recovery.mom_hit_reading(STATS)[0] is STATS and recovery.mom_hit_reading(STATS)[3] == ""
    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", True)
    custom = {**STATS, "_boss": "Some Custom Boss"}
    assert recovery.mom_hit_reading(custom)[3] == ""  # (no cadence table: the defence cadence, unchanged)
    assert recovery.mom_hit_reading({**STATS, "enemySkillTime": 0})[3] == ""


def test_the_cost_cap_cuts_less_at_the_headline_than_at_the_defence_cadence(monkeypatch):
    """End to end through Assumptions.mana_cap (MODEL13's stand-in build): the defence cadence's cut is the row."""
    from types import SimpleNamespace

    from builder.search import models
    from builder.search.assumptions import Assumptions

    stats = {"ManaPerSecondCost": 1000.0, "ManaRegenRecovery": 1500.0, "sharedMindOverMatter": 100,
             "enemySkillTime": 0.51, "PhysicalTakenHit": 2500.0, "Life": 1000.0, "Mana": 2000.0}
    main = models.Skill("Comet", group=1, spell=True, triggered=True)

    def cut():
        build = SimpleNamespace(stats=stats, call=lambda method, **kw: {"lines": []})
        mods, notes = Assumptions.mana_cap(SimpleNamespace(build=build), main, {})
        return (1 + mods[0]["value"] / 100) if mods else 1.0, notes

    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)
    old, _ = cut()
    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", True)
    new, notes = cut()
    assert old < 0.5 and new > old
    assert new == 1.0 or any("landed strikes/s" in str(n) for n in notes)


def test_the_boss_ignites_on_you_read_at_the_headline_hits_for_the_cap():
    """(R10 MODEL22) the steady part's Ignites: the chosen preset's headline hits Ignite you less of the fight than the
    defence cadence's (survival keeps the defence reading)."""
    stats = {**STATS, "FireTakenHit": 3000, "Mana": 767}
    read, _, _, how, preset = recovery.mom_hit_reading(stats)
    assert preset == "Atziri, the Red Queen" and preset in recovery.mom_ignite_presets(stats)
    assert recovery.mom_hit_reading(stats, preset)[4] == preset
    defence = boss_hits.boss_ailments_on_you(dict(boss_hits.real_readings(stats))[preset])
    headline = boss_hits.boss_ailments_on_you(read)
    assert 0 < headline["ignited"] < defence["ignited"] and headline["ignite"] < defence["ignite"]  # (57% vs 97%)
    assert len(recovery.mom_ignite_presets(stats)) > 1
    assert recovery.mom_ignite_presets({**stats, "_boss": "Olroth, Origin of the Fall"}) == ["Olroth, Origin of the Fall"]
