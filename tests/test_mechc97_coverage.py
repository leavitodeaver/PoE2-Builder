"""MECHC97's coverage models (pure: no PoB engine)."""
from __future__ import annotations

import math

import pytest

from builder.search import conditions


# --- On-Kill Effects that occur twice (conditions.KILL_TWICE_KEY's note) ---

def _stats(enemies=0.2, total=0.2, twice=None):
    stats = {"_kills": (enemies, total, "the preset's adds")}
    if twice is not None:
        stats[conditions.KILL_TWICE_KEY] = twice
    return stats


def test_kill_events_unchanged_without_twice():
    rate, how = conditions.kill_events("on kill", _stats())
    assert rate == pytest.approx(0.2)
    assert "twice" not in how


def test_kill_events_counts_twice_on_enemy_kills():
    rate, how = conditions.kill_events("gain a frenzy charge on kill", _stats(twice=(1.0, "Killjoy")))
    assert rate == pytest.approx(0.4)
    assert "occurring twice" in how
    rate, _ = conditions.kill_events("on kill", _stats(twice=(0.25, "Tear")))
    assert rate == pytest.approx(0.25)


def test_kill_events_own_minion_kills_not_doubled():
    # 0.1 enemy kills + 0.3 own minions Killed: only the enemies' on-kill effects occur twice
    rate, _ = conditions.kill_events("on kill", _stats(enemies=0.1, total=0.4, twice=(1.0, "Killjoy")))
    assert rate == pytest.approx(0.5)


def test_kill_events_twice_off_for_uptime_callers():
    rate, _ = conditions.kill_events("on kill", _stats(twice=(1.0, "Killjoy")), twice=False)
    assert rate == pytest.approx(0.2)


def test_twice_chance():
    assert conditions.twice_chance(1.0, 1.0) == pytest.approx(1.0)  # a sure effect twice at once: no more uptime
    assert conditions.twice_chance(0.5, 1.0) == pytest.approx(0.75)
    assert conditions.twice_chance(0.5, 0.0) == pytest.approx(0.5)
    assert conditions.twice_chance(0.5, 0.5) == pytest.approx(0.625)


def test_tear_twice_needs_bleed():
    assert conditions.tear_twice(50, 0)[0] == 0.0
    assert conditions.tear_twice(0, 100)[0] == 0.0
    assert conditions.tear_twice(50, 40)[0] == pytest.approx(0.2)


def test_kill_twice_reads_and_clamps():
    assert conditions.kill_twice({})[0] == 0.0
    assert conditions.kill_twice({conditions.KILL_TWICE_KEY: (3.0, "x")})[0] == 1.0


def test_onslaught_on_kill_uptime_reads_two_rolls():
    text = "20% chance to gain Onslaught on Kill for 4 seconds"
    base = _stats(enemies=0.5, total=0.5)
    base.update({"Speed": 1.0, "HitChance": 100})
    one = conditions._onslaught_source(text, [text], base)
    two = conditions._onslaught_source(text, [text], {**base, conditions.KILL_TWICE_KEY: (1.0, "Killjoy")})
    assert one is not None and two is not None
    assert one[0] == pytest.approx(1 - math.exp(-0.5 * 4 * 0.2))
    assert two[0] == pytest.approx(1 - math.exp(-0.5 * 4 * 0.36))
    sure = "Gain Onslaught on Kill for 4 seconds"
    assert conditions._onslaught_source(sure, [sure], {**base, conditions.KILL_TWICE_KEY: (1.0, "K")})[0] == \
        pytest.approx(conditions._onslaught_source(sure, [sure], base)[0])


def test_rage_on_kill_counts_twice():
    text = "Gain 5 Rage on Kill"
    base = _stats(enemies=0.5, total=0.5)
    one = conditions._rage_gain(text, base, True)
    two = conditions._rage_gain(text, {**base, conditions.KILL_TWICE_KEY: (1.0, "Killjoy")}, True)
    assert one is not None and two is not None
    assert two[0] == pytest.approx(2 * one[0])


# --- The pre-fight Overflow input (recovery.start_overflow's note) ---

from builder.search import assumptions, models, recovery  # noqa: E402


def test_start_overflow_by_pool():
    ward = ["Runic Ward recovery can Overflow maximum Runic Ward"]
    assert recovery.start_overflow(ward, "Ward")[0] == pytest.approx(1.5)
    assert recovery.start_overflow(ward, "EnergyShield")[0] == 1.0
    assert recovery.start_overflow(["Grants Skill: Meditate"], "EnergyShield")[0] == pytest.approx(1.5)
    assert recovery.start_overflow(["Grants Skill: Meditate"], "Ward")[0] == 1.0
    assert recovery.start_overflow([], "Ward") == (1.0, "")


