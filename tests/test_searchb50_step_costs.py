"""SEARCHB50, FRESH1's D65: a search never learns from earlier searches (THE USER, 22 Dec: "No, start fresh each time"). Each finish
wrote its steps' seconds to data/finalize_costs.json and the next plans read them. A step the time limit had cut was written as one
that takes 0.1 s, so after a few cut runs the step that fills empty support sockets got 0.1-0.2 s in every later search."""

from __future__ import annotations

from builder.search import inner, tail_costs


def test_no_file_is_read_or_written_unless_one_is_named(monkeypatch):
    monkeypatch.delenv("POE2_FINALIZE_COSTS", raising=False)
    monkeypatch.setattr(tail_costs.tempfile, "mkstemp", lambda *a, **k: 1 / 0)  # (any write goes through it)
    assert tail_costs.path() is None and tail_costs._read() == {}
    tail_costs.record(3, {"light supports": 0.1, "fillers": 0.2}, warm=9.0)
    defaults = tail_costs.costs(3, measured=False)
    assert tail_costs.costs(3) == {**defaults, "confirm pass": tail_costs.DEFAULTS["finish pass"]}
    assert tail_costs.costs(3)["light supports"] == 45.0


def test_a_step_the_time_limit_cut_is_no_reading():
    trace = inner.TimedTrace.__new__(inner.TimedTrace)
    list.__init__(trace)
    rows = [["loaded", 1.0, 0.0, 0.0, 0], ["open sockets", 1.0, 20.0, 20.0, 9],
            ["light supports" + inner.CUT_ROW, 1.0, 20.1, 20.1, 9], ["fillers" + inner.CUT_ROW, 1.0, 20.3, 20.3, 9],
            ["uptimes", 1.0, 28.3, 28.3, 9]]
    list.extend(trace, rows)
    read = inner.tail_costs(trace, 0)
    assert "light supports" not in read and "fillers" not in read
    assert read["open sockets"] == 20.0 and abs(read["uptimes"] - 8.0) < 1e-6


def test_a_cut_writes_the_row_the_reader_skips():
    clock = inner.FinalizeClock.__new__(inner.FinalizeClock)
    clock.cuts, trace = [], []

    class Build:
        score = 1.0

    clock.cut(Build(), "light supports", "no time", trace)
    assert trace[0][0].endswith(inner.CUT_ROW) and trace[0][0].startswith("light supports")
