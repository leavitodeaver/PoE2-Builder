"""MECHD21 (pure): AUDIT63 A63-18, Parry's always-Light-Stun sweep counts only when parry_plan parries."""
import pytest

from builder.search import models


def test_parry_sweep_needs_the_plan_to_parry():
    # the plan doesn't parry: 0 (the lower reading), said
    rate, how = models.bash_light_stuns({"Parry"}, [], True, 15.0, parried=(0.0, "not parrying pays less"))
    assert rate == 0.0 and "A63-18" in how and "not parrying pays less" in how
    # the plan parries at its own rate (a stunned parry lost): that rate, capped at the user's cadence
    rate, how = models.bash_light_stuns({"Parry"}, [], True, 15.0, parried=(0.15, "Parry the boss's hits"))
    assert rate == pytest.approx(0.15) and "parry_plan" in how
    rate, _ = models.bash_light_stuns({"Parry"}, [], True, 15.0, parried=(0.5, "x"))
    assert rate == pytest.approx(1 / models.PARRY_EVERY)
    # no plan given (a caller without one): the Attack-main gate alone, as before
    assert models.bash_light_stuns({"Parry"}, [], True, 15.0)[0] == pytest.approx(1 / models.PARRY_EVERY)


def test_raise_shield_in_reach_still_bashes_when_the_plan_doesnt_parry():
    rate, how = models.bash_light_stuns({"Parry", "Raise Shield"}, [], True, 15.0, parried=(0.0, "no"))
    assert rate == pytest.approx(1 / models.PARRY_EVERY) and "Raise Shield" in how and "A63-18" in how


def test_conditions_passes_the_rounds_plan():
    import inspect
    from builder.search import conditions
    src = inspect.getsource(conditions)
    at = src.index("stop_stats[bosses.BASH_STUN_INPUT] = models.bash_light_stuns(")
    assert "self.parry_plan.parries" in src[at:at + 600]
