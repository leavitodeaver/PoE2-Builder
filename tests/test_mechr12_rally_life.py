"""MECHR12: Rally's "restore a percentage of your maximum Life for each Charge Consumed" (recovery.RALLY_LIFE_STAT's
note), at the Endurance Charges the supported skill consumes a second (conditions.charges_reaching)."""
from types import SimpleNamespace

import pytest

from builder.search import conditions, recovery


def test_rally_life_at_its_consumed_charges():
    income = recovery.Income()
    recovery.spent_income(income, {"Life": 2000.0, "Mana": 100.0}, [], rally=[(10.0, 0.5, "0.5/s reach it")])
    assert income.rates["LifeOnConsumeRecovery"] == pytest.approx(0.10 * 2000 * 0.5)
    assert any("Rally" in p for p in income.parts)


def test_rally_without_charges_reads_zero_and_says_so():
    income = recovery.Income()
    recovery.spent_income(income, {"Life": 2000.0}, [], rally=[(10.0, 0.0, "no Endurance Charge source")])
    assert income.rates["LifeOnConsumeRecovery"] == 0.0
    assert any("Rally" in p and "0," in p for p in income.parts)


def test_charges_reaching_takes_the_consume_all_split():
    build = SimpleNamespace(charge_wanted={"Endurance": {"Sword Slash": 0.4}},
                            charge_flow={"Endurance": (0.4, "0.40/s made")})
    rate, _ = conditions.charges_reaching(build, "Endurance", "Sword Slash")
    assert rate == pytest.approx(0.4)
