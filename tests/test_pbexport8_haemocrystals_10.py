"""PBEXPORT8 (PBEXPORT7's routed find; 1.0.0 line 1261): 1.0's Haemocrystals Trigger on hitting a Bleeding enemy (no
Consume), 0.5 s Cooldown, 4 Fragments of 2 m in a 2.5 m throw, 8% of the Bleed's remaining damage (game 27404403).
models.haemocrystals_model_10. Pure."""
import pytest

from builder.search import models


def test_triggers_go_through_the_cooldown_not_the_consume_immunity():
    # 4 hits a second, 0.5 s Cooldown: cooldown_trigger_rate 4 / (ceil(2) + 0) = 2 a second
    dps, notes = models.haemocrystals_model_10(4.0, 5.0, 1000.0, 1.0)
    each = 0.08 * 1000.0 * 2.5  # half the 5 s Bleed
    assert dps == pytest.approx(2.0 * 4 * 1.0 * each)  # (2 m + 1 m >= 2.5 m: every Fragment reaches)
    assert "1.0" in notes[0]["basis"] and notes[0]["confidence"] == "MEDIUM-LOW"


def test_slow_hits_trigger_on_each_hit():
    dps, _ = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 1.0)
    assert dps == pytest.approx(1.0 * 4 * 0.08 * 1000.0 * 2.0)


def test_small_boss_reach_follows_the_2_m_radius():
    dps, _ = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 0.0)
    assert dps == pytest.approx(1.0 * 4 * (2.0 / 2.5) ** 2 * 0.08 * 1000.0 * 2.0)


def test_no_other_bleed_or_forbidden_is_zero():
    zero, notes = models.haemocrystals_model_10(2.0, 5.0, 0.0, 1.0)
    assert zero == 0.0 and "another skill's Bleeding" in notes[0]["basis"]
    assert models.haemocrystals_model_10(2.0, 5.0, 1000.0, 1.0, forbidden={models.HAEMO_ENTRY}) == (0.0, [])


def test_the_fresh_bleed_row_doubles_the_headline():
    _, notes = models.haemocrystals_model_10(1.0, 4.0, 1000.0, 1.0)
    assert "+640.0 DPS" in notes[0]["value"] and "+1,280.0 DPS" in notes[0]["basis"]


def test_the_caller_picks_the_model_by_the_rules(monkeypatch):
    import inspect
    from builder.search import assumptions
    src = inspect.getsource(assumptions.haemocrystals_crystals)
    assert "models.haemocrystals_model_10 if rules10.on() else models.haemocrystals_model" in src
