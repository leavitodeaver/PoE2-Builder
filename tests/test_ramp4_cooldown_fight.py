"""RAMP4 family 12 (the manager's ruling 2, 1 Dec 2026): conditions.skill_use_rate's cooldown branch counts a skill
ready at the fight's start over the real fight, for readers that count uses (fight_ramp.counting_uses), from ONE
per-build context (fight_ramp.scoring). Pure: no PoB."""
import pytest

from builder.search import conditions, fight_ramp


def test_ready_uses_is_family_10s_formula():
    assert fight_ramp.ready_uses(0.5, 1 / 6.17, 7.34) == 2.0  # (whole uses landed: the manager, 1 Dec 07:37)
    assert fight_ramp.ready_uses(0.5, 1 / 6.17, 6.0) == 1.0  # (the second would land at 6.67 s, after the kill)
    assert fight_ramp.ready_uses(0.5, 1 / 6.17, 6.0, whole=False) == pytest.approx(1 + 5.5 / 6.17)  # (the row)
    assert fight_ramp.ready_uses(2.0, 0.1, 1.0) == 0.0  # (a fight shorter than its first use: none lands)
    assert fight_ramp.ready_uses(2.0, 0.1, 1.0, whole=False) == pytest.approx(0.5)
    assert fight_ramp.ready_uses(0.0, 0.1, 10.0) == pytest.approx(2.0)
    assert fight_ramp.ready_uses(1.0, 0.1, 0.0) == 0.0


class _Build:
    press_fight_hold = False


def _ctx(seconds):
    return {"seconds": seconds, "how": "", "moved": False, "build": 1}


def test_cooldown_branch_only_inside_a_counting_reader():
    row = {"cooldown": 6.17, "castRate": 2.0, "speed": 2.0}  # (a 0.5 s cast)
    steady = conditions.skill_use_rate(row)[0]
    assert steady == pytest.approx(1 / 6.17)
    token = fight_ramp._USE_FIGHT.set(_ctx(7.34))
    try:
        assert conditions.skill_use_rate(row)[0] == pytest.approx(steady)  # (not counting: a window reader's steady)
        with fight_ramp.counting_uses():
            each, why, _ = conditions.skill_use_rate(row)
        assert each * 7.34 == pytest.approx(2.0)  # (2 whole uses, not 1.19: b13's Infernal Cry)
        assert "ready at the start" in why and fight_ramp._USE_FIGHT.get()["moved"]
        with fight_ramp.counting_uses(1.5):  # (it needs a state first: its first use 2.0 s in)
            later = conditions.skill_use_rate(row)[0]
        assert later * 7.34 == pytest.approx(1.0)  # (the second would land at 8.17 s)
        assert conditions.skill_use_rate({**row, "triggered": True})[0] == pytest.approx(steady)  # (triggered: steady)
        assert conditions.skill_use_rate({"duration": 4.0, "speed": 1.0}, {})[0] == conditions.skill_use_rate(
            {"duration": 4.0, "speed": 1.0}, {})[0]  # (other branches untouched)
    finally:
        fight_ramp._USE_FIGHT.reset(token)
    with fight_ramp.counting_uses():  # (no context: the steady rate)
        assert conditions.skill_use_rate(row)[0] == pytest.approx(steady)


def test_scoring_sets_one_context_reused_when_nested(monkeypatch):
    monkeypatch.setattr(fight_ramp, "real_fight", lambda build: (5.0, "test"))
    monkeypatch.setattr(fight_ramp, "COOLDOWN_ON", True)  # (off by default since 1 Dec 07:20)
    b = _Build()
    with fight_ramp.scoring(b) as outer:
        with fight_ramp.scoring(b) as inner:
            assert inner is outer and outer["seconds"] == 5.0
            outer["moved"] = True
    assert b.cooldown_fight_moved is True and fight_ramp._USE_FIGHT.get() is None
    b.press_fight_hold = True  # (the play guide's steady row: no context)
    with fight_ramp.scoring(b) as held:
        assert held is None
    monkeypatch.setattr(fight_ramp, "COOLDOWN_ON", False)  # (POE2_FIGHT_COOLDOWN=0)
    b.press_fight_hold = False
    with fight_ramp.scoring(b) as off:
        assert off is None


def test_family_10_and_12_share_the_formula():
    fight = {"seconds": 3.0, "precast": set(), "gap": 2.0}
    k, t, _ = fight_ramp.press_fight_factor({"index": 2, "name": "X", "cooldown": 6.0, "repeats": 1}, 1 / 6, 0.5, fight)
    assert k * (1 / 6) * 3.0 == pytest.approx(fight_ramp.ready_uses(0.5, 1 / 6, 3.0))


def test_the_speed_ceiling_doesnt_clip_the_real_fight_back_to_steady():
    # (b21's Infernal Cry, POE2T4564: PoB's speed is capped at its cooldown rate, and the warcry ceiling too: before
    # this fix the real-fight uses were clipped to 1 / cooldown)
    row = {"cooldown": 8.02, "castRate": 1 / 0.74, "speed": 1 / 8.02, "warcry": True}
    token = fight_ramp._USE_FIGHT.set(_ctx(8.06))
    try:
        with fight_ramp.counting_uses():
            each, *_ = conditions.skill_use_rate(row)
    finally:
        fight_ramp._USE_FIGHT.reset(token)
    assert each * 8.06 == pytest.approx(1.0)  # (the second lands at 8.76 s, after the kill: 1)
    assert each <= 1 / 0.74  # (never faster than one use's own rate)


def test_family_12_is_on_by_default_with_whole_uses():
    import os
    assert os.environ.get("POE2_FIGHT_COOLDOWN") is not None or fight_ramp.COOLDOWN_ON is True
