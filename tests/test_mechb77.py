"""MECHB77 (the manager 29 Nov 05:45): income a cost-capped skill makes with its own hits (Leech, on hit) falls with its
pace, so the pace is F / (spend - H - k), not (F + H) / (spend - k) (models.cost_pace's note; an OVERCOUNT before)."""
import pytest

from builder.search import models


def test_hit_income_scales_with_the_pace():
    assert models.cost_pace(300.0, 500.0) == pytest.approx(0.6)  # (all income fixed: as before)
    assert models.cost_pace(300.0, 500.0, hit=250.0) == pytest.approx(0.2)  # (50 fixed / (500 - 250))
    assert models.cost_pace(300.0, 500.0, hit=0.0) == models.cost_pace(300.0, 500.0)
    assert models.cost_pace(600.0, 500.0, hit=600.0) == 1.0  # (pays in full at the full pace: unchanged)
    # (fed by hits alone, short of the spend: never finished at any pace; the starting pool spread as before)
    assert models.cost_pace(300.0, 500.0, hit=300.0) == 0.0
    assert models.cost_pace(300.0, 500.0, 2000.0, 0.05, hit=250.0) == pytest.approx(50.0 / (500 - 250 - 100))
    assert models.cost_pace(300.0, 500.0, hit=900.0) == 0.0  # (hit is at most the income)


def test_phase_pace_and_the_row_take_the_hit_part():
    phases = [(0.52, 0.0), (0.69, None)]
    fixed, _ = models.phase_pace(300.0, 500.0, 2000.0, 0.05, phases, 50.0)
    hit, words = models.phase_pace(300.0, 500.0, 2000.0, 0.05, phases, 50.0, 250.0)
    assert 0 < hit < fixed < 1 and len(words) == 2
    assert models.phase_pace(300.0, 500.0, 2000.0, 0.05, phases, 50.0, 0.0)[0] == pytest.approx(fixed)
    old, _ = models.mana_cap_row({"Mana": (300.0, "regen 50, Leech 250", 500.0)}, "Spark", [], True)
    new, row = models.mana_cap_row({"Mana": (300.0, "regen 50, Leech 250", 500.0)}, "Spark", [], True,
                                   hits={"Mana": 250.0})
    assert old == pytest.approx(0.6) and new == pytest.approx(0.2)
    assert "from its own hits" in row["basis"] and "x0.600" in row["basis"] and row["value"].startswith("x0.200")
    assert models.mana_cap_row({"Mana": (300.0, "", 500.0)}, "Spark", [], True, hits={"Life": 250.0})[0] == \
        pytest.approx(0.6)  # (another pool's hit part doesn't touch this one)
