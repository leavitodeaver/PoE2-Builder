"""MECH136: coverage of gem stats in MECH-A's home ground (the manager's coverage standing job). Engine-free."""
import inspect
import math

import pytest

from builder.search import conditions, models

STUN = {"HeavyStunBuildupAvg": 10.0, "Speed": 2.0, "HitChance": 100, "PhysicalHitAverage": 1000, "CritChance": 0,
        "_main_share": None, "_crushing": (False, "")}


def test_syzygy_refill_blends_the_crushing_reading_by_the_share():
    assert models.syzygy_refill(10.0, 7.0, 0.0) == 10.0
    assert models.syzygy_refill(10.0, 7.0, 1.0) == 7.0
    assert models.syzygy_refill(10.0, 7.0, 0.5) == pytest.approx(8.5)
    assert models.syzygy_refill(10.0, 12.0, 0.5) == 10.0  # never longer than the plain refill
    assert models.syzygy_refill(10.0, 7.0, 2.0) == 7.0  # share clamped


def test_syzygy_crushing_blows_in_heavy_stun_rate():
    plain, _ = models.heavy_stun_rate(STUN)
    half, how = models.heavy_stun_rate({**STUN, "_syzygy": (0.5, "Ignited 100% x Fully Broken 50%")})
    full, _ = models.heavy_stun_rate({**STUN, "_syzygy": (1.0, "x")})
    crushing, _ = models.heavy_stun_rate({**STUN, "_crushing": (True, "Boneshatter")})
    assert plain < half < full and full == pytest.approx(crushing)
    assert "Syzygy" in how and "without it" in how
    d = models.bosses.of(STUN).heavy_stun_s
    refill = 1 / plain - d
    crushed = 1 / crushing - d
    assert 1 / half - d == pytest.approx(0.5 * refill + 0.5 * crushed)
    # already Crushing: Syzygy adds nothing; no share: nothing
    both = {**STUN, "_crushing": (True, "Boneshatter"), "_syzygy": (0.5, "x")}
    assert models.heavy_stun_rate(both)[0] == crushing
    assert models.heavy_stun_rate({**STUN, "_syzygy": (0.0, "x")})[0] == plain
    # the plain reading stunned_or_primed_share takes back ignores it
    assert "_syzygy" in inspect.getsource(models.stunned_or_primed_share)


def test_syzygy_intimidated_is_the_time_after_the_first_qualifying_stun():
    assert models.syzygy_intimidated(0.0, 1.0, 60.0) == 0.0
    assert models.syzygy_intimidated(0.2, 0.0, 60.0) == 0.0
    assert models.syzygy_intimidated(0.2, 1.0, 0.0) == 0.0
    n = 0.2 * 0.5 * 60.0
    assert models.syzygy_intimidated(0.2, 0.5, 60.0) == pytest.approx(1 - (1 - math.exp(-n)) / n)
    # many qualifying stuns early in a long fight: nearly the whole fight
    assert models.syzygy_intimidated(1.0, 1.0, 1000.0) > 0.99
    # a rare one in a short fight: little
    assert models.syzygy_intimidated(0.01, 0.1, 30.0) < 0.02


def test_syzygy_is_wired_in_evidence_and_the_fresh_readers():
    src = inspect.getsource(conditions.Conditions.evidence)
    assert 'stats["_syzygy"] = self._syzygy(stats, broken)' in src
    # reset every pass before the check, so a stale share never outlives a main change
    assert src.index("self.build.syzygy = None") < src.index('stats["_syzygy"] = self._syzygy(stats, broken)')
    assert "_syzygy" in inspect.getsource(models.dazed_stats)
    body = inspect.getsource(conditions.Conditions._syzygy)
    assert "SYZYGY_TYPE" in body and 'ailment_uptime(stats, "Ignite")' in body and "conditionEnemyIntimidated" in body


class _Build:
    ctx = None

    def __init__(self, dps):
        self.dps = dps

    def call(self, what, **_):
        assert what == "stats"
        return {"FullDPS": self.dps}


def _cond(dps=200_000.0, main="Molten Blast"):
    c = conditions.Conditions.__new__(conditions.Conditions)
    c.build, c.main_skill = _Build(dps), main
    return c


SLAM = {**STUN, "_main_types": {"Attack", "Slam", "Melee"}, "IgniteChancePerHit": 100.0, "IgniteDuration": 4.0}


