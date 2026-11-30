"""MECHB81: Runic Bindings cleared by each Shapeshift (models.binding_stacks / runic_binding_model's _shifts)."""
import pytest

from builder.search import models

BINDING = "Gain 1 Runic Binding on Hit with Spells, no more than once every 0.5 seconds"


def test_binding_stacks_count_hit_by_hit_between_shifts():
    # 1 hit a second, a shift every 4 s: the cycle's hits meet 0, 1, 2, 3 (each hit gains one, none before the first)
    assert models.binding_stacks(1.0, 1.0, 0.5, 0.25) == pytest.approx(1.5)
    # 4 hits a second: a gain every 2 hits (the 0.5 s limit); 8 hits a cycle meet 0, 1, 1, 2, 2, 3, 3, 4
    assert models.binding_stacks(4.0, 4.0, 0.5, 0.5) == pytest.approx(16 / 8)
    # a long cycle reaches the 10 cap: 30 hits at one a gain meet 0..9 then 10 x 20
    assert models.binding_stacks(3.0, 1.5, 0.5, 0.1) == pytest.approx((45 + 200) / 30)
    # a fractional count: 2.5 hits a cycle = half the cycles of 2 (0 + 1) and half of 3 (0 + 1 + 2)
    assert models.binding_stacks(2.5, 1.0, 0.5, 1.0) == pytest.approx((0.5 * 1 + 0.5 * 3) / 2.5)
    assert models.binding_stacks(1.0, 1.0, 0.5, 2.0) == 0.0  # (under one hit a cycle: every hit meets none)
    assert models.binding_stacks(0.0, 1.0, 0.5, 1.0) == 0.0 and models.binding_stacks(1.0, 1.0, 0.5, 0.0) == 0.0


def test_a_shapeshift_clears_the_bindings_the_penalty_reads():
    spark = models.Skill("Spark", 1, spell=True)
    stats = {"Speed": 1.0, "HitChance": 100}
    standing, notes = models.runic_binding_model(spark, [BINDING], stats)
    assert standing[0]["scale"] == pytest.approx(-100)  # (10 standing, no shift read)
    mods, notes = models.runic_binding_model(spark, [BINDING], {**stats, "_shifts": (0.25, "Rampage 0.25/s")})
    assert mods[0]["scale"] == pytest.approx(-15)  # (1.5 met on average: 15% reduced)
    assert "Each Shapeshift clears them (Rampage 0.25/s)" in notes[0]["basis"] and "Without shifting: 100%" in notes[0]["play"]
    # no press of a form: the standing reading, said
    mods, notes = models.runic_binding_model(spark, [BINDING], {**stats, "_shifts": (0.0, "no Shapeshift skill pressed")})
    assert mods[0]["scale"] == pytest.approx(-100) and "No Shapeshift clears them (no Shapeshift skill pressed)" in notes[0]["basis"]
    # shifts faster than the hits: no penalty at all, with a note
    mods, notes = models.runic_binding_model(spark, [BINDING], {**stats, "_shifts": (2.0, "Rampage 2.00/s")})
    assert mods == [] and notes[0]["value"] == 0 and "meets none" in notes[0]["basis"]
