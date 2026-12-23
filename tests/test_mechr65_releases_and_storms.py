"""MECHR65: 1.0's Perfect Timing skills at the time a use takes (Stormhunt, Perfect Draw, Perfect Squall), the storm Stormhunt
makes, a storm's bolts on one boss, and a side Siege's cooldown for every reader of its uses. Pure: stand-in builds."""

from __future__ import annotations

from types import MethodType, SimpleNamespace

import pytest

from builder.search import assumptions, bosses, conditions, follow_ups, models

BOSS = {"_boss": bosses.DEFAULT}


def _factor(mods):
    return next((1 + m["value"] / 100 for m in mods if m["name"] == "DPS"), 1.0)


# --- Perfect Timing ----------------------------------------------------------------------------------------------------
def test_perfect_squalls_use_pays_its_end():
    """An OVERCOUNT x1.33: Snipe's own end numbers (133% x 2500 permyriad), read for Snipe alone."""
    main = models.Skill("Perfect Squall", 1, attack=True, stat_set="Large Squall")
    level = {models.CHANNEL_END_STAT_10: 133, models.CHANNEL_END_MULT_STAT: 2500, models.CHANNEL_LOCK_STAT: 16}
    mods, _ = models.channel_release_model(main, level, 0.471, 0.471)
    assert _factor(mods) == pytest.approx(1 / 1.3325, abs=1e-3) and mods[0]["hit_cut"] == pytest.approx(1 / 1.3325)
    assert not any(m["name"] == "CooldownDoesNotLimitSkillSpeed" for m in mods)


def test_a_perfect_release_has_no_cooldown():
    """A large UNDERCOUNT: "Failing to Perfectly Time this skill causes it to go on cooldown", PoB held every use to it."""
    main = models.Skill("Stormhunt", 1, attack=True, cooldown=8.0)
    level = {models.CHANNEL_END_STAT_10: 100, models.CHANNEL_LOCK_STAT: 50}
    for speed in (0.1247, 0.7483):  # (PoB's Speed before and after the flag is in: the same answer, so it comes to rest)
        mods, notes = models.channel_release_model(main, level, speed, speed, frozenset(), 0.7483, 8.02)
        assert mods[0]["name"] == "CooldownDoesNotLimitSkillSpeed" and mods[0]["type"] == "FLAG"
        assert _factor(mods) == pytest.approx(0.5, abs=1e-3) and mods[1]["hit_cut"] == pytest.approx(0.5)
    uses = 0.7483 * _factor(mods)
    assert uses / 0.1247 == pytest.approx(3.0, abs=0.01)
    assert "every release missed: one use each 8.02 s" in notes[0]["basis"]


@pytest.mark.parametrize("scored, free", [("Perfect Dash", True), ("Dash", False)])
def test_a_missed_perfect_draw_keeps_its_cooldown(scored, free):
    main = models.Skill("Perfect Draw", 1, attack=True, cooldown=8.0, stat_set=scored)
    assert models.perfect_free(main) is free
    mods, _ = models.channel_release_model(main, {models.CHANNEL_END_STAT_10: 61}, 0.125, 0.125, frozenset(), 1 / 1.5, 8.0)
    assert any(m["name"] == "CooldownDoesNotLimitSkillSpeed" for m in mods) is free
    # free: 1.61 attack times a use; missed: its channel and end (2.4 s) fit inside the 8 s cooldown PoB counts already
    assert [m["value"] for m in mods if m["name"] == "DPS"] == ([pytest.approx(100 * (1 / 1.61 - 1), abs=1e-2)] if free else [])
    triggered = models.Skill("Perfect Draw", 1, attack=True, stat_set="Perfect Dash", triggered=True)
    assert not models.perfect_free(triggered) and not models.perfect_free(models.Skill("Snipe", 1, attack=True))


def test_the_channel_lists_name_every_perfect_timing_skill():
    timed = {"Snipe", "Gathering Storm", "Perfect Strike", "Stormhunt", "Perfect Squall", "Perfect Draw"}
    assert timed < set(models.CHANNEL_RELEASE) and set(conditions.RELEASE_SKILLS) == set(models.CHANNEL_RELEASE)
    assert set(models.RELEASE_ENDS) == set(models.CHANNEL_RELEASE)


def test_a_side_release_takes_its_end_too():
    """An OVERCOUNT of the main's time: a pressed Stormhunt took its channel alone."""
    build = SimpleNamespace(groups=lambda: [])
    rows = [{"index": 1, "name": "Snipe", "speed": 1.0, "castRate": 1.0},
            {"index": 2, "name": "Stormhunt", "speed": 0.1247, "cooldown": 8.02, "castRate": 0.75},
            {"index": 3, "name": "Snipe", "speed": 1.0, "castRate": 1.0, "triggered": True}]
    follow_ups.mark_rows(build, rows, 1)
    assert models.press_action(rows[1]) == pytest.approx(2 / 0.75)
    assert models.FOLLOW_SECONDS not in rows[0] and models.FOLLOW_SECONDS not in rows[2]
    held, how, _ = conditions.side_channel_hold("Stormhunt", rows[1], {models.CHANNEL_END_STAT_10: 100})
    assert held == pytest.approx(1 / 0.75)  # (its channel, not its 8 s cooldown)


