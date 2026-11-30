"""MECH122 (MECH-A): Bloodhound's Mark's Blood Loss buildup reads the boss's Heavy Stun bar a point of damage from PoB's
own threshold (the bridge's HeavyStunPerDamage), not back from the main skill's hits, so a main skill whose own hits
build no stun (Boneshatter's Initial Strike, Wing Blast: -100%; Conditions.evidence's 0 for their Shockwave) still
fills the bar with Blood Loss; and Conditions' evidence fetches the fields the Blood Loss reader needs (Charged Mark's
ground at a Bloodhound's Mark's Activations read none for ANY main skill); the Heavy Stun readers take out only the Cold
PoB itself counted (none: ColdCannotHeavyStun), not Cold a second time; Repulsion Wave's own Shocks. Pure: no engine."""

from __future__ import annotations

import pytest

from builder.search import conditions, models


def _stats(**over) -> dict:
    s = {"BleedDPS": 10_000.0, "HeavyStunBuildupAvg": 2.0, "CritChance": 0.0, "PhysicalHitAverage": 1_000.0,
         "HeavyStunHitMult": 1.0, "Speed": 2.0, "HitChance": 100.0}
    s.update(over)
    return s


def test_the_fill_reads_pobs_bar_per_damage():
    # 10,000 Bleed DPS x 300% x 0.001% of the bar a point = 30% of the bar a second
    fill, how = models.bloodhound_fill(_stats(HeavyStunPerDamage=0.001))
    assert fill == pytest.approx(10_000 * 3.0 * 0.001 / 100)
    assert "isn't a Hit" in how


def test_a_main_skill_whose_hits_build_no_stun_still_fills_by_blood_loss():
    # Boneshatter's Initial Strike: PoB's HeavyStunBuildupAvg 0 (its -100%); before, no Blood Loss buildup at all
    s = _stats(HeavyStunBuildupAvg=0.0, HeavyStunHitMult=0.0)
    assert models.bloodhound_fill(s)[0] == 0.0  # (the old derivation, the field absent)
    assert models.bloodhound_fill({**s, "HeavyStunPerDamage": 0.001})[0] == pytest.approx(0.3)


def test_without_the_field_the_old_derivation_stands():
    s = _stats()
    weight = 1_000.0 * models.HEAVY_STUN_PHYSICAL
    assert models.bloodhound_fill(s)[0] == pytest.approx(10_000 * 3.0 * (2.0 / 100) / weight)


def test_no_bleed_no_fill():
    assert models.bloodhound_fill(_stats(BleedDPS=0.0, HeavyStunPerDamage=0.001))[0] == 0.0


def test_blood_loss_is_the_whole_bar_under_a_stun_set_main():
    # OWN_STUN_ZERO (a STUN_SETS main): the main skill's own hits count none, so Blood Loss builds all of the bar
    s = _stats(HeavyStunPerDamage=0.001, **{models.OWN_STUN_ZERO: True})
    share, _ = models.blood_loss_share(s)
    assert share == pytest.approx(1.0)


def test_evidence_fetches_the_blood_loss_fields():
    for field in ("BleedDPS", "HeavyStunPerDamage", "HeavyStunHitMult"):
        assert field in conditions.EVIDENCE_FIELDS
    assert "HeavyStunPerDamage" in models.MODEL_FIELDS
