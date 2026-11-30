"""MECHC79: Azmeri Brew's "Life Flasks also recover Mana / Mana Flasks also recover Life" (flasks.CROSS_FLASK's note):
each flask's own recovery, at its own use rate, goes to the other pool too."""
from types import SimpleNamespace

import pytest

from builder.search import flasks, recovery
from builder.search.assumptions import Assumptions

LIFE_SLOT = next(k for k, v in flasks.FLASK_SLOTS.items() if v == "Life")
MANA_SLOT = next(k for k, v in flasks.FLASK_SLOTS.items() if v == "Mana")


def make(equipped):
    a = Assumptions.__new__(Assumptions)
    a.build = SimpleNamespace(equipped=equipped,
                              call=lambda name, raws: {"results": [{"raw": raws[0]}]})
    return a


@pytest.fixture(autouse=True)
def _rates(monkeypatch):
    monkeypatch.setattr(flasks.Charges, "of", classmethod(lambda cls, build: SimpleNamespace()))
    monkeypatch.setattr(flasks, "recovery_per_second", lambda info, gain, pool, raw="", own=False:
                        {"Life": 40.0, "Mana": 15.0}[pool] if own else 0.0)


def income():
    return recovery.Income()


def test_both_lines_cross_the_flasks():
    got = income()
    make({LIFE_SLOT: SimpleNamespace(name="Life flask", raw="L"), MANA_SLOT: SimpleNamespace(name="Mana flask", raw="M")}
         ).cross_flask_income(got, ["life flasks also recover mana", "mana flasks also recover life"])
    assert got.rates["ManaOnEventRecovery"] == pytest.approx(40.0)
    assert got.rates["LifeOnEventRecovery"] == pytest.approx(15.0)
    assert any("Azmeri Brew" in p for p in got.parts)


def test_no_line_or_no_flask_adds_nothing():
    got = income()
    make({LIFE_SLOT: SimpleNamespace(name="Life flask", raw="L")}).cross_flask_income(got, ["something else"])
    assert not any(got.rates.values())
    got = income()
    make({}).cross_flask_income(got, ["life flasks also recover mana"])
    assert not any(got.rates.values()) and any("no Life flask equipped" in p for p in got.parts)