def test_ward_low_shares_overflow_headroom():
    sustain = {"Iron Ward": (0.5, 0.5, 400.0), "WardRecoveryPerSecond": 1000.0}
    low, missing, _ = assumptions.ward_low_shares(sustain, 1000.0)
    assert missing == pytest.approx(0.5 * 400 / 1000)
    low2, missing2, how = assumptions.ward_low_shares(sustain, 1000.0, 1.5)
    assert missing2 == 0.0 and low2 == 0.0  # a 400 spend from 1,500 never dips below the 1,000 maximum
    assert "Overflowing" in how
    big = {"Iron Ward": (0.5, 0.5, 900.0), "WardRecoveryPerSecond": 1000.0}
    assert assumptions.ward_low_shares(big, 1000.0, 1.5)[1] == pytest.approx(0.5 * 400 / 1000)


def test_ward_spend_added_start_bank():
    texts = ["Attacks spend 10% of your maximum Runic Ward if possible to gain that much added Physical damage"]
    # 2 uses/s x 100 Ward = 200 asked; 50/s income: 25% steady; a 1,500 bank over 30 s adds 50/s: 50%
    _, steady = models.ward_spend_added(texts, 1000.0, 50.0, 0.0, 2.0, "main", True)
    _, banked = models.ward_spend_added(texts, 1000.0, 50.0, 0.0, 2.0, "main", True, bank=1500.0, fight=30.0,
                                        bank_how="Overflow")
    assert "25% of uses pay" in steady[0]["value"]
    assert "50% of uses pay" in banked[0]["value"]
    assert "row without it: 25%" in banked[0]["basis"]
    _, capped = models.ward_spend_added(texts, 1000.0, 50.0, 0.0, 2.0, "main", True, bank=1e9, fight=30.0)
    assert "100% of uses pay" in capped[0]["value"]


# --- Meditate's granted level (RESEARCH94: the character's level) ---

def test_meditate_level_values():
    assert recovery.meditate_level_values(1) == (24.0, 7.0)
    assert recovery.meditate_level_values(19) == (96.0, 5.2)
    assert recovery.meditate_level_values(20) == (100.0, 5.1)
    more, cd = recovery.meditate_level_values(40)
    assert more == pytest.approx(180.0) and cd == pytest.approx(3.6)
    assert models.apparition_level(90) == 20 and models.apparition_level(85) == 19


# --- Cull the Weak's alternate quality (conditions.own_random_charges) ---

def test_own_random_charges():
    lines = [{"source": "gem:Cull the Weak", "text": "If this Attack kills at least one enemy, it grants you a Frenzy Charge"},
             {"source": "gem:Spark", "text": "x"}]
    rows = [{"name": "Cull the Weak", "levelStats": {conditions.OWN_RANDOM_CHARGE_STAT: 20}}]
    assert conditions.own_random_charges(rows, lines, {}) == {lines[0]["text"]: (0.0, 0.2)}
    assert conditions.own_random_charges(rows, lines, {lines[0]["text"]: (0.3, 0.15)}) == {lines[0]["text"]: (0.3, 0.35)}
    assert conditions.own_random_charges([{"name": "Cull the Weak", "levelStats": {}}], lines, {}) == {}
    assert conditions.own_random_charges([{"name": "Spark", "levelStats": {conditions.OWN_RANDOM_CHARGE_STAT: 20}}],
                                         lines, {}) == {}


# --- Sorcery Ward: a depleted barrier's timer runs from depletion (RESEARCH94 R2) ---

def test_aegis_depleted_timer_from_depletion():
    # hits every 1 s, delay 6.1 s, barrier 3,000 vs 1,000 hits: 3 hits deplete it at t=2; it refills at 8.1 (hits at
    # 3..8 don't restart the timer), the next hit at 9: a 9 s cycle absorbing 3,000 of 9,000
    assert recovery.aegis_absorbed_share(3000, 6.1, 1.0, 1000, "even") == pytest.approx(3000 / 9000)
    # a timer restarted by every hit would never refill under 1 s hits (the share would fall toward 0 over a fight)
    assert recovery.aegis_absorbed_share(3000, 6.1, 1.0, 1000, "random") > 0.2
