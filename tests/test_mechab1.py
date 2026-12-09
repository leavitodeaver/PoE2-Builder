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


def test_brittle_armour_raises_cold_damage_taken_while_fully_broken_under_1_0(monkeypatch):
    """1.0.0 line 1197: "Brittle Armour: Now also has Fully Broken Armour you inflict with Supported Skill also increases
    Cold Damage Taken from Hits"."""
    from builder.search import mecha2

    monkeypatch.setenv("POE2_RULES", "1.0")
    assert mecha2.brittle_main_share({}) == (0.0, "")
    stats = {"_brittle_break": (100, 0.3, "x"), "_break_rate_all": 1000.0, "_break_others": [("Sunder", 250.0, "y")]}
    share, how = mecha2.brittle_main_share(stats)
    assert share == pytest.approx(0.75) and "75%" in how
    mods, notes = mecha2.brittle_cold_mods(share, how)
    assert mods == [models.raw_mod("ColdDamageTaken", "INC", 25 * 0.75, enemy=True, enemy_condition="ArmourFullyBroken",
                                   hit_only=True)]
    assert "1.0.0 line 1197" in notes[0]["confidence"]
    assert mecha2.brittle_main_share({**stats, "_break_others": []})[0] == 1.0
    assert mecha2.brittle_cold_mods(0.0, "") == ([], [])


def test_brittle_armour_adds_no_cold_damage_taken_under_0_5(monkeypatch):
    from builder.search import mecha2

    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mecha2.brittle_cold_mods(1.0, "x") == ([], [])
