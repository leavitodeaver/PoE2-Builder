"""MECHR51 row 4 (RESEARCH131 Q3): a Cyclone Sustains every 600% of its attack time, not every attack (models.SUSTAIN_STAT)."""
from builder.search import models


def _cyclone(level_stats):
    return models.Skill("Cyclone", 1, False, True, True, level_stats=level_stats)


def test_the_sustain_stat_is_read_for_every_use_kind():
    for stat in ("main_channelling_action_sustains_every_%_of_cast_time",
                 "main_channelling_action_sustains_every_%_of_attack_time",
                 "active_skill_sustains_every_%_of_use_time"):
        assert models.SUSTAIN_STAT.search(stat)
    assert models.SUSTAIN_EVERY["Cyclone"] == 600.0 and models.SUSTAIN_EVERY["Arctic Cyclone"] == 600.0


def test_a_cyclone_reads_one_sustain_per_six_attacks():
    stats = {"Speed": 6.0}
    by_stat = _cyclone({"main_channelling_action_sustains_every_%_of_attack_time": 600})
    share, why, _ = models.cadence_sustained(by_stat, stats, by_stat, 0.0)
    assert "1.00 Sustains/s" in why and "own stat" in why
    by_name = _cyclone({})
    assert "1.00 Sustains/s" in models.cadence_sustained(by_name, stats, by_name, 0.0)[1]
