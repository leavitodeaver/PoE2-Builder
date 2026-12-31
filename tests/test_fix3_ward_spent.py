"""FIX3, U412 (AUD1, an OVERCOUNT of survival): Runic Ward that skills have spent protects you no more, and Wardbound Minions spend all of
it at each use. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, lived_hits, models, recovery

BUILD_0149 = {models.WARDBOUND: (0.1, 0.1, 63.0), "WardRecoveryPerSecond": 38.2, "_share": 1.0}  # (AUD1: 763 Ward, a use each 10 s)


def test_wardbound_minions_leave_half_of_what_comes_back_between_two_uses():
    now, how = recovery.ward_current(763.0, BUILD_0149)
    assert now == pytest.approx(38.2 * 10 / 2) and "spend all of it" in how
    assert recovery.ward_missing(763.0, BUILD_0149) == pytest.approx(763.0 - 191.0)


def test_a_slow_use_lets_it_fill_up_again():
    held = {models.WARDBOUND: (0.05, 0.05, 63.0), "WardRecoveryPerSecond": 100.0}  # (763 back in 7.63 of 20 s)
    assert recovery.ward_current(763.0, held)[0] == pytest.approx(763.0 * (1 - 7.63 / 2 / 20))


def test_other_ward_cost_skills_take_their_part_first():
    held = {**BUILD_0149, "Iron Ward": (0.1, 0.1, 82.0)}  # (8.2 a second)
    assert recovery.ward_emptied(763.0, held) == pytest.approx((0.1, 30.0))
    assert recovery.ward_current(763.0, held)[0] == pytest.approx(150.0)


def test_a_plain_ward_cost_skill_reads_as_before_and_none_misses_nothing():
    held = {"Skill": (1.0, 0.4, 100.0), "WardRecoveryPerSecond": 50.0}
    assert recovery.ward_missing(600.0, held) == pytest.approx(0.4 * 100 ** 2 / (2 * 50))
    assert recovery.ward_missing(600.0, {}) == 0.0
    assert recovery.ward_missing(600.0, {"WardRecoveryPerSecond": 50.0, "_share": 1.0}) == 0.0
    assert recovery.ward_missing(0.0, BUILD_0149) == 0.0


def test_none_of_it_is_left_as_recovery_against_the_boss():
    assert lived_hits.ward_income(SimpleNamespace(ward_sustain=BUILD_0149)) == 0.0
    plain = {"Skill": (0.1, 0.1, 63.0), "WardRecoveryPerSecond": 38.2}
    assert lived_hits.ward_income(SimpleNamespace(ward_sustain=plain)) == pytest.approx(31.9)


def test_the_build_is_on_low_ward_while_it_refills():
    low, missing, _ = assumptions.ward_low_shares(BUILD_0149, 763.0)
    assert low == pytest.approx(0.1 * 0.35 * 763.0 / 38.2) and missing == 1.0


def test_the_missing_ward_comes_off_the_biggest_hit_and_off_the_pool():
    stats = {"FireMaximumHitTaken": 8000.0, "FireTotalHitPool": 4000.0, "Life": 3000.0, models.WARD_MISSING: 500.0}
    assert models.with_darkness(dict(stats))["FireMaximumHitTaken"] == pytest.approx(7000.0)
    assert models.pool_missing({**stats, models.MAIN_LIFE_MISSING: 1000.0}) == pytest.approx(1500.0)


def test_the_switch(monkeypatch):
    monkeypatch.setattr(recovery, "WARD_SPENT", False)
    assert recovery.ward_missing(763.0, BUILD_0149) == 0.0 and recovery.ward_emptied(763.0, BUILD_0149) is None
    assert lived_hits.ward_income(SimpleNamespace(ward_sustain=BUILD_0149)) == pytest.approx(31.9)
