"""PERF189 row 2: a line's part-time ratios (Search.uptime_cache, uptime_groups) go with its state to the next task, so
that task's first settle doesn't read every effect again (THE USER's build: 182.7 s of a 20 s task, POE2T35432)."""

from __future__ import annotations

import json
import types

from builder.search import inner


def _search(cache, groups):
    return types.SimpleNamespace(uptime_cache=cache, uptime_groups=groups)


def test_the_ratios_round_trip_through_plain_state():
    cache = {"conditionOnslaught": (0.91, {"TotalDPS": -120.5}), "flask:Flask 1": (0.97, {})}
    groups = {frozenset({"flask:Flask 1", "flask:Flask 2"}): 0.995}
    state = json.loads(json.dumps(inner.carried_uptimes(_search(cache, groups))))  # (the state crosses to the workers)
    target = _search({}, {})
    inner.load_carried_uptimes(target, state)
    assert target.uptime_cache == cache
    assert target.uptime_groups == groups


def test_a_state_without_them_leaves_the_search_as_it_was():
    target = _search({"x": (0.5, {})}, {})
    inner.load_carried_uptimes(target, {"xml": "<PathOfBuilding2/>"})
    assert target.uptime_cache == {"x": (0.5, {})} and target.uptime_groups == {}


def test_state_and_load_carry_them_behind_the_switch():
    import inspect

    state_src, load_src = inspect.getsource(inner.Search.state), inspect.getsource(inner.Search.load)
    assert "carried_uptimes(self) if CARRY_UPTIMES" in state_src
    assert "if CARRY_UPTIMES:" in load_src and "load_carried_uptimes(self, state)" in load_src
