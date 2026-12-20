"""PERF189 (the manager 20 Dec 05:31): the charm advice is never an unbounded step. A try cut by its window puts the build
back and names the slot; the step's window leaves the steps after it their time; it always writes its own trace row."""
from __future__ import annotations

import inspect

from builder.search import charm_feed, inner
from builder.search.state import OutOfTime
from tests.test_roles3_charm_feed import opt, stubs  # noqa: F401 (the fixture)
from tests.test_roles6_advice import _own


def test_a_try_the_window_cuts_puts_the_build_back_and_names_the_slot(stubs, monkeypatch):
    search = stubs([opt("Stun Charm", "stun", "Stun"), opt("Freeze Charm", "freeze", "Freeze")])
    _own(search)
    monkeypatch.setattr(charm_feed, "CHARM_ADVICE_TRIES", 1)
    seen = {}

    def cut():
        seen["stop_at"] = getattr(search.build, "stop_at", None)
        raise OutOfTime()

    search.gear.settle = cut
    search.build.stop_at = None
    rows = charm_feed.charm_advice_round(search, deadline=1e18)
    assert seen["stop_at"] == 1e18 + charm_feed.CHARM_ADVICE_GRACE  # (the try ran under the window's stop)
    cut_rows = [r for r in rows if "ran out during this slot's try" in r["why"]]  # (PERF190: t187 adds rows after it)
    assert len(cut_rows) == 1 and cut_rows[0]["slot"] == "Charm 2"
    assert not any("beats yours" in r["why"] for r in rows)  # (ROLES7's "none beats yours": not after a cut)
    assert search.build.equipped["Charm 2"].name == "Topaz Charm"  # (the build as it was)
    assert search.build.stop_at is None and search.charm_advice_timing["cut"] == "Charm 2"
    assert any("ran out during" in n for n in charm_feed.advice_notes(rows))


def test_the_step_leaves_the_later_steps_their_time_and_always_writes_a_row():
    src = inspect.getsource(inner.charm_advice_step)
    # (PERF190 for TRAIN188: the advice, the charge sources and the weakness charms share the window, charm_window)
    assert all(f'charm_window(hard, owe, "{r}")' in src for r in inner.CHARM_ROUNDS) and "hard.clamp(" not in src
    assert "hard.before(owe)" in inspect.getsource(inner.charm_window)
    finalize = inspect.getsource(inner.finalize_task)
    assert 'owe=owed(light, "light supports"))  # (PERF189' in finalize
    # (its row isn't one tail_costs reads as "play": the advice's seconds stay off the play step's reading)
    assert not "charm advice (none)".startswith(("play", "resolve", "weapon sets"))
