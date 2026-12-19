"""MECHR42: the main skill's "recover_%_maximum_life_on_cull" is in PoB's LifeOnKill (SkillStatMap 556, BASE PercentStat
Life, on every kill) AND read by recovery.cull_income at the Culls: recovery.on_kill takes it out of PoB's sum (real PoB
POE2T34658: Boneshatter + Life Drain, LifeOnKill 158 = 12% of 1,309 Life, counted on Kill and on Cull before)."""
from builder.search import recovery


def _kill(stats, **kw):
    income = recovery.Income()
    recovery.on_kill(income, stats, [], 2.0, **kw)
    return income.rates.get("LifeOnKillRecovery", 0.0)


def test_the_cull_stat_is_left_to_the_cull_reader():
    stats = {"Life": 1000.0, "LifeOnKill": 120.0, "Mana": 100.0, "ManaOnKill": 0.0}
    assert _kill(stats) == 240.0  # (before: PoB's 120 a kill, the Cull's 12% too)
    assert _kill(stats, cull_life_pct=12.0) == 0.0


def test_other_life_on_kill_stays():
    stats = {"Life": 1000.0, "LifeOnKill": 150.0, "Mana": 100.0, "ManaOnKill": 0.0}
    assert _kill(stats, cull_life_pct=12.0) == 60.0  # (30 a kill of other sources, x 2 kills/s)
