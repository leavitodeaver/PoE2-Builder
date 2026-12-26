"""FIXUP13, AUDIT106 A67-505 (an OVERCOUNT hazard): a private build alternates between two states each time the models
are applied (0.09% apart; PERF190's POE2T35470 / 35471). finish_to_rest compared PASS ends, so with an even number of
applies a pass every pass ended on the same phase and read "at rest" on it (WEIGH_REST delivered the higher). Now the
delivered state is probed with the models applied again (inner.finish_cycle_probe): a 2-cycle delivers the LOWER state
whatever phase the passes ended on. Pure: stand-in builds."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.search import inner

HIGH, LOW = 100_090.0, 100_000.0


def _search(flips: bool, start: float, applies_a_pass: int, drift: float = 0.0, gems: bool = False):
    """A build whose every models apply flips HIGH <-> LOW (`flips`), else adds `drift`; a pass = `applies_a_pass` applies."""
    build = SimpleNamespace(stats={"dps": start}, objective=SimpleNamespace(dps=lambda stats: stats["dps"]))
    build.score = math.log(start)
    restores = []

    def put(dps):
        build.stats = {"dps": dps}
        build.score = math.log(dps)

    build.snapshot = lambda: build.stats["dps"]
    build.restore = lambda snap: (restores.append(snap), put(snap))

    def apply():
        d = build.stats["dps"]
        put((LOW if d == HIGH else HIGH) if flips else d + drift)
        return True

    search = SimpleNamespace(build=build, assumptions=SimpleNamespace(apply=apply))
    if gems:
        search.conditions = SimpleNamespace(x=1)
        search.gems = SimpleNamespace(owner_state=lambda owner: {"x": 1} if owner is not None else None,
                                      put_incumbent=lambda st: build.restore(st["snap"]))

    def one_pass():
        for _ in range(applies_a_pass):
            apply()
    return search, one_pass, restores


@pytest.mark.parametrize("start", [HIGH, LOW])
@pytest.mark.parametrize("gems", [False, True])
def test_an_even_apply_pass_that_reads_at_rest_on_either_phase_delivers_the_lower(start, gems):
    search, one_pass, _ = _search(True, start, applies_a_pass=2, gems=gems)
    inner.finish_to_rest(search, one_pass, done=1)
    assert search.finish_at_rest  # (the pass ends repeat: the old guard saw no move)
    assert search.build.stats["dps"] == LOW
    assert search.finish_cycle["found"] == "2-cycle"
    assert "alternate between two states" in search.finish_cycle_note and "100,000.0" in search.finish_cycle_note


@pytest.mark.parametrize("start", [HIGH, LOW])
def test_an_odd_apply_pass_still_delivers_the_lower(start):
    """The pass ends alternate (the old lower-of-two guard's case): the lower, as before."""
    search, one_pass, _ = _search(True, start, applies_a_pass=1)
    inner.finish_to_rest(search, one_pass, done=1)
    assert search.build.stats["dps"] == LOW


def test_a_build_at_rest_is_left_as_it_is():
    search, one_pass, restores = _search(False, 50000.0, applies_a_pass=2)
    inner.finish_to_rest(search, one_pass, done=1)
    assert search.build.stats["dps"] == 50000.0 and not restores
    assert search.finish_cycle["found"] == "rest" and search.finish_cycle_note is None
    assert len(search.finish_cycle["readings"]) == 2  # (one apply only)


def test_a_build_still_moving_per_apply_gets_the_lowest_of_three():
    # (drift 30 an apply: under FINISH_REST at the pass level, so "at rest"; the probe sees it move up: the first kept)
    search, one_pass, restores = _search(False, 50000.0, applies_a_pass=1, drift=30.0)
    inner.finish_to_rest(search, one_pass, done=1)
    start = search.finish_cycle["readings"][0][1]
    assert search.finish_cycle["found"] == "moving" and search.build.stats["dps"] == start and restores == [start]


def test_the_switch_off_and_a_stand_in_without_models_are_as_before(monkeypatch):
    search, one_pass, _ = _search(True, HIGH, applies_a_pass=2)
    monkeypatch.setattr(inner, "FINISH_CYCLE", False)
    inner.finish_to_rest(search, one_pass, done=1)
    assert search.build.stats["dps"] == HIGH and search.finish_cycle is None  # (the old reading: at rest on HIGH)
    monkeypatch.setattr(inner, "FINISH_CYCLE", True)
    search, one_pass, _ = _search(True, HIGH, applies_a_pass=2)
    del search.assumptions
    inner.finish_to_rest(search, one_pass, done=1)
    assert search.build.stats["dps"] == HIGH and search.finish_cycle is None


def test_the_probe_reaches_the_result_and_the_trace():
    src = open(inner.__file__, encoding="utf-8").read()
    assert '"finish_cycle": getattr(search, "finish_cycle", None)' in src
    assert "trace.append([search.finish_cycle_note" in src
