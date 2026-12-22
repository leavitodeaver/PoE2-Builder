"""MECHR65 row 1's class: skills whose use leaves something that hits for a while and counted one hit a use: Fragments of
the Past's volcano (one group every 0.5 s) and Perfect Squall's Large Squall (a hit each 0.66 s while it crosses the boss)."""

from __future__ import annotations

from types import MethodType, SimpleNamespace

import pytest

from builder.search import assumptions, bosses, conditions, models

BOSS = {"_boss": bosses.DEFAULT}


# --- the volcano -----------------------------------------------------------------------------------------------------
def test_a_volcanos_groups_are_its_triggers_and_the_eruption():
    assert models.volcano_groups(0.05, 8.0) == pytest.approx((16.0, 17.0))  # (cast every 20 s: it stands its 8 s)
    assert models.volcano_groups(0.0, 8.0) == pytest.approx((16.0, 17.0))  # (uses not read: its whole life)


def test_a_recast_replaces_the_volcano_before_its_time():
    triggers, groups = models.volcano_groups(0.5, 8.0)  # (a new one every 2 s: 4 triggers, then the eruption)
    assert (triggers, groups) == pytest.approx((4.0, 5.0))
    fast = models.volcano_groups(1.0, 8.0)[1]
    assert 1.0 * fast < 2 * 0.5 * groups  # (recasting twice as often is less than twice the groups)


VOLCANO = {"index": 2, "fullDPS": True, "skills": [{"name": models.FRAGMENTS_OF_THE_PAST},
                                                    {"name": models.ICE_TIPPED_FRAGMENT}]}
MAIN = {"index": 1, "main": True, "fullDPS": True, "skills": [{"name": "Boneshatter"}]}


class Build:
    """A stand-in bridge: the volcano pressed beside Boneshatter; PoB rates its Ice Fragments 0.8 a second at 200 DPS."""

    def __init__(self, press, ward=None, dps=200.0, speed=0.8, maker=0.8):
        self.objective = SimpleNamespace(press_scales={models.FRAGMENTS_OF_THE_PAST: press}, entry_scales={}, full=True)
        self.ward_sustain = ward or {}
        self.ctx = SimpleNamespace(gems={}, request=None)
        self.rows = {1: {"speed": maker, "duration": 8.0, "TotalDPS": 90.0}, 2: {"speed": speed, "TotalDPS": dps}}
        self.entries = [{"name": models.ICE_TIPPED_FRAGMENT, "dps": dps, "count": 1}]

    def groups(self):
        return [MAIN, VOLCANO]

    def call(self, what, **kw):
        if what == "useRates":
            return {"rates": [dict(self.rows[kw["actives"][0]])]}
        if what == "activeSkills":
            return {"skills": []}
        if what == "groups":
            return {"mainSocketGroup": 1, "groups": self.groups()}
        if what == "setRates":
            return {"sets": [{"label": models.ICE_TIPPED_FRAGMENT, "ProjectileCount": 3, "AreaOfEffectRadius": 15}]}
        if what == "stats":
            return {"SkillDPS": self.entries}
        raise KeyError(what)


def _cut(build):
    me = SimpleNamespace(build=build, entry_cuts=None, entry_side_cuts=None)
    for name in ("fragment_child_cut", "cut_entries", "child_entry_cuts"):
        setattr(me, name, MethodType(getattr(assumptions.Assumptions, name), me))
    notes = me.child_entry_cuts(None)
    return build.objective.entry_scales.get(models.ICE_TIPPED_FRAGMENT, 1.0), build.fragment_hits[2], notes


def test_the_volcanos_fragments_are_raised_to_their_real_rate():
    # pressed 0.125 a second: one volcano always up, 17 groups each: 2.1 hits a second against PoB's 0.8
    scale, hits, notes = _cut(Build(0.125 / 0.8))
    assert hits == pytest.approx(0.125 * 17, rel=0.15) and hits > 0.8
    assert scale == pytest.approx(hits / 0.8)
    assert "raised to it" in notes[0]["value"]


def test_the_switch_keeps_the_old_reading(monkeypatch):
    monkeypatch.setattr(models, "FRAGMENT_RAISE", False)
    scale, _, notes = _cut(Build(0.125 / 0.8))
    assert scale == 1.0 and "kept at PoB's" in notes[0]["value"]


