"""GEMR44 (AUDIT107 A67-518, an OVERCOUNT): the main skill and its Combo builder are one rotation, so build.combo_feed's
Strikes take the main's own time and cost cuts (Assumptions.rotation_cut), and not its Combo cut a second time. Real PoB
POE2T36342 / 32150: Tempest Flurry struck the anvil 0.92/s while its Tempest Bell was held to x0.30 by its Mana."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions

BELL, FLURRY = "Tempest Bell", "Tempest Flurry"


def _build(press=1.0, busy=0.0, cost=None, hit_cut=None):
    objective = SimpleNamespace(press_scales={BELL: press}, busy=lambda: busy)
    return SimpleNamespace(
        objective=objective, main_cost_cut=cost, main_cost_cut_charged=cost, main_cost_cut_of=(BELL, 1),
        main_hit_cut=hit_cut, groups=lambda: [{"index": 3, "enabled": True, "gems": [{"name": FLURRY}]}],
        call=lambda what, **_: {"rates": [{"index": 3, "name": FLURRY, "speed": 1.3427}]})


def _hook(build, cap=None):
    hook = Assumptions.__new__(Assumptions)
    hook.build = build
    if cap is not None:
        hook.press_caps = lambda groups, indices: {1: cap}
    return hook


def test_the_rotation_cut_is_the_mains_time_and_cost_cut_without_its_combo_cut():
    assert _hook(_build()).rotation_cut(BELL, 1) == 1.0
    assert _hook(_build(press=0.8, busy=0.1, cost=0.3)).rotation_cut(BELL, 1) == pytest.approx(0.8 * 0.9 * 0.3)
    # the hit cut holds the Combo share (main_cap's hit_cut), which the feed's own 1 - share already is
    assert _hook(_build(cost=0.3, hit_cut=0.3175)).rotation_cut(BELL, 1) == pytest.approx(0.3)
    assert _hook(SimpleNamespace()).rotation_cut(BELL, 1) == 1.0  # (a stand-in build with no objective)


def test_the_feed_strikes_at_the_rotations_cut():
    hook = _hook(_build())
    name, whole, how = hook.combo_feed(FLURRY, 0.3175)
    assert name == FLURRY and whole == pytest.approx(1.3427 * 0.6825) and "own uses" not in how
    _, cut, how = hook.combo_feed(FLURRY, 0.3175, 0.3009)
    assert cut == pytest.approx(whole * 0.3009) and "x0.301 as the main skill's own uses" in how


def test_main_cap_publishes_the_cut_feed():
    cap = models.PressCap(0.3175 * 1.3427, f"Combo: 4 {FLURRY} Strikes a use", 0.0, "MEDIUM")
    build = _build(press=0.8, cost=0.3)
    _hook(build, cap).main_cap({"index": 1, "gems": []}, BELL)
    assert build.combo_feed[0] == FLURRY
    assert build.combo_feed[1] == pytest.approx(1.3427 * (1 - 0.3175) * 0.8 * 0.3)


def test_a_shield_bash_feeds_only_as_often_as_you_block():
    build = SimpleNamespace(groups=lambda: [{"index": 3, "enabled": True, "gems": [{"name": "Raise Shield"}]}],
                            call=lambda what, **_: {"rates": [{"index": 3, "name": "Raise Shield", "speed": 1.24}]})
    _, strikes, _ = _hook(build).combo_feed("Raise Shield", 0.25)
    assert strikes == pytest.approx(0.75 / models.PARRY_EVERY)
