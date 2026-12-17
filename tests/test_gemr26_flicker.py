"""GEMR26 row 3 (an OVERCOUNT up to x3.85): Flicker Strike's 1.0 repeats (2 a Power Charge consumed) at 185% more Attack
Speed, where PoB gives every strike 285% more and scores one strike a use (r10_gemr1.flicker_for). Pure."""
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import conditions
from builder.search import r10_gemr1 as g


def test_flicker_factors():
    rate, strikes = g.flicker_factors(0.0)
    assert rate == pytest.approx(1 / 3.85) and strikes == 1.0
    rate, strikes = g.flicker_factors(1.0)
    # (a use: the first strike at S0 + 2 repeats at 2.85 S0, against PoB's 3.85 S0 a use)
    assert rate == pytest.approx(1 / (3.85 * (1 + 2 / 2.85))) and strikes == 3.0
    # (hits a second over PoB's: 3 / (3.85 x 1.70) = 0.458, still below PoB's x1)
    assert rate * strikes == pytest.approx(0.458, abs=1e-3)


def _asm(wanted, reach):
    build = SimpleNamespace(charge_wanted={"Power": {"Flicker Strike": wanted}} if wanted else {})
    return SimpleNamespace(build=build), reach


@pytest.mark.parametrize("wanted, reach, c", [(0.5, 0.0, 0.0), (0.5, 0.25, 0.5), (0.5, 0.5, 1.0), (0.0, 0.0, 0.0)])
def test_flicker_for(monkeypatch, wanted, reach, c):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(conditions, "charges_reaching", lambda b, k, n: (reach, "how"))
    asm, _ = _asm(wanted, reach)
    mods, notes = g.flicker_for(asm, SimpleNamespace(name="Flicker Strike"))
    rate, strikes = g.flicker_factors(c)
    assert [(m["name"], m["type"], m["skill"]) for m in mods] == [("Speed", "MORE", "Flicker Strike"),
                                                                    ("DPS", "MORE", "Flicker Strike")]
    assert mods[0]["value"] == pytest.approx(100 * (rate - 1), abs=1e-3) and mods[0]["modFlags"] == ["Attack"]
    assert mods[1]["value"] == pytest.approx(100 * (strikes - 1), abs=1e-3)
    assert notes[0]["entry"] == g.FLICKER_ENTRY


def test_flicker_for_other_skills_and_gates(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    asm, _ = _asm(0.5, 0.5)
    assert g.flicker_for(asm, SimpleNamespace(name="Tempest Flurry")) == ([], [])
    assert g.flicker_for(asm, SimpleNamespace(name="Flicker Strike"), {g.FLICKER_ENTRY}) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.flicker_for(asm, SimpleNamespace(name="Flicker Strike")) == ([], [])
