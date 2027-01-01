"""(FIX3, U443 and U841) Lunar Blessing (27643583, WolfLunarBlessingPlayer: "Spends all Rage to extend the Buff's duration", 5 s +
0.2 s per Rage, 22 s cooldown, a Warcry): as long as the build's own Rage makes it, and no cooldown with Warcaller's Bellow."""
from types import SimpleNamespace

import pytest

from builder.preview import rules10
from builder.search import conditions, models

STATS = {"base_skill_effect_duration": 5000, "skill_lunar_blessing_extend_buff_by_X_ms_per_rage": 200}


def blessing(**more):
    return models.Skill("Lunar Blessing", cooldown=22.0, cooldown_recovery=1.0, level_stats=STATS, **more)


def held(regen, uses, free=None, most=30, **more):
    stats = {"MaximumRage": most, "RageRegenRecovery": regen, "_lunar_uses": (uses, "stub", free), **more}
    found = conditions.rage_held([], stats)
    return found[0], stats[models.LUNAR_RAGE_KEY]


def test_no_rage_in_the_build_makes_it_five_seconds():
    full = {"MaximumRage": 30}
    assert models.lunar_blessing_uptime(blessing(), full)[0] == pytest.approx(11 / 22)  # (not read: as before)
    up, why, _ = models.lunar_blessing_uptime(blessing(), {**full, models.LUNAR_RAGE_KEY: (0.0, 1 / 23, "stub")})
    assert up == pytest.approx(5 / 22) and "0 Rage" in why
    up, _, _ = models.lunar_blessing_uptime(blessing(), {**full, models.LUNAR_RAGE_KEY: (20.0, 1 / 23, "stub")})
    assert up == pytest.approx(9 / 22)


def test_the_bridge_gets_the_same_seconds():
    fn, args = models.UPTIME_INPUTS["lunar_blessing"](blessing(), {models.LUNAR_RAGE_KEY: (20.0, 1 / 23, "stub")})
    assert fn == "lunarBlessing" and args == pytest.approx({"duration": 9.0, "perRage": 0.0, "cooldown": 22.0})
    assert models.UPTIME_INPUTS["lunar_blessing"](blessing(), {})[1] == pytest.approx(
        {"duration": 5.0, "perRage": 0.2, "cooldown": 22.0})


def test_each_blessing_spends_all_rage_and_it_builds_again():
    plain = conditions.rage_held([], {"MaximumRage": 30, "RageRegenRecovery": 3.0})[0]
    assert plain == 30
    mean, spent = held(3.0, 1 / 20)  # 10 s to fill, 10 s full, then all spent
    assert mean == pytest.approx(30 * (20 - 5) / 20, abs=1) and spent[0] == pytest.approx(30)
    mean, spent = held(1.0, 1 / 20)  # never full: 20 Rage at each
    assert spent[0] == pytest.approx(20) and mean == pytest.approx(10, abs=1)
    mean, spent = held(0.0, 1 / 20)
    assert mean == 0 and spent is None  # (no source of Rage at all: the build's reading is then 0, as published)


def test_without_a_cooldown_it_is_up_all_fight_and_cast_as_it_ends():
    skill = blessing(no_cooldown=True)
    for rage in (0.0, 12.0, 30.0):
        assert models.lunar_blessing_uptime(skill, {"MaximumRage": 30, models.LUNAR_RAGE_KEY: (rage, 0.1, "x")})[0] == 1.0
    assert models.UPTIME_INPUTS["lunar_blessing"](skill, {})[1]["cooldown"] == 0.0
    # 1 Rage a second: 5 s + 0.2 s x the Rage of its own seconds = 6.25 s, 6.25 Rage at each
    mean, spent = held(1.0, 1 / 5, free=(5.0, 0.2))
    assert 1 / spent[1] == pytest.approx(6.25) and spent[0] == pytest.approx(6.25) and mean == pytest.approx(3, abs=1)
    # 10 Rage a second: the full 30 each time, 11 s
    mean, spent = held(10.0, 1 / 5, free=(5.0, 0.2))
    assert 1 / spent[1] == pytest.approx(11.0) and spent[0] == pytest.approx(30)


def test_the_build_s_own_uses_and_the_switch(monkeypatch):
    raw = {"name": "Lunar Blessing", "cooldown": 22.0, "cooldownRecovery": 1.0, "levelStats": STATS, "noCooldown": True}
    row = {"cooldown": 0, "duration": 5.0, "castRate": 1.0, "speed": 1.0, "warcry": True}

    def call(name, **args):
        if name == "groups":
            return {"groups": [{"index": 3, "enabled": True, "skills": [{"name": "Moonbeam", "triggered": True},
                                                                        {"name": "Lunar Blessing"}]}]}
        if name == "activeSkills":
            return {"skills": [raw]}
        assert name == "useRates" and args == {"indices": [3], "actives": [2]}
        return {"rates": [row]}

    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    me = SimpleNamespace(build=SimpleNamespace(call=call))
    uses, how, free = conditions.Conditions._lunar_uses(me, {"_buff_expiry": (1.25, "slower")})
    assert uses == pytest.approx(0.2) and free == pytest.approx((6.25, 0.25)) and "no cooldown" in how
    raw["noCooldown"], row["cooldown"] = None, 22.0
    uses, _, free = conditions.Conditions._lunar_uses(me, {})
    assert free is None and uses == pytest.approx(1 / 23)
    monkeypatch.setattr(models, "LUNAR_RAGE", False)
    assert models.lunar_blessing_uptime(blessing(no_cooldown=True), {"MaximumRage": 30, models.LUNAR_RAGE_KEY: (0.0, 1, "")})[
        0] == pytest.approx(11 / 22)
