"""GEMR32 (MECHR38 row 2 via the manager 18 Dec 07:59, an OVERCOUNT): Eviscerate's "You cannot gain Frenzy Charges while
using this Skill": the Frenzy gains that keep coming during its use time (timed, kill, minion, the main's own) are cut
by its busy share k F (k = Strikes a charge / the flicker pace, its own model); other pressed skills' hits aren't."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import conditions, r10_gemr1 as g

TIMED = "Gain 1 Frenzy Charge every second"


def _held(lines, k=0.0, side=None):
    st = {"FrenzyChargesMax": 3, "FrenzyChargesDuration": 15, "_consumers": {"Frenzy": {"Eviscerate": 1.0}},
          conditions.FRENZY_BUSY: k}
    return conditions._charges_held("Frenzy")(lines, st), st


def test_cut_matches_mechr38_example():
    k = 4 / (5.8 * 1.5)  # (4 Strikes a charge, flicker pace (1 + 480%) x Speed 1.5)
    assert conditions.frenzy_busy_cut(1.0, 0.0, k) == pytest.approx(1 / (1 + k))  # (0.685: was 1, 32% over... x1.46)
    assert 1 / conditions.frenzy_busy_cut(1.0, 0.0, k) == pytest.approx(1.46, abs=0.01)
    assert conditions.frenzy_busy_cut(1.0, 0.0, 0.0) == 1.0 and conditions.frenzy_busy_cut(0.0, 1.0, k) == 1.0
    # (side gains fill some of the use time too: B' = B (1 - k S) / (1 + k B), never below 0)
    assert conditions.frenzy_busy_cut(1.0, 0.5, k) == pytest.approx((1 - 0.5 * k) / (1 + k))
    assert conditions.frenzy_busy_cut(1.0, 10.0, k) == 0.0


def test_charge_model_cuts_timed_gains_only_with_eviscerate_k():
    k = 4 / (5.8 * 1.5)
    (_, plain), st0 = _held([TIMED])
    (_, cut), st1 = _held([TIMED], k)
    made0 = float(st0["_charge_flow"]["Frenzy"][1].split("/s made")[0])
    made1 = float(st1["_charge_flow"]["Frenzy"][1].split("/s made")[0])
    assert made0 == pytest.approx(1.0) and made1 == pytest.approx(1 / (1 + k), abs=0.01)
    assert "none gained while using Eviscerate" in st1["_charge_flow"]["Frenzy"][1]
    # (another kind isn't touched)
    st = {"PowerChargesMax": 3, "_consumers": {}, conditions.FRENZY_BUSY: k}
    a = conditions._charges_held("Power")(["Gain 1 Power Charge every second"], dict(st))
    b = conditions._charges_held("Power")(["Gain 1 Power Charge every second"], dict(st, **{conditions.FRENZY_BUSY: 0}))
    assert a == b


def test_eviscerate_for_records_k_and_resets_it(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)

    def call(what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Eviscerate", "group": 1, "levelStats": {
                "eviscerate_number_of_flickers_per_frenzy_charges_consumed": 4}}]}
        return {"FrenzyChargesMax": 3}
    build = SimpleNamespace(call=call)
    monkeypatch.setattr(conditions, "charges_reaching", lambda b, k, n: (0.5, "flow"))
    g.eviscerate_for(SimpleNamespace(build=build), SimpleNamespace(name="Eviscerate", group=1),
                     {"Speed": 1.5, "FrenzyChargesMax": 3})
    assert build.frenzy_busy_k == pytest.approx(4 / (5.8 * 1.5))
    g.eviscerate_for(SimpleNamespace(build=build), SimpleNamespace(name="Sword Slash", group=1), {"Speed": 1.0})
    assert build.frenzy_busy_k == 0.0


def test_eviscerate_consumes_all_its_frenzy_charges():
    # (GEMR32: "Consumes your Frenzy Charges ..." : all the charges made reach it, up to its uses x the maximum)
    assert "Eviscerate" in conditions.CONSUMES_ALL["Frenzy"] and "Eviscerate" in conditions.CONSUME_FIRST_SKILLS
    out = conditions.consume_all_split({"Eviscerate": 0.22}, "Frenzy", 0.66, 3)
    assert out["Eviscerate"][0] == pytest.approx(0.66)
