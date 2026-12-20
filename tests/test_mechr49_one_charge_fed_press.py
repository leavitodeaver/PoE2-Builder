"""MECHR49 row 2 (the manager 20 Dec 00:20): a one-charge-a-use consumer (Gladiator's Prowess spending a Frenzy Charge)
is also tried at the rate where every press finds a charge (inner.ONE_CHARGE_FED_PRESS), beside 0 and PRESS_RATES."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

PROWESS = "Gladiator's Prowess"


def _build(made=0.0144, wanted=None):
    return SimpleNamespace(charge_made={"Frenzy": made}, stats={"FrenzyChargesMax": 3},
                           charge_wanted={"Frenzy": wanted if wanted is not None else {PROWESS: 0.08}})


def test_a_one_a_use_consumer_is_offered_the_charge_fed_rate(monkeypatch):
    from builder.search import inner

    rate, how = inner.charge_fed_rate(_build(), PROWESS)
    assert rate == pytest.approx(0.0144) and "each time a Frenzy Charge is held" in how
    # (the other consumers' asks first: what's left for it)
    rate, how = inner.charge_fed_rate(_build(made=0.1, wanted={PROWESS: 0.25, "Sand Scour": 0.04}), PROWESS)
    assert rate == pytest.approx(0.06) and "other consumers" in how
    assert inner.charge_fed_rate(_build(made=0.03, wanted={PROWESS: 0.25, "Sand Scour": 0.04}), PROWESS) == (0.0, "")
    assert inner.charge_fed_rate(_build(), "Cyclone") == (0.0, "")  # (not a consumer)
    assert inner.charge_fed_rate(_build(made=0.0), PROWESS) == (0.0, "")  # (no charge made: no source, 0)
    # (a tried rate is fed already: 0.25/s each with a charge at 0.4/s made)
    assert inner.charge_fed_rate(_build(made=0.4), PROWESS) == (0.0, "")
    monkeypatch.setattr(inner, "ONE_CHARGE_FED_PRESS", False)
    assert inner.charge_fed_rate(_build(), PROWESS) == (0.0, "")


def test_the_charge_fed_rate_joins_the_trials():
    from builder.search import inner

    assert inner.press_trial_rates({"speed": 0.97}, 0.0, 0.0144) == (0.0, 0.0144, 0.25, 0.5, 1.0, 2.0)


# ---- the ledger prices the charge-fed uses apart (models.LEDGER_FED_PIECES)
def _group(fed=None):
    # 0.25 asked uses a second, 25.75% of the fight; a strike worth 4,000 at the asked ratio; 1,344 of adds of which
    # 1,329 come only from the 0.0118 uses a second that find a Frenzy Charge
    return {"rate": {"name": "Gladiator's Prowess", "index": 5}, "ratio": 1.0, "time": 0.2575, "weight": 4000.0,
            "full": 4000.0, "storm": None, "uses": 0.25, "add": 1344.0, "fed": fed,
            "pay": (4000.0 + 1344.0) / 0.2575}


def test_the_fed_uses_are_a_piece_of_their_own(monkeypatch):
    from builder.search import models

    pieces = models._time_pieces(_group((1329.0, 0.0118)))
    assert len(pieces) == 2
    fed, rest = pieces
    assert fed["time"] == pytest.approx(0.2575 * 0.0118 / 0.25)
    assert fed["time"] + rest["time"] == pytest.approx(0.2575)
    assert rest["pay"] == pytest.approx((4000.0 + 15.0) / 0.2575)
    assert fed["pay"] == pytest.approx(rest["pay"] + 1329.0 / fed["time"])
    # (every asked use fed, no fed add, or the switch off: one piece at the average, as before)
    assert len(models._time_pieces(_group((1329.0, 0.25)))) == 1
    assert len(models._time_pieces(_group(None))) == 1
    monkeypatch.setattr(models, "LEDGER_FED_PIECES", False)
    assert models._time_pieces(_group((1329.0, 0.0118)))[0]["pay"] == pytest.approx((4000.0 + 1344.0) / 0.2575)


def test_press_add_names_its_uses_and_the_ledger_reads_them():
    from builder.search import assumptions as A

    build = SimpleNamespace(call=lambda method, **kw: {"mainSocketGroup": 1})
    press = {PROWESS: 1.0}
    A.press_add(build, {"index": 5}, PROWESS, press, "SideChannelStance7", lambda f: 1329.0, uses=0.0118)
    A.press_add(build, {"index": 5}, PROWESS, press, "Strike", lambda f: 15.0)
    build.press_adds = build.__dict__.pop("press_adds_next")
    build.press_add_uses = build.__dict__.pop("press_add_uses_next")
    me = SimpleNamespace(build=build)
    assert A.Assumptions.press_adds(me) == {5: pytest.approx(1344.0)}
    assert A.Assumptions.press_fed_adds(me) == {5: (pytest.approx(1329.0), pytest.approx(0.0118))}
