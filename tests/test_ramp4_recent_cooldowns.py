"""RAMP4 (the manager's ruling 3, 1 Dec 2026): Uhtred's Constellation's 'different cooldown skills used in the last 8 s'
and Emergency Reload's 'reloaded Recently' read family 10's real-fight timeline (fight_ramp.record_first_use /
cooldown_recent_share), not the steady share from the first second. Pure: no PoB."""
import pytest

from builder.search import fight_ramp, models
from builder.search.models import Skill

STAT = "support_uhtred_damage_+%_final_per_different_cooldown_skill_in_last_8_seconds"


def test_family_10_records_first_uses_ready_and_precast():
    fight = {"seconds": 10.0, "precast": {3}, "gap": 2.0}
    fight_ramp.press_fight_factor({"index": 2, "name": "Infernal Cry", "cooldown": 8.0, "repeats": 1}, 0.125, 0.8, fight)
    fight_ramp.press_fight_factor({"index": 3, "name": "Buff", "cooldown": 10.0, "repeats": 1}, 0.1, 0.5, fight)
    fight_ramp.press_fight_factor({"index": 4, "name": "Spam", "cooldown": 0.0}, 2.0, 0.5, fight)  # (no cooldown)
    assert fight["first"] == {"Infernal Cry": (0.8, 8.0), "Buff": (0.0, 10.0)}


def test_time_mean_counts_from_the_first_use_not_the_first_second():
    fight = {"seconds": 4.0, "first": {"Infernal Cry": (1.0, 8.0)}}
    share, how = fight_ramp.cooldown_recent_share(fight, "Infernal Cry", 8.0, 8.0)
    assert share == pytest.approx(3.0 / 4.0)  # (steady: min(1, 8 / 8) = 1 from the first second: the overcount)
    assert "1.00 s" in how
    assert fight_ramp.cooldown_recent_share(None, "Infernal Cry", 8.0, 8.0) is None  # (no fight: the steady share)
    long = {"seconds": 100.0, "first": {"Frost Wall": (0.5, 16.0)}}
    assert fight_ramp.cooldown_recent_share(long, "Frost Wall", 16.0, 8.0)[0] == pytest.approx(
        fight_ramp.periodic_cover_mean(1 / 16, 8.0, 100.0, 0.5))


def test_at_the_supported_skills_uses_the_others_are_pressed_first():
    fight = {"seconds": 30.0, "first": {"Frost Wall": (0.6, 16.0)}}
    # supported side skill used at 0.5, 12.5, 24.5: Frost Wall's uses 0.6, 16.6: covered at 0.5 (pressed before it,
    # the play), 12.5 (11.9 s after 0.6: no), 24.5 (7.9 s after 16.6: yes)
    share, _ = fight_ramp.cooldown_recent_share(fight, "Frost Wall", 16.0, 8.0, [0.5, 12.5, 24.5])
    assert share == pytest.approx(2 / 3)


def test_uhtred_main_reads_the_real_fight_and_marks_the_steady_row():
    main = Skill("Shield Charge", 1, attack=True, cooldown=6, support_stats={STAT: 8})
    cry = Skill("Infernal Cry", 2, cooldown=8)
    wall = Skill("Frost Wall", 3, spell=True, cooldown=16)
    steady, *_ = models.cooldown_skills_share(main, {"_skills": [main, cry, wall]}, main)
    assert steady == pytest.approx(2.5)
    fight = {"seconds": 2.0, "first": {"Infernal Cry": (1.0, 8.0), "Frost Wall": (0.5, 16.0)}}
    real, why, _ = models.cooldown_skills_share(main, {"_skills": [main, cry, wall], "_fight": fight}, main)
    assert real == pytest.approx(1 + 0.5 + 0.75)  # (a 2 s fight: the cry up from 1.0 s, the wall from 0.5 s)
    assert fight["recent_moved"] is True and "real fight" in why and "2.50" in why  # (RAMP5: read by Assumptions)
    long = {"seconds": 1800.0, "first": {"Infernal Cry": (1.0, 8.0), "Frost Wall": (0.5, 16.0)}}
    assert models.cooldown_skills_share(main, {"_skills": [main, cry, wall], "_fight": long}, main)[0] == pytest.approx(
        2.5, abs=0.002)  # (a long fight: the steady count)


def test_uhtred_on_a_side_skill_reads_at_its_own_uses():
    main = Skill("Lightning Arrow", 1, attack=True)
    side = Skill("Shield Charge", 2, attack=True, cooldown=6, support_stats={STAT: 8})
    wall = Skill("Frost Wall", 3, spell=True, cooldown=16)
    fight = {"seconds": 5.0, "first": {"Shield Charge": (0.5, 6.0), "Frost Wall": (0.6, 16.0)}}
    real, *_ = models.cooldown_skills_share(side, {"_skills": [main, side, wall], "_fight": fight}, main)
    assert real == pytest.approx(2.0)  # (one use in 5 s, the wall pressed before it: counted)


class _Build:
    def __init__(self, fight):
        self.press_fight_ctx = fight

    def call(self, name, **kw):
        assert name == "useRates"
        return {"rates": [{"index": 5, "name": models.EMERGENCY_RELOAD, "cooldown": 8.0}]}


def test_emergency_reload_reads_the_same_timeline():
    from builder.search.assumptions import Assumptions

    found = [Skill(models.EMERGENCY_RELOAD, 5, cooldown=8.0)]
    a = object.__new__(Assumptions)
    a.build = _Build(None)
    assert a.own_reload_share(found)[0] == pytest.approx(0.5)  # (steady: 4 s of each 8)
    fight = {"seconds": 3.0, "first": {models.EMERGENCY_RELOAD: (0.0, 8.0)}}  # (cast during the arrival gap)
    a.build = _Build(fight)
    share, how = a.own_reload_share(found)
    assert share == pytest.approx(1.0) and a.build.recent_fight_moved and "sustained row" in how  # (RAMP5)
