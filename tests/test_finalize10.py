"""FINALIZE10 (POE2T24157, bt14 950 s / 3 workers on t179e: finalize ended 72 s past its hard end): the fillers' light form
in the reserve holds SEARCHB30's flask / charm fill, not the bare fill alone."""
from __future__ import annotations

import statistics

from builder.search import inner, tail_costs


def test_tail_costs_reads_the_flask_fill_part():
    trace = [["choices (unchanged)", 5.2, 299.8, 299.8, 2966],
             ["fillers [late fill 0.0 s, trials 0.0 s, bare fill 0.0 s, flask fill 112.5 s]", 5.26, 412.4, 412.4, 3000]]
    out = inner.tail_costs(trace, 0)
    assert out["flask fill"] == 112.5 and out["bare fill"] == 0.0
    assert round(out["fillers"], 1) == 112.6


def test_fillers_light_form_adds_the_flask_fill(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    monkeypatch.setattr(tail_costs, "P90", False)  # (FINALIZE11: the slowest-reading rule, POE2_SEARCH_RESERVE_P90=0)
    for bare, flask in ((11.2, 30.0), (43.1, 112.5), (10.9, 0.0)):
        tail_costs.record(3, {"fillers": bare + flask + 1.0, "bare fill": bare, "flask fill": flask})
    assert tail_costs.costs(3)["fillers"] == 43.1 + 112.5  # (each its slowest recent reading)
    monkeypatch.setattr(tail_costs, "FLASK_RESERVE", False)
    assert tail_costs.costs(3)["fillers"] == 43.1  # (the switch off: the bare fill alone, before)


def test_flask_fill_alone_without_a_bare_reading(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    tail_costs.record(1, {"fillers": 80.0, "flask fill": 70.0})
    assert tail_costs.costs(1)["fillers"] == tail_costs.DEFAULTS["bare fill"] + 70.0  # (A67-228)
    # a light fillers reading from before the flask fill (bt11 on 1 worker: 15.6 s) holds none of it: the larger reads
    tail_costs.record(1, {"fillers (light)": 15.6})
    assert tail_costs.costs(1)["fillers"] == tail_costs.DEFAULTS["bare fill"] + 70.0  # (A67-228)
    tail_costs.record(1, {"fillers (light)": 110.0})  # (made with the flask fill: their median 62.8 is below 87)
    assert tail_costs.costs(1)["fillers"] == tail_costs.DEFAULTS["bare fill"] + 70.0  # (A67-228)
    tail_costs.record(1, {"fillers (light)": 120.0})  # (median 110 > 87: the light readings read)
    assert tail_costs.costs(1)["fillers"] == 110.0
    monkeypatch.setattr(tail_costs, "FLASK_RESERVE", False)
    assert tail_costs.costs(1)["fillers"] == statistics.median([15.6, 110.0, 120.0])
