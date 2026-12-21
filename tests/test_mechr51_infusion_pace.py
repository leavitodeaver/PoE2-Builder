"""MECHR51 row 3 (MAINRULE5's Q2): the Infusion supply is spread over the main's casts at its share of the player's time
(assumptions.INFUSION_PACE)."""
import inspect
from types import SimpleNamespace

from builder.search import assumptions as A


def test_main_press_scale_reads_the_press_model_scale_on_the_main():
    build = SimpleNamespace(objective=SimpleNamespace(press_scales={"Spark": 0.523, "_main_time": 0.523,
                                                                    "Mana Tempest": 1.0}))
    assert A.main_press_scale(build, "Spark") == 0.523
    assert A.main_press_scale(build, "Arc") == 1.0
    assert A.main_press_scale(build, None) == 1.0
    assert A.main_press_scale(SimpleNamespace(), "Spark") == 1.0
    over = SimpleNamespace(objective=SimpleNamespace(press_scales={"Spark": 1.4}))
    assert A.main_press_scale(over, "Spark") == 1.0


def test_infusion_share_cuts_its_casts_by_the_pace_and_the_charged_cut():
    src = inspect.getsource(A.Assumptions.infusion_share)
    assert "main_press_scale(build, self.main_skill())" in src
    assert "charged_use_cut(build)" in src and "uses *= paid * pace" in src
