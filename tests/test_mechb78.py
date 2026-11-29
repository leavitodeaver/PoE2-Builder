"""MECHB78 (the manager 29 Nov 13:20, MECH120's crash): the ceil(x - 1e-9) counts read 0 when x <= 1e-9 (a collapsed Speed
in a 'without' state) and models.cooldown_trigger_rate divided by 0 at a 100% chance; floored at 1, the formulas' own
limits."""
import pytest

from builder.search import models
from builder.search.models import Skill


def test_cooldown_trigger_rate_with_a_collapsed_use_rate():
    u = 4e-31  # (MECH120's Speed after a Glory press cap collapsed it)
    assert models.cooldown_trigger_rate(u, 1.0, 0.25) == pytest.approx(u)  # (was ZeroDivisionError)
    assert models.cooldown_trigger_rate(u, 0.5, 0.25) == pytest.approx(u * 0.5)
    assert models.cooldown_trigger_rate(1e-10, 1.0, 0.25) == pytest.approx(1e-10)
    # (unchanged where the old count was >= 1)
    assert models.cooldown_trigger_rate(4.0, 0.25, 0.5) == pytest.approx(0.8)
    assert models.cooldown_trigger_rate(2.0, 1.0, 0.25) == pytest.approx(2.0)
    assert models.cooldown_trigger_rate(8.0, 1.0, 0.25) == pytest.approx(4.0)


def test_energy_lost_and_pact_kills_floor_at_one():
    assert models.energy_lost(1.0, 1e-31) == pytest.approx(1e-31)  # (was ZeroDivisionError; one round a hit at most)
    assert models.energy_lost(1.0, 3.5) == pytest.approx(3.5 / 4)  # (unchanged)
    per_kill, _ = models.pact_uses_per_kill([Skill(name="Skeletal Warrior")], 10.0,
                                            {"Life": 1000.0, "_minion_lives": {"Skeletal Warrior": 1e-9}})
    assert per_kill == 1.0  # (was 0: no Kills counted)
