"""MECHD16: coverage templates of MECH-D's slices (pure: no PoB engine)."""
import pytest

from builder.ledger import coverage
from builder.search import models

BELLS = {models.REPEAT_STAT: 2050}


def test_bell_shockwaves_at_the_bell_rate_capped_by_your_hits():
    rate, how = models.bell_crush_rate(BELLS, 1.0, 3.0, 15.0, 1.0)
    near = models.bells_reaching(1.5, 1.0)  # (U508: the share of the bells round you that lies by the boss)
    assert rate == pytest.approx(near / 2.05) and "crushing_blow" in how and 0.7 < near < 0.9
    assert models.bell_crush_rate(BELLS, 1.5, 3.0, 15.0, 1.0)[0] == pytest.approx(near * 1.5 / 2.05)  # Cooldown Recovery
    assert models.bell_crush_rate(BELLS, 1.0, 0.2, 15.0, 1.0)[0] == pytest.approx(near * 0.2)  # too few Hits


def test_bell_shockwaves_less_devoured_out_of_reach_or_no_hits():
    assert models.bell_crush_rate(BELLS, 1.0, 3.0, 15.0, 1.0, eaten=0.3)[0] == pytest.approx(models.bells_reaching(1.5, 1.0) * (1 / 2.05 - 0.3))
    rate, how = models.bell_crush_rate(BELLS, 1.0, 3.0, 80.0, 1.0)
    assert rate == 0.0 and "beyond" in how
    assert models.bell_crush_rate(BELLS, 1.0, 0.0, 15.0, 1.0)[0] == 0.0
    assert models.bell_crush_rate({}, 1.0, 3.0, 15.0, 1.0) == (0.0, "")


def test_add_primed_stun_joins_the_side_crushing_blows():
    assert models.add_primed_stun(None, 0.0, "") is None
    assert models.add_primed_stun((0.2, "Boneshatter"), 0.0, "") == (0.2, "Boneshatter")
    rate, how = models.add_primed_stun(None, 0.4, "Hollow Focus x")
    assert rate == 0.4 and "Crushing Blows" in how
    rate, how = models.add_primed_stun((0.2, "Boneshatter 0.2 uses/s"), 0.4, "Hollow Focus x")
    assert rate == pytest.approx(0.6) and how.startswith("Hollow Focus x + Boneshatter")


@pytest.mark.parametrize("stat, skill", [
    ("crushing_blow", "Hollow Focus"),
    ("use_time_+_ms_if_shapeshift_required", "Maul"),
    ("use_time_+_ms_if_shapeshift_required", "Furious Slam"),
    ("gain_X_guard_on_stun_per_10_strength", "Vanguard I"),
    ("gain_X_guard_on_stun_per_10_strength", "Vanguard II"),
    ("unleash_meteor_time_till_impact_ms", "Meteor"),
    ("shield_wall_maximum_life", "Shield Wall"),
    ("tornado_hinder", "Elemental Storm"),
    ("spells_chance_to_hinder_on_hit_%", "Briarpatch"),
])
def test_mechd16_model_entries_cover_their_stats(stat, skill):
    found = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert found is not None and found[0] == "model"


class _Build:
    def __init__(self, gems, skills, bell_charges=None):
        self._gems, self._skills = gems, skills
        self.bell_charges = bell_charges or {}

    def call(self, what, **kw):
        if what == "groups":
            return {"groups": [{"index": 1, "enabled": True, "gems": [{"name": n} for n in self._gems]}]}
        assert what == "activeSkills" and kw.get("levelStats") == [models.HOLLOW_FOCUS]
        return {"skills": self._skills}


def _bell_crush(build, stats):
    from builder.search import conditions

    me = type("C", (), {"build": build})()
    return conditions.Conditions._bell_crush(me, {"_main_types": {"Melee"}, **stats}, [])


def test_conditions_reads_hollow_focus_bells_from_the_build():
    skill = {"name": models.HOLLOW_FOCUS, "levelStats": BELLS, "cooldownRecovery": 1.25}
    rate, how = _bell_crush(_Build([models.HOLLOW_FOCUS, "Boneshatter"], [skill]), {"Speed": 2.0, "HitChance": 90.0})
    near = models.bells_reaching(2.0, models.bosses.hit_radius({})[0])  # (U508: beside the boss, the share of the bells round you by him)
    assert rate == pytest.approx(near * 1.25 / 2.05) and "Hollow Focus" in how
    eaten = _Build([models.HOLLOW_FOCUS], [skill], {"Devour": (0.2, "x"), "Killing Palm": (0.1, "y")})
    assert _bell_crush(eaten, {"Speed": 2.0})[0] == pytest.approx(near * (1.25 / 2.05 - 0.2))  # Killing Palm's strike is a Hit
    assert _bell_crush(_Build(["Boneshatter"], [skill]), {"Speed": 2.0}) == (0.0, "")