# --- storms ------------------------------------------------------------------------------------------------------------
def test_a_storms_every_second_bolt_hits_one_boss():
    """An OVERCOUNT x1.4: a bolt each 0.35 s, the boss hit at most once each 0.5 s: one each 0.7 s, not PoB's 0.5."""
    for name in ("Thunderstorm", "Stormshroud"):
        share, how = models.storm_tick_share(name, 0.5)
        assert share == pytest.approx(0.5 / 0.7) and "every second bolt" in how
    assert models.storm_tick_share("Thunderstorm", 0.0)[0] == 1.0 and models.storm_tick_share("Firestorm", 0.2)[0] == 1.0
    assert models.storm_tick_share("Thunderstorm", 0.9)[0] == 1.0  # (PoB's own time already longer)


def test_a_main_thunderstorm_reads_the_same_bolts():
    main = models.Skill("Thunderstorm", group=3)
    mods, notes = models.lingering_main_model(main, {"Speed": 1.0, "HitTime": 0.5, "Duration": 12.0})
    assert _factor(mods) == pytest.approx(0.5 / 0.7, abs=1e-4) and [n["value"] for n in notes] == ["x0.714"]
    mods, notes = models.lingering_main_model(main, {"Speed": 0.05, "HitTime": 0.5, "Duration": 12.0})
    assert _factor(mods) == pytest.approx(0.6 * 0.5 / 0.7, abs=1e-4) and len(notes) == 2


STORMHUNT = {"index": 2, "enabled": True, "fullDPS": True, "skills": [{"name": "Stormhunt"}, {"name": "Stormshroud"}]}


class Build:
    def __init__(self, speed=0.1247, press=1.0, main=False):
        self.objective = SimpleNamespace(full=True, entry_scales={}, press_scales={} if main else {"Stormhunt": press})
        self.rows = {1: {"speed": speed}, 2: {"speed": 0.864, "time": 0.5, "duration": 8.019, "TotalDPS": 416.19}}
        self.group = {**STORMHUNT, "main": main}

    def groups(self):
        return [self.group]

    def call(self, what, **kw):
        if what == "useRates":
            return {"rates": [{**self.rows[a], "active": a, "index": 2} for a in kw["actives"]]}
        if what == "setRates":
            return {"sets": [{"label": "Stormshroud", "AreaOfEffectRadius": 32, "Duration": 8.019, "HitSpeed": 2.0}]}
        return {"skills": []} if what == "activeSkills" else {"mainSocketGroup": 1}


def _linger(build):
    me = SimpleNamespace(build=build)
    for name in ("side_linger_stay", "linger_child"):
        setattr(me, name, MethodType(getattr(assumptions.Assumptions, name), me))
    return me.side_linger_stay(None, dict(BOSS))


@pytest.mark.parametrize("uses, up", [(0.1247, 1.0), (0.05, 0.05 * 8.019)])
def test_stormshroud_stands_where_you_landed_for_its_time(uses, up):
    """An OVERCOUNT: PoB counts a hit each 0.5 s all fight, wherever the boss goes and however seldom Stormhunt is used."""
    build = Build(uses)
    notes = _linger(build)
    life = min(8.019, 2 / uses)
    want = up * bosses.stay_share(BOSS, 3.2, life)[0] * 0.5 / 0.7
    assert build.objective.entry_scales["Stormshroud"] == pytest.approx(want, rel=1e-3) and want < 0.72
    assert notes[0]["label"].startswith("Stormshroud")


def test_the_makers_press_share_cuts_its_storm_once():
    build = Build(0.1247, press=0.4)
    _linger(build)
    want = build.objective.entry_scales["Stormshroud"]
    me = SimpleNamespace(build=build, entry_cuts={}, entry_cuts_side={}, entry_bases={})
    for name in ("cut_entries", "child_entry_cuts"):
        setattr(me, name, MethodType(getattr(assumptions.Assumptions, name), me))
    me.child_entry_cuts(None)
    assert build.objective.entry_scales["Stormshroud"] == pytest.approx(want)
    assert "Stormshroud" in assumptions.PRESS_RATED_CHILDREN


# --- a side Siege's cooldown -------------------------------------------------------------------------------------------
def test_every_reader_of_a_side_sieges_uses_waits_for_its_use():
    """A small OVERCOUNT: the on-use readers took it once each 5 s cooldown, though the cooldown starts when its use ends."""
    row = {"index": 2, "name": "Siege of Sands", "speed": 0.2, "cooldown": 5.0, "castRate": 1.0}
    build = SimpleNamespace(objective=SimpleNamespace(press_scales={}))
    before = conditions.skill_use_rate(row, models.press_choices(build))[0]
    build.siege_side_plans = {2: {"name": "Siege of Sands", "use": 5.25}}
    after, how, _ = conditions.skill_use_rate(row, models.press_choices(build))
    assert before == pytest.approx(0.2) and after == pytest.approx(1 / 10.25) and "during its 5.25 s use" in how
    held = {**row, models.FOLLOW_WAIT: 5.25}  # (press_model's own row holds the wait already: not twice)
    assert conditions.skill_use_rate(held, models.press_choices(build))[0] == pytest.approx(1 / 10.25)
