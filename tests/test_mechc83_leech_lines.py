"""MECHC83: Leech amount / speed lines PoB misreads (recovery.LEECH_CAP_BASE's note): "amount of Life Leeched" moves from
PoB's cap to each instance's amount; unparsed speed lines (Vaal Pact's "Leech Life 67% less quickly", "Leech N% faster",
"Leech Mana N% faster") on the one-instance rate. Pure."""
import pytest

from builder.search import recovery

BASE = {"LifeLeechInstantRate": 20.0, "LifeLeechInstances": 4.0, "LifeLeechInstanceRate": 50.0,
        "MaxLifeLeechRate": 500.0, "LifeRecoveryRateMod": 1.0, "LifeLeechDuration": 0.5, "Life": 2500.0,
        "LifeLeechRate": 220.0}  # (8 hits/s, PoB's speed x1, its cap 20% of Life: amount x1)


def test_vaal_pact_amount_and_speed():
    stats = {**BASE, "MaxLifeLeechRate": 750.0}  # ("50% more amount of Life Leeched" on PoB's cap)
    amount, speed, how = recovery.leech_line_fix(stats, ["Leech Life 67% less quickly"], "Life")
    assert amount == pytest.approx(1.5) and speed == pytest.approx(0.33) and "less quickly" in how
    lost, single, how = recovery.leech_cuts(stats, 0.0, ["Leech Life 67% less quickly"])["Life"]
    # instant 20 x 1.5; stacked 200 x 1.5 x 0.33, one at a time (8 hits/s > speed 0.33): / 8
    assert 220 - lost == pytest.approx(30 + 200 * 1.5 * 0.33 / 8)
    # without the lines (PoB's reading, one at a time): 20 + 200 / 8
    assert 220 - recovery.leech_cuts(stats, 0.0)["Life"][0] == pytest.approx(45)


def test_speed_lines_pob_parses_are_left():
    assert recovery.leech_line_fix(BASE, ["Leech Life 50% faster", "Leech Mana 750% faster"], "Life") == (1.0, 1.0, "")
    amount, speed, _ = recovery.leech_line_fix(BASE, ["Leech 30% faster"], "Life")
    assert (amount, speed) == (1.0, pytest.approx(1.3))
    amount, speed, _ = recovery.leech_line_fix({"Mana": 1000.0, "MaxManaLeechRate": 200.0, "ManaLeechInstanceRate": 20.0},
                                               ["Leech Mana 750% faster"], "Mana")
    assert speed == pytest.approx(8.5)


def test_amount_lines_can_add_back():
    slow = {**BASE, "LifeLeechInstances": 0.25, "LifeLeechInstanceRate": 100.0, "LifeLeechRate": 45.0,
            "MaxLifeLeechRate": 1500.0}  # (h = 0.5/s, s = 2: each instance whole; amount x3)
    lost, _single, how = recovery.leech_cuts(slow, 0.0, ["x"])["Life"]
    assert lost == pytest.approx(45 - (60 + 25 * 3 * 0.5)) and lost < 0 and "amount of Life Leeched x3.00" in how
    assert recovery.leech_resisted(slow, 0.0, ["x"])["Life"] == pytest.approx(lost)
    income = recovery.Income()
    notes = recovery.leech_income(income, slow, 1, ["x"])
    assert income.rates[recovery.LEECH_RESISTED["Life"]] == pytest.approx(-lost)
    assert notes[0]["label"].startswith("Leech amount and speed lines")
