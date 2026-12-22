"""RAMP8: the boss's kills of your Reviving minions (MECH-B's ec133b96) are boss-decided events in 'a minion died
Recently' (random, from the fight's start), not the build's own gap-fed presses."""
import math

import pytest

from builder.search import conditions, fight_ramp, models


def test_boss_share_of_the_deaths_is_boss_driven():
    stats = {"_minion_deaths": (0.4, "how"), "_minion_death_own_share": (0.25, "the boss 0.3/s")}
    boss, own, words = conditions.minion_recent_events([], stats)
    assert boss[0].rate == pytest.approx(0.3) and not boss[0].periodic
    assert own[0].rate == pytest.approx(0.1) and own[0].periodic
    assert "the boss's hits" in words


def test_no_share_read_keeps_every_death_the_builds_own():
    boss, own, _ = conditions.minion_recent_events([], {"_minion_deaths": (0.3, "Sacrifice")})
    assert boss == [] and own[0].rate == pytest.approx(0.3)


def test_boss_only_deaths_are_not_fed_in_the_gap():
    only_boss = conditions.minion_recent_events([], {"_minion_deaths": (0.5, ""), "_minion_death_own_share": (0.0, "")})
    as_own = conditions.minion_recent_events([], {"_minion_deaths": (0.5, "")})
    m_boss, s_boss = fight_ramp.split_recent_mean(*only_boss[:2], 4.0, 10.0, 2.0)
    m_own, s_own = fight_ramp.split_recent_mean(*as_own[:2], 4.0, 10.0, 2.0)
    assert m_boss < m_own and s_boss <= s_own


def _reviving(limit=4.0):
    return models.Skill.of({"name": "Summon Skeletal Warriors", "summon": {"persistent": True, "limit": limit},
                            "group": 1})


def test_own_share_is_one_without_boss_kills():
    assert conditions.minion_death_own_share([_reviving()], None, {})[0] == 1.0


def test_own_share_is_one_less_mech_bs_boss_share(monkeypatch):
    monkeypatch.setattr(models, "minion_death_boss_share", lambda skills, main, stats: 0.75)
    share, how = conditions.minion_death_own_share([_reviving()], None, {})
    assert share == pytest.approx(0.25) and "boss" in how
    monkeypatch.setattr(models, "minion_death_boss_share", lambda skills, main, stats: 0.0)
    assert conditions.minion_death_own_share([_reviving()], None, {}) == (1.0, "")


def test_mech_bs_boss_share_reads_the_boss_table(monkeypatch):
    """(1cf803ad's own test lives in MECH-B's test_mechb93.py, not on main: this one covers the function here)"""
    def deaths(skills, main, stats, sacrifice_only=False):
        boss = sum(v[0] for v in (stats.get(models.MINION_BOSS_KILLS_STAT) or {}).values())
        return 0.1 + boss, ""
    monkeypatch.setattr(models, "minion_deaths", deaths)
    stats = {models.MINION_BOSS_KILLS_STAT: {"Summon Skeletal Warriors": (0.3, "x")}}
    # (TRAIN 166 merge: bbedcb23 ships WITH MECH-B's c1dfa0eb (= MECHB95's c57719e5), whose share reads each kill rate
    # back from minion_deaths' revival cap, k = N rate / (N - T rate); 0.75 was the first reading's 1 - own / total, on
    # ramp1's 3a5415aa body)
    n, t = 4.0, models.revive_seconds([_reviving()])[0]
    def back(rate):
        return n * rate / (n - models.shared_wait_at(n, rate, t) * rate)  # (MECHR60: one timer for all)
    assert models.minion_death_boss_share([_reviving()], None, stats) == pytest.approx(1 - back(0.1) / back(0.4))
    assert models.minion_death_boss_share([_reviving()], None, {}) == 0.0


def test_steady_box_reads_the_boss_kills_as_random():
    """MECHB94's case: 0.2 deaths/s, a 4 s window, no wave reading: all the build's own 80%, all the boss's 55%."""
    own = conditions._minion_died_recently([], {"_minion_deaths": (0.2, "how")})
    boss = conditions._minion_died_recently([], {"_minion_deaths": (0.2, "how"),
                                                 "_minion_death_own_share": (0.0, "")})
    def up(box):
        return float(box[2])
    assert up(own) == pytest.approx(0.8, abs=1e-3)
    assert up(boss) == pytest.approx(1 - math.exp(-0.8), abs=1e-3)
    assert "the boss's hits" in boss[1]


def test_buff_on_death_reads_the_boss_kills_as_random():
    own = conditions._minion_death_uptime({"_minion_deaths": (0.2, "how")}, 1.0, 4.0)
    half = conditions._minion_death_uptime({"_minion_deaths": (0.2, "how"), "_minion_death_own_share": (0.5, "")},
                                           1.0, 4.0)
    assert own[0] == pytest.approx(0.8, abs=1e-3)
    assert half[0] == pytest.approx(1 - 0.6 * math.exp(-0.4), abs=1e-3)  # (0.1/s evenly: 40% off; 0.1/s random)


# --- RAMP8 turn 3: the real fight's kill time can't fall before the uses that make it land (TIME4's 68b6d904a1) ---
def test_no_use_damage_before_it_lands():
    from builder.search import fight_ramp as fr

    pool = 14.5e6
    ts = [0.5 + 2.0 * k for k in range(40)]
    # one use worth twice the pool lands at 0.5 s: the kill is there, not at 0.49 s (the old line through (0, 0))
    assert fr.uses_kill_time(pool, 30e6, ts, 0, 0, 0, 1000.0) == pytest.approx(0.5)
    # normal fights unchanged: many uses, the half-use expectation
    assert fr.uses_kill_time(pool, 0.5e6, ts, 0, 0, 0, 1000.0) == pytest.approx(57.2709, rel=1e-4)
    # uses landing at the fight's first moment that kill: 0 exactly (not the solve's 8.9e-16 floor)
    assert fr.uses_kill_time(pool, 30e6, [0.0 + 2.0 * k for k in range(40)], 0, 0, 0, 1000.0) == 0.0


def test_a_kill_at_the_fight_start_is_read_over_the_uses_own_time(monkeypatch):
    import test_ramp1_fight as t1
    from builder.search import conditions as C
    from builder.search import fight_ramp as fr

    # one use of 30,000 at 1 use a second against a 10,000 pool: the gap's lead lands it at t = 0 (instant kill);
    # before, the factor was pool / steady / ~1e-15; now it is read over the use's own 1 s: plain / 1
    monkeypatch.setattr(C, "boss_pool", lambda name, reading=None: 10_000.0)
    monkeypatch.setattr(fr, "build_gap", lambda name: (5.0, "a long gap"))
    b = t1._UsesBuild(30_000.0, {"Speed": 1.0, "CombinedDPS": 30_000.0, "TotalDPS": 30_000.0})
    notes = fr.main_uses_scale(b)
    factor = b.objective.whole_scales.get(fr.USES_KEY, 1.0)
    assert factor == pytest.approx((10_000.0 / 30_000.0) / 1.0, rel=1e-3)
    assert "a 0 s fight has no DPS" in notes[0]["basis"]
