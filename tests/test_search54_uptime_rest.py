"""SEARCH54 (MECHB89's find via the manager 1 Dec 16:47): the part-time effects' ratios are read with the models at rest,
and the corrections for effects read together stay on between rounds. Pure: a stand-in whose models move the DPS until
applied enough times (as 7609003c5b's first settle after a load: x0.597 on one more apply, POE2T0028)."""
from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.inner import Search

FLASKS = {"flaskSlot:Flask 1:A": (0.5, {"label": "Flask 1", "value": True}),
          "flaskSlot:Flask 2:B": (0.5, {"label": "Flask 2", "value": True})}


def stand_in(monkeypatch, moves: list[float], off: float = 0.8):
    """The DPS is 1000 x the product of `moves` still to come (each apply takes one) x `off` per effect switched off."""
    state = {"moves": list(moves), "off": set()}

    def dps():
        rest = 1.0
        for m in state["moves"]:
            rest *= m
        return 1000.0 / rest * off ** len(state["off"])

    def apply():
        if not state["moves"]:
            return False
        state["moves"].pop(0)
        build.stats = {"D": dps()}
        return True

    def switch(search, values):
        for var, value in values.items():
            (state["off"].discard if value else state["off"].add)(var)
        build.stats = {"D": dps()}

    monkeypatch.setattr(inner, "_part_time", lambda search: FLASKS)
    monkeypatch.setattr(inner, "_switch", switch)
    monkeypatch.setattr(inner, "_uptime_floor_rows", lambda *a: [])
    monkeypatch.setattr(inner, "_off_stats", lambda search, infos: {"D": dps() * off ** len(infos) * 0.9})
    objective = SimpleNamespace(dps=lambda stats: stats["D"], uptime_factor=1.0, floor_deltas=[])
    objective.score = lambda stats: stats["D"] * objective.uptime_factor
    build = SimpleNamespace(objective=objective, stats={"D": dps()}, score=0.0)
    search = SimpleNamespace(build=build, play_notes={}, uptime_cache={}, floor_without=lambda live, on_stats: [],
                             assumptions=SimpleNamespace(apply=apply))
    return search, objective


def test_the_ratios_are_read_with_the_models_at_rest(monkeypatch):
    # (before: the first OFF reading followed one more apply, x0.6 on its own, read as the effect's: ratio 0.48, not 0.8)
    search, objective = stand_in(monkeypatch, moves=[0.6, 0.6])
    Search.weigh_uptimes(search)
    assert search.uptime_cache["flaskSlot:Flask 1:A"][0] == pytest.approx(0.8)
    assert search.uptime_cache["flaskSlot:Flask 2:B"][0] == pytest.approx(0.8)


def test_a_state_still_moving_divides_by_the_reading_after_the_effect(monkeypatch):
    search, _ = stand_in(monkeypatch, moves=[0.6])
    on = search.build.objective.dps(search.build.stats)
    ratio, _, _ = inner._without(search, "flaskSlot:Flask 1:A", FLASKS["flaskSlot:Flask 1:A"][1], dict(search.build.stats), on)
    assert ratio == pytest.approx(0.8)  # (not 0.48: the models' move is not the effect's)


def test_the_shared_flag_correction_stays_on_between_rounds(monkeypatch):
    search, objective = stand_in(monkeypatch, moves=[])
    Search.weigh_uptimes(search)
    weighed = objective.uptime_factor
    assert search.uptime_groups and weighed < (0.5 + 0.5 * 0.8) ** 2  # (UsingFlask: both off reads lower still)
    Search.follow_uptimes(search)  # (a settle between rounds: the same effects, the same factor)
    assert objective.uptime_factor == pytest.approx(weighed)


def test_a_reference_on_a_stale_factor_is_flagged_and_left_as_it_was(monkeypatch):
    # (SEARCH55: inner.uptime_drift, gate4.fair_reference's UNSETTLED check; 7609003c5b read x1.085 HIGH, POE2T0028)
    search, objective = stand_in(monkeypatch, moves=[])
    Search.weigh_uptimes(search)
    weighed = objective.uptime_factor
    objective.uptime_factor = weighed * 1.085  # (a stale cached factor)
    restored = []
    search.build.snapshot = lambda: {"factor": objective.uptime_factor}
    search.build.restore = lambda snap: (restored.append(1), setattr(objective, "uptime_factor", snap["factor"]))
    search.settle = lambda: False
    search.weigh_uptimes = lambda: Search.weigh_uptimes(search)
    objective.dps = lambda stats: stats["D"] * objective.uptime_factor
    drift = inner.uptime_drift(search)
    assert drift["flagged"] and drift["rest_factor"] == pytest.approx(weighed)
    assert drift["rest"] / drift["delivered"] == pytest.approx(1 / 1.085)
    assert restored and objective.uptime_factor == pytest.approx(weighed * 1.085)


def test_a_reference_at_rest_is_not_flagged(monkeypatch):
    search, objective = stand_in(monkeypatch, moves=[])
    Search.weigh_uptimes(search)
    search.build.snapshot = lambda: {}
    search.build.restore = lambda snap: None
    search.settle = lambda: False
    search.weigh_uptimes = lambda: Search.weigh_uptimes(search)
    objective.dps = lambda stats: stats["D"] * objective.uptime_factor
    drift = inner.uptime_drift(search)
    assert not drift["flagged"] and drift["worst"] == pytest.approx(0.0)
