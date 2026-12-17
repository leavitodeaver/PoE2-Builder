"""PBEXPORT8 (PBEXPORT7's routed find; 1.0.0 line 1261): 1.0's Haemocrystals Trigger on hitting a Bleeding enemy (no
Consume), 0.5 s Cooldown, 4 Fragments of 2 m in a 2.5 m throw, 8% of the Bleed's remaining damage (game 27404403).
PBEXPORT9 (MECHR24's two OVERCOUNTS): only ONE Fragment of a Trigger can damage the boss (KeywordPopups "Fragment"),
and the crystals are "unscalable" (the 1.0 crystal text): your modifiers don't scale them.
models.haemocrystals_model_10. Pure."""
import pytest

from builder.search import models


def test_triggers_go_through_the_cooldown_not_the_consume_immunity():
    # 4 hits a second, 0.5 s Cooldown: cooldown_trigger_rate 4 / (ceil(2) + 0) = 2 a second
    dps, notes = models.haemocrystals_model_10(4.0, 5.0, 1000.0, 1.0)
    each = 0.08 * 1000.0 * 2.5  # half the 5 s Bleed
    assert dps == pytest.approx(2.0 * 1.0 * each)  # (2 m + 1 m >= 2.5 m: a Fragment reaches; ONE hits a Trigger)
    assert "1.0" in notes[0]["basis"] and notes[0]["confidence"] == "MEDIUM-LOW"


def test_slow_hits_trigger_on_each_hit():
    dps, _ = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 1.0)
    assert dps == pytest.approx(1.0 * 0.08 * 1000.0 * 2.0)


def test_one_fragment_a_trigger_damages_the_boss():
    # (MECHR24 a) reach 0.64 each: P(any of 4 lands) = 1 - 0.36^4, not 4 x 0.64
    dps, notes = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 0.0)
    reach = (2.0 / 2.5) ** 2
    assert dps == pytest.approx((1 - (1 - reach) ** 4) * 0.08 * 1000.0 * 2.0)
    assert dps < 1.0 * 0.08 * 1000.0 * 2.0  # never more than one crystal's damage a Trigger
    every = 4 * reach * 0.08 * 1000.0 * 2.0
    assert f"+{every:,.1f}" in notes[0]["basis"] and "projectiles_can_shotgun" in notes[0]["basis"]


def test_the_crystals_are_unscalable_in_1_0():
    # (MECHR24 b) a x3 damage scale changes nothing; it shows only in its own row
    base, _ = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 1.0)
    scaled, notes = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 1.0, scale=3.0, scale_how="test")
    assert scaled == pytest.approx(base)
    assert "unscalable" in notes[0]["basis"] and f"+{3 * base:,.1f}" in notes[0]["basis"]


def test_area_still_widens_the_radius():
    small, _ = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 0.0)
    wide, _ = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 0.0, area_inc=100.0)
    assert wide > small


def test_the_patch_notes_radius_is_a_row():
    _, notes = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 0.0)
    r = (1.5 / 2.5) ** 2
    assert f"+{(1 - (1 - r) ** 4) * 0.08 * 1000.0 * 2.0:,.1f}" in notes[0]["basis"]


def test_no_other_bleed_or_forbidden_is_zero():
    zero, notes = models.haemocrystals_model_10(2.0, 5.0, 0.0, 1.0)
    assert zero == 0.0 and "another skill's Bleeding" in notes[0]["basis"]
    assert models.haemocrystals_model_10(2.0, 5.0, 1000.0, 1.0, forbidden={models.HAEMO_ENTRY}) == (0.0, [])


def test_the_fresh_bleed_row_doubles_the_headline():
    _, notes = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 1.0)
    assert "+160.0 DPS" in notes[0]["value"] and "+320.0 DPS" in notes[0]["basis"]


def test_the_caller_picks_the_model_by_the_rules(monkeypatch):
    import inspect
    from builder.search import assumptions
    src = inspect.getsource(assumptions.haemocrystals_crystals)
    assert "models.haemocrystals_model_10 if rules10.on() else models.haemocrystals_model" in src
