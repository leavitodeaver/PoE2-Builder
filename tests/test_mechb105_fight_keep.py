"""MECHB105 (POE2T12161 / 12164, an OVERCOUNT on THE USER's Spirit Walker's final headline): a lone rate_presses call (a
search press round) keeps RAMP's real-fight whole-build scales; the call inside Assumptions.wanted resets them as before
(they are set again just after it there)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, fight_ramp
from builder.search.assumptions import Assumptions


class _Build:
    def __init__(self):
        self.objective = SimpleNamespace(whole_scales={fight_ramp.USES_KEY: 0.991, fight_ramp.WARCRY_KEY: 1.02,
                                                       "Enemies are Culled on Block": 1.1},
                                         cull_scale=1.3, press_scales={})
        self.ctx = SimpleNamespace(gems={}, all_gems={})
        self.press_fight_hold = True

    def call(self, method, **kw):
        assert method == "groups"
        return {"mainSocketGroup": 1, "groups": []}


def _assumptions(monkeypatch, build):
    a = Assumptions.__new__(Assumptions)
    a.build = build
    monkeypatch.setattr(Assumptions, "main_time_only", lambda self, main, x: ({}, []))
    monkeypatch.setattr(Assumptions, "consume_ignite", lambda self, groups, rates: [])
    monkeypatch.setattr(Assumptions, "cull_window", lambda self: [])
    # (TRAIN 170: BEAST9's Mist Raven cull reader, hooked beside cull_window, reads build.groups(): stubbed alike)
    monkeypatch.setattr(Assumptions, "mist_raven_cull", lambda self: [])
    return a


def test_a_lone_call_keeps_the_fight_scales_and_resets_the_cull_ones(monkeypatch):
    build = _Build()
    _assumptions(monkeypatch, build).rate_presses()
    assert build.objective.whole_scales == {fight_ramp.USES_KEY: 0.991, fight_ramp.WARCRY_KEY: 1.02}
    assert build.objective.cull_scale == 1.0


def test_the_call_in_wanted_and_the_switch_off_reset_them_all(monkeypatch):
    build = _Build()
    _assumptions(monkeypatch, build).rate_presses(keep_fight=False)
    assert build.objective.whole_scales == {}
    build = _Build()
    monkeypatch.setattr(assumptions, "PRESS_KEEP_FIGHT", False)
    _assumptions(monkeypatch, build).rate_presses()
    assert build.objective.whole_scales == {}
