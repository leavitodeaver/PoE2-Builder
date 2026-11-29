"""SEARCH47: a cost pool with no income whose starting pool can't pay the fight gives pace 0 (cost_pace's reading), never
a ZeroDivisionError (it ended gate tasks and finalize: SEARCHB13's POE2T8525 traceback, models.phase_pace)."""
import pytest

from builder.search import models

PHASES = [(0.5, 4.0), (0.5, None)]


def test_a_phase_no_income_can_pay_is_never_finished():
    assert models.cost_pace(0.0, 100.0, 50.0, 0.1) == 0.0  # (the case: no income, 50 x 0.1 = 5 a second < 100)
    pace, words = models.phase_pace(0.0, 100.0, 50.0, 0.1, PHASES, 0.0)
    assert pace == 0.0 and "never finished" in words[-1]
    # (a pool that pays its phases still reads as before)
    assert models.phase_pace(0.0, 100.0, 5000.0, 0.1, PHASES, 0.0)[0] == pytest.approx(1.0)


@pytest.mark.parametrize("phases", [None, (PHASES, PHASES, "two phases")])
def test_the_mana_cap_row_reads_zero_without_dividing_by_it(phases):
    scale, row = models.mana_cap_row({"Mana": (0.0, "no income", 100.0)}, "Ice Nova", [], False, starts={"Mana": 50.0},
                                     fight=(0.1, "a stand-in fight"), phases=phases, regens={"Mana": 0.0})
    assert scale == 0.0 and row is not None and "x0.000" in row["value"]
