"""MECH121 item 2 (MECHC76's note via the manager 30 Nov ~01:10): a Boneshatter / Wing Blast main skill's own hits start
no Heavy Stun in every Heavy Stun reader (models.OWN_STUN_ZERO, carried by dazed_stats), not only in Conditions.evidence
and MECH-C's own_stun_cut readers. Pure Python."""
import pytest

from builder.search import models

BASE = {"HeavyStunBuildupAvg": 20.0, "Speed": 2.0, "HitChance": 100.0, "PhysicalHitAverage": 100.0,
        "_boss": "Arbiter of Ash"}


def test_the_marker_zeroes_only_the_main_skills_own_buildup():
    assert models.own_stun_per_hit(BASE) == pytest.approx(0.2)
    assert models.own_stun_per_hit({**BASE, models.OWN_STUN_ZERO: True}) == 0.0
    assert models.own_stun_per_hit({**BASE, models.OWN_STUN_ZERO: False}) == pytest.approx(0.2)


def test_heavy_stun_rate_under_the_marker_reads_the_other_skills_alone():
    marked = {**BASE, models.OWN_STUN_ZERO: True}
    assert models.heavy_stun_rate(marked)[0] == 0.0
    others = {"HeavyStun": 0.05, "how": "x"}
    # (the other skills' buildup still fills the bar, exactly as with no own buildup at all)
    assert models.heavy_stun_rate({**marked, "_buildup_others": others})[0] == pytest.approx(
        models.heavy_stun_rate({**BASE, "HeavyStunBuildupAvg": 0.0, "_buildup_others": others})[0])
    assert models.heavy_stun_rate(BASE)[0] > models.heavy_stun_rate({**marked, "_buildup_others": others})[0] > 0


class Main:
    def __init__(self, names, active=1):
        self.group = {"skills": [{"name": n} for n in names], "mainActiveSkill": active} if names else None

    def main_group(self):
        return self.group


def test_main_stun_set_reads_the_main_groups_active_skill():
    assert models.main_stun_set(Main(["Boneshatter"]))
    assert models.main_stun_set(Main(["Wing Blast"]))
    assert not models.main_stun_set(Main(["Rolling Slam"]))
    assert not models.main_stun_set(Main(["Rolling Slam", "Boneshatter"], active=1))
    assert models.main_stun_set(Main(["Rolling Slam", "Boneshatter"], active=2))
    assert not models.main_stun_set(Main([]))
    assert not models.main_stun_set(object())  # (no main group to read)