def test_shapeshift_use_time_slows_the_uses_after_each_shift_back():
    mods, notes = models.shapeshift_use_mods("Maul", 0.3, 0.5, 2.0, "Fireball 0.5/s")
    factor = 1 / (1 + 0.5 * 0.3)
    assert mods == [models.line("1% more Attack Speed", 100 * (factor - 1), skill="Maul")]
    assert f"x{factor:.3f}" in notes[0]["value"]
    mods, _ = models.shapeshift_use_mods("Furious Slam", 0.4, 5.0, 1.0, "x")  # at most one shift a use
    assert mods[0]["scale"] == pytest.approx(100 * (1 / 1.4 - 1), abs=1e-3)


def test_shapeshift_use_time_none_without_shifts():
    mods, notes = models.shapeshift_use_mods("Maul", 0.3, 0.0, 2.0, "no presses")
    assert mods == [] and notes[0]["value"] == "0"


def test_meteor_trigger_rate_x_the_boss_still_under_it():
    from builder.search import bosses

    stats = {"_boss": bosses.DEFAULT}
    mods = models.apocalypse_model(1.0, "toy")[0]
    out, notes = models.meteor_landing(mods, stats, 2.0, 1.6)
    still = bosses.still_there(stats, 1.6, 2.0)[0]
    assert 0 < still < 1 and notes and f"x{still:.3f}" == notes[0]["value"]
    rate = {(m["skill"], m["key"]): m["value"] for m in mods}
    got = {(m["skill"], m["key"]): m["value"] for m in out}
    assert got[("Meteor", "triggerRate")] == pytest.approx(rate[("Meteor", "triggerRate")] * still, abs=1e-3)
    assert got[("Hailstorm", "triggerRate")] == rate[("Hailstorm", "triggerRate")]
    assert models.meteor_landing(mods, stats, 0.0, 1.6) == (mods, [])  # no fall, nothing changes


def test_shield_wall_segment_life_takes_several_boss_uses():
    rate, how = models.wall_boss_breaks(0.5, "uses", 12714, 3000, "x")
    assert rate == pytest.approx(0.5 / 5) and "5 use(s)" in how
    assert models.wall_boss_breaks(0.5, "uses", 1000, 3000)[0] == 0.5  # one use breaks it
    assert models.wall_boss_breaks(0.5, "uses", 0, 3000) == (0.5, "uses")  # unread: as before


def test_boss_use_damage_per_preset_and_worst_case():
    from builder.search import bosses

    real = {n: models.boss_use_damage(n)[0] for n in bosses.REAL}
    assert all(v > 0 for v in real.values())
    worst, whose = models.boss_use_damage(bosses.WORST)
    assert worst == max(real.values()) and "hardest-hitting" in whose


class _HinderBuild:
    def __init__(self, skills, rates=None):
        self._skills, self._rates = skills, rates or {}

    def call(self, what, **kw):
        if what == "groups":
            return {"mainSocketGroup": 1, "groups": []}
        if what == "useRates":  # (MECHD22: the storm's duration and radius)
            return {"rates": [self._rates[i] for i in kw.get("indices") or () if i in self._rates]}
        assert what == "activeSkills"
        return {"skills": self._skills}


def _hinder(skills, side_rows, main="Fireball", rates=None, stats=None):
    from builder.search import conditions

    me = conditions.Conditions.__new__(conditions.Conditions)
    me.build, me.main_skill = _HinderBuild(skills, rates), main
    return conditions.Conditions._storm_hinder(  # (TRAIN 170 merge: renamed)
        me, stats or {"Speed": 1.0}, {"Spell"}, [], side_rows)


def test_elemental_storm_hinders_the_boss_while_inside():
    from builder.search import conditions

    storm = {"name": "Elemental Storm", "group": 3,
             "levelStats": {conditions.HINDER_STORM_STAT: 1, conditions.HINDER_STORM_INTERVAL: 250}}
    up, how = _hinder([storm], [{"index": 3, "name": "Elemental Storm", "hits": 2.0, "how": "toy"}])
    assert up == pytest.approx(0.5) and "inside a storm" in how  # (no storm duration read: one pulse a storm)
    assert _hinder([storm], []) is None  # no pulses read on the boss: none


def test_briarpatch_quality_hinders_on_hit_and_others_carry_none():
    from builder.search import conditions

    briar = {"name": "Briarpatch", "group": 2, "levelStats": {conditions.HINDER_HIT_STAT: 5.0}}
    up, how = _hinder([briar], [{"index": 2, "name": "Briarpatch", "hits": 1.0, "how": "toy"}])
    assert up == pytest.approx(1 - conditions.periodic_absent(0.05, 4.0)) and "Hinder on Hit" in how
    assert _hinder([{"name": "Fireball", "group": 1, "levelStats": {}}], []) is None
