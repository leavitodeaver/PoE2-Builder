"""SEARCHB45 (the manager's ruling, 21 Dec 22:45): finalize settles the state it delivers to rest and delivers THAT reading,
labelled, inside the hard end. run1fixed seed 1 went out 0.5% under what it read one settle later (POE2T36731)."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

from builder.search import inner


class Search:
    """A stand-in whose DPS follows `readings`, one per settle; weigh_uptimes multiplies by `weigh`."""

    def __init__(self, *readings, weigh=1.0, quiet=False):
        self.readings, self.n, self.weigh, self.weighed, self.quiet = list(readings), 0, weigh, 0, quiet
        self.restored = []
        ob = SimpleNamespace(dps=lambda stats: self.now(), score=lambda stats: self.now() / 1000)
        self.build = SimpleNamespace(objective=ob, stats={}, score=0.0, snapshot=lambda: self.n, restore=self.restore)

    def now(self):
        return self.readings[min(self.n, len(self.readings) - 1)] * (self.weigh if self.weighed else 1.0)

    def restore(self, snap):
        self.restored.append(snap)
        self.n = snap

    def settle(self):
        self.n += 1
        return not self.quiet

    def weigh_life(self):
        pass

    def weigh_uptimes(self):
        self.weighed += 1


class Hard:
    def __init__(self, left):
        self.left = left

    def past(self, ahead=0.0):
        return ahead > self.left


def test_the_rested_reading_is_delivered_and_weighed_again():
    s = Search(100_000.0, 100_500.1, 100_500.0, weigh=1.001)
    rest = inner.deliver_at_rest(s)
    assert rest["rested"] and rest["weighed"] and s.weighed == 1 and not s.restored
    assert rest["from"] == 100_000.0 and rest["to"] == 100_500.0 * 1.001 and s.build.score == rest["to"] / 1000
    entry = inner.rest_entry(rest, None)
    assert entry["label"] == "Settled to rest at the end" and entry["value"].startswith("100,000 -> 100,6")
    assert set(entry) == {"label", "value", "basis", "confidence"}
    assert inner.rest_row(rest).startswith("settled to rest: DPS 100,000 -> 100,600 (2 settle(s), its part-time")


def test_a_state_at_rest_costs_one_settle_and_no_label():
    s = Search(100_000.001, 100_000.0)
    rest = inner.deliver_at_rest(s)
    assert rest["rested"] and not rest["weighed"] and s.n == 1 and inner.rest_entry(rest, None) is None
    assert inner.rest_note("the finish did not settle: two states", rest) == "the finish did not settle: two states"


def test_a_state_that_never_rests_delivers_the_lowest_it_read():
    s = Search(100.0, 120.0, 90.0, 120.0, 90.5)
    rest = inner.deliver_at_rest(s)
    assert not rest["rested"] and not rest["cut"] and s.restored == [2] and rest["to"] == 90.0
    assert inner.rest_entry(rest, None)["label"] == "Not at rest at the end"


def test_nothing_runs_past_the_hard_end(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_DELIVER_AT_REST", "1")  # (the default since PERF192, "always": at most two plain settles there)
    s = Search(100.0, 150.0)
    rest = inner.deliver_at_rest(s, Hard(5.0), ahead=4.0, each=2.0)
    assert s.n == 0 and rest["cut"] and rest["to"] == 100.0 and inner.rest_row(rest).startswith("settle to rest: not run, past the run's time limit")
    s = Search(100.0, 150.0, 150.0, weigh=0.5)
    rest = inner.deliver_at_rest(s, Hard(5.0), ahead=2.0, each=1.0, weigh=60.0)
    assert rest["rested"] and not rest["weighed"] and rest["to"] == 150.0  # (the weighing doesn't fit; the settles do)


def test_the_finish_note_names_the_number_delivered():
    s = Search(100_000.0, 120_000.0, 120_000.0)
    rest = inner.deliver_at_rest(s)
    note = inner.rest_note("the finish did not settle: two states, the lower shown (DPS 100,000 shown)", rest)
    assert note.endswith("settled to rest and reads 120,000 DPS, the number delivered")
    assert inner.rest_entry(rest, note) is None  # (one label, not two)


def test_the_switch(monkeypatch):
    monkeypatch.setattr(inner, "DELIVER_AT_REST", False)
    assert inner.deliver_at_rest(Search(1.0, 2.0)) is None
    assert inner.rest_entry(None, None) is None and inner.rest_note("x", None) == "x"


def test_finalize_rests_before_anything_reads_the_delivered_build():
    src = inspect.getsource(inner.finalize_task)
    order = [src.index(k) for k in ("search.gems.budget_guard()", "rest = deliver_at_rest(", "guide_on_delivered(", 'build.call("exportXml")')]
    assert order == sorted(order)
