"""MECHR26 row 2 (GEMR25's 3-step Eviscerate design): the 'parry anyway' play choice (models.PARRY_PLAY) and a SIDE
Parried consumer's Frenzy Charges (mechr1.side_parried_consumes: one consumer a Parried, the main skill first)."""
import pytest

from builder.search import mechr1, models


def test_parry_anyway_parries_when_the_main_gain_doesnt_pay():
    parry = models.Skill("Parry", attack=True, cast_time=1.0)
    stats = {"enemySkillTime": 0.7}
    stunned = (0.9, "a stand-in: 90% of parries Heavy Stun you")  # (the main's gain alone can't pay for that)
    off = models.parry_plan([parry], stats, True, stun=stunned)
    assert off.box == 0 and off.lost == 0 and off.parries == 0 and "not worth the time" in off.how
    on = models.parry_plan([parry], {**stats, models.PARRY_PLAY: True}, True, stun=stunned)
    assert on.box > 0 and on.lost > off.lost and on.parries == pytest.approx(0.1 / models.PARRY_EVERY)
    assert "PARRY ANYWAY" in on.how
    # (where the main's gain pays already, the play changes nothing)
    assert models.parry_plan([parry], {**stats, models.PARRY_PLAY: True}, True) == models.parry_plan([parry], stats, True)
    # (no Parried source: nothing to force)
    assert models.parry_plan([], {models.PARRY_PLAY: True}, True).parries == 0


def test_side_consumers_one_a_parried_main_first():
    side = [("Engage (group 3)", "ENGAGE TEXT", 0.5), ("Disengage (group 4)", "DIS TEXT", 1.0)]
    got, rows = mechr1.side_parried_consumes(0.2, 0.0, side)
    assert got["ENGAGE TEXT"][0] == pytest.approx(0.2) and "DIS TEXT" not in got
    got, _ = mechr1.side_parried_consumes(0.2, 0.15, side)  # (the main eats 0.15 first)
    assert got["ENGAGE TEXT"][0] == pytest.approx(0.05)
    got, _ = mechr1.side_parried_consumes(0.8, 0.0, side)  # (Engage capped by its hits; the rest to Disengage)
    assert got["ENGAGE TEXT"][0] == pytest.approx(0.5) and got["DIS TEXT"][0] == pytest.approx(0.3)
    assert mechr1.side_parried_consumes(0.0, 0.0, side)[0] == {}
    assert mechr1.side_parried_consumes(0.2, 0.0, [("Engage (group 3)", "ENGAGE TEXT", 0.0)])[0] == {}  # (unpressed)