def test_a_volcano_never_pressed_makes_no_fragments():
    build = Build(0.0)
    me = SimpleNamespace(build=build, entry_cuts=None, entry_side_cuts=None)
    for name in ("fragment_child_cut", "cut_entries", "child_entry_cuts"):
        setattr(me, name, MethodType(getattr(assumptions.Assumptions, name), me))
    me.child_entry_cuts(None)
    assert build.objective.entry_scales[models.ICE_TIPPED_FRAGMENT] == 0.0


def test_a_ward_short_volcano_still_fires_its_whole_life():
    ward = {"_share": 0.5, models.FRAGMENTS_OF_THE_PAST: 1.0}
    scale, hits, _ = _cut(Build(0.05 / 0.8, ward))  # (its press scale, 0.05 uses a second, is the shorter one)
    assert hits == pytest.approx(0.05 * 17, rel=0.15)
    paid, paid_hits, _ = _cut(Build(1.0, {**ward, "_share": 0.05}))  # (the Ward pays 5% of PoB's 0.8 a second)
    assert paid_hits == pytest.approx(0.04 * 17, rel=0.15) and paid == pytest.approx(paid_hits / 0.8)
    assert paid > 0.05  # (before: the fragments cut to the Ward's share of PoB's one a use)


def test_a_slow_volcano_is_still_cut_below_pobs_rate():
    scale, hits, _ = _cut(Build(0.02 / 0.8))  # (0.02 x 17 = 0.34 a second against 0.8)
    assert scale == pytest.approx(hits / 0.8) and scale < 1


# --- Perfect Squall --------------------------------------------------------------------------------------------------
SEEN = {"Duration": 3.0, "ProjectileSpeedMod": 0.4, "AreaOfEffectRadiusMetres": 1.5}


def test_the_large_squall_hits_every_interval_it_is_on_the_boss():
    hits, on, speed = models.squall_pass_hits(SEEN, 2.0, 0.5)  # (1.2 m/s, reach 2 m: on the boss from 0 to 3 s)
    assert speed == pytest.approx(1.2) and on == pytest.approx(3.0)
    assert hits == int(3.0 / 0.66) + 1
    far, far_on, _ = models.squall_pass_hits(SEEN, 4.0, 0.5)  # (arrives at 1.67 s, dies at 3 s)
    assert far_on == pytest.approx(3.0 - 2.0 / 1.2) and far == 3


def test_a_squall_that_dies_short_of_the_boss_keeps_pobs_one_hit():
    assert models.squall_pass_hits(SEEN, 9.0, 0.5)[0] == 1.0
    main = models.Skill(models.SQUALL_SKILL, 1, attack=True)
    mods, notes = models.squall_pass_model(main, models.SQUALL_LARGE, SEEN, 9.0, "9 m", BOSS)
    assert mods == [] and "1 hit a release" in notes[0]["value"] and "beside the boss" in notes[0]["play"]


def test_a_perfect_squall_build_also_tries_close_range():
    bow = {"Attack", "Projectile"}
    assert conditions.distance_candidates([], bow, skill=models.SQUALL_SKILL) == [conditions.RANGED_DISTANCE,
                                                                                   conditions.MELEE_DISTANCE]
    assert conditions.distance_candidates([], bow, skill="Snipe") == []


def test_the_repeat_hits_are_a_damage_line_on_the_large_squall_alone(monkeypatch):
    main = models.Skill(models.SQUALL_SKILL, 1, attack=True)
    mods, notes = models.squall_pass_model(main, models.SQUALL_LARGE, SEEN, 2.0, "2 m", BOSS)
    edge = bosses.hit_radius(BOSS)[0]
    still, on, _ = models.squall_pass_hits(SEEN, 2.0, edge)
    hits = 1 + (still - 1) * bosses.stay_share(BOSS, 1.5, on)[0]
    assert len(mods) == 1 and mods[0]["name"] == "DPS" and mods[0]["skill"] == models.SQUALL_SKILL
    assert mods[0]["value"] == pytest.approx(100 * (hits - 1), rel=1e-3) and 1 < hits <= still
    assert "LOW" in notes[0]["confidence"]
    assert models.squall_pass_model(main, "Arrow", SEEN, 2.0, "2 m", BOSS) == ([], [])
    assert models.squall_pass_model(models.Skill("Gale", 1, attack=True), models.SQUALL_LARGE, SEEN, 2.0, "2 m",
                                    BOSS) == ([], [])
    monkeypatch.setattr(models, "SQUALL_PASS", False)
    assert models.squall_pass_model(main, models.SQUALL_LARGE, SEEN, 2.0, "2 m", BOSS) == ([], [])
