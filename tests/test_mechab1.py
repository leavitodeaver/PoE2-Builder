"""R10 MECHAB1: the second MECH-A worker's 1.0 rows (scratch/manager/r10/queues/MECHA2.tsv), pure tests, 1.0 and 0.5."""
import pytest

from builder.search import conditions, models


def test_cold_exposure_fires_on_the_main_skills_freezes_under_1_0(monkeypatch):
    """1.0.0 line 1208: "Cold Exposure: Now grants Supported Skills inflict Exposure for 8 seconds on inflicting Freeze
    (previously on Critical Hit with Cold Damage)"."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "ColdHitAverage": 100, "FreezeBuildupAvg": 10,
             "_exposure_supports": {"inflict_exposure_for_x_ms_on_cold_crit": 8000}}
    rate = models.buildup_rate(stats, "Freeze")
    assert rate > 0
    (up, how), = conditions._exposure_support_sources(stats)
    assert up == pytest.approx(min(1.0, rate * 8)) and "Freezes of the boss" in how
    # crits with Cold damage but no Freeze buildup: nothing under 1.0
    (up, how), = conditions._exposure_support_sources({**stats, "FreezeBuildupAvg": 0})
    assert up == 0.0 and "builds no Freeze" in how
    # the other groups' buildup on the one bar is theirs: the main skill's share of the fill only
    shared = {**stats, "_buildup_others": {"Freeze": models.hits_per_second(stats) * 0.10}}
    assert conditions.own_freeze_rate(shared)[0] == pytest.approx(models.buildup_rate(shared, "Freeze") / 2)
    # the guessed 1.0 stat id reads the same way
    new = {**stats, "_exposure_supports": {"inflict_exposure_for_x_ms_on_freeze": 8000}}
    assert conditions._exposure_support_sources(new)[0][0] == pytest.approx(min(1.0, rate * 8))
    # on a side skill: 0, labelled
    side = {"_side_rows": [{"index": 3, "name": "Frost Bomb", "hits": 1.0, "crits": 0.5, "types": ["Cold"], "how": "x"}],
            "_exposure_side": [("Frost Bomb", 3, {"inflict_exposure_for_x_ms_on_cold_crit": 8000})]}
    (up, how), = conditions._exposure_support_sources(side)
    assert up == 0.0 and "GAP" in how


def test_cold_exposure_keeps_its_cold_crit_trigger_under_0_5(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 5, "ColdHitAverage": 100, "FreezeBuildupAvg": 0,
             "_exposure_supports": {"inflict_exposure_for_x_ms_on_cold_crit": 8000}}
    (up, how), = conditions._exposure_support_sources(stats)
    assert up == pytest.approx(min(1.0, models.crits_per_second(stats) * 8)) and "crits with Cold Damage" in how