def test_syzygy_evidence_scope_and_intimidate_merge():
    broken = (True, "x", 0.5)
    # not a Slam: the support's own scope, 0
    stats = {**SLAM, "_main_types": {"Attack", "Melee"}}
    assert _cond()._syzygy(stats, broken)[0] == 0.0 and "_debuff_extra" not in stats
    # no Full Break: 0, no Intimidate
    stats = dict(SLAM)
    assert _cond()._syzygy(stats, None)[0] == 0.0 and "_debuff_extra" not in stats
    # Ignited ~always x Broken half: the share, and the Intimidate merged with an existing source
    stats = {**SLAM, "_debuff_extra": {"conditionEnemyIntimidated": (0.2, "Her Declaration")}}
    share, how = _cond()._syzygy(stats, broken)
    ignited = conditions.ailment_uptime(SLAM, "Ignite")
    assert share == pytest.approx(ignited * 0.5) and "independent" in how
    up, said = stats["_debuff_extra"]["conditionEnemyIntimidated"]
    rate = models.heavy_stun_rate({**SLAM, "_syzygy": (share, how)})[0]
    fight = conditions.boss_pool(conditions.bosses.DEFAULT) / 200_000.0
    mine = models.syzygy_intimidated(rate, share, fight)
    assert mine > 0 and up == pytest.approx(1 - 0.8 * (1 - mine))
    assert said.startswith("Her Declaration; Syzygy: permanently Intimidated") and "without Syzygy: 0" in said
    # a slower build has a longer fight: a larger Intimidated share
    slow = dict(SLAM)
    _cond(dps=20_000.0)._syzygy(slow, broken)
    assert slow["_debuff_extra"]["conditionEnemyIntimidated"][0] > mine


def test_ground_constants_equal_their_gem_stats():
    from builder.search import assumptions
    # Frost Nexus: chilling_ice_freezing_area_base_radius 30 (3 m); Holy Descent: 4 s on landing (the stand share
    # stands for its 2.2 m radius)
    assert conditions.FROST_NEXUS_RADIUS == 3.0
    assert assumptions.CONSECRATED_SECONDS[assumptions.HOLY_DESCENT] == 4.0


def test_refreshed_absent_factor_is_the_run_length_reading():
    f = conditions.refreshed_absent_factor
    assert f(0.3, 0.0, 8.0) == 1.0 and f(0.0, 0.5, 8.0) == 1.0 and f(1.0, 0.5, 8.0) == 1.0
    p, r, n = 0.3, 0.2, 8.0
    q = (1 - p) * (1 - r)
    on = (1 - q ** n) / ((1 - q) * q ** n)
    assert f(p, r, n) == pytest.approx((1 / p) / (on + 1 / p) / (1 - p) ** n)
    assert 0 < f(p, r, n) < 1 and f(p, 0.4, n) < f(p, r, n)
    # the plain reading's (1 - p)^n is the r = 0 case of the same formula
    q0 = 1 - p
    on0 = (1 - q0 ** n) / ((1 - q0) * q0 ** n)
    assert (1 / p) / (on0 + 1 / p) == pytest.approx((1 - p) ** n)


def test_eternal_flame_refresh_raises_the_ignite_uptime():
    base = {"Speed": 0.5, "HitChance": 100.0, "IgniteChancePerHit": 10.0, "IgniteDuration": 4.0, "CritChance": 50.0}
    plain = conditions.ailment_uptime(base, "Ignite")
    refreshed = conditions.ailment_uptime({**base, "_ignite_refresh": 20.0}, "Ignite")
    assert 0 < plain < refreshed < 1
    # no crits: nothing to refresh on
    nocrit = {**base, "CritChance": 0.0}
    assert conditions.ailment_uptime({**nocrit, "_ignite_refresh": 20.0}, "Ignite") == conditions.ailment_uptime(
        nocrit, "Ignite")
    src = inspect.getsource(conditions.Conditions.evidence)
    assert 'stats["_ignite_refresh"]' in src and "IGNITE_REFRESH_STAT" in src



def test_timing_and_reach_stats_close_with_no_number():
    from builder.ledger import coverage
    for stat, skill in (("siege_cascade_fall_time_ms", "Artillery Ballista"),  # (MECH141: Hailstorm's fall is read now)
                        ("tornado_pull_interval_ms", "Tornado"),
                        ("molten_blast_projectile_speed_as_%_of_attack_time", "Molten Blast"),
                        ("lightning_strike_maximum_action_distance_+_when_empowered", "Falling Thunder"),
                        ("warcries_knock_back_enemies", "Ancestral Cry")):
        # (MECH142: Glacial Bolt's wall length left its entry: it decides the crystal count, WAITS RESEARCH)
        # (MECH142: Primal Bounty's speed left this entry for model-mech142-primal-bounty-speed: test_mech142)
        entry = coverage.gem_stat_pattern_entry(stat, skill)
        assert entry is not None and entry.id in ("gem-mech136-timing-reach-no-number",
                                                  "gem-mech136-warcry-knockback-wall-length") and not entry.replace


def test_rite_stage_constants_equal_their_stats():
    assert models.RITE_STAGES == 4 and models.RITE_GAP == 1.0  # circle_of_power_max_stages 4, ..._ms 1000
