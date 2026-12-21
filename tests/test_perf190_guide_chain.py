"""PERF190 round 3 row 3 (GUIDE_CHAIN, OFF by default): the play guide's trials with one assumption apply each, the
last trial's put-back switched with the next trial, and one put-back at the end. Stand-ins: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import play_guide


class Build:
    """A build whose DPS is 100, less 10 for each condition switched off (as applied); set_config and apply counted."""

    def __init__(self):
        self.config = {"conditionAtCloseRange": True, "conditionStationary": True, "conditionHitRecently": True}
        self.applied = dict(self.config)
        self.sets: list[dict] = []
        self.stats = {}
        self.objective = SimpleNamespace(life_factor=1.0,
                                         dps=lambda stats: 100.0 - 10 * sum(1 for v in self.applied.values() if not v))

    def set_config(self, vars):
        self.sets.append(dict(vars))
        self.config.update(vars)

    def call(self, name, **kw):
        return {"input": dict(self.config)} if name == "getConfig" else {"groups": []}


def search_for(build):
    applies = []

    def apply():
        applies.append(1)
        build.applied = dict(build.config)

    active = {var: {"value": True} for var in build.config}
    return SimpleNamespace(build=build, conditions=SimpleNamespace(active=active), uptime_rows=[], usage=None,
                           assumptions=SimpleNamespace(apply=apply)), applies


@pytest.fixture
def plain(monkeypatch):
    monkeypatch.setattr(play_guide, "whatifs_on", lambda: True)
    monkeypatch.setattr(play_guide, "fresh_base_on", lambda: False)
    monkeypatch.setattr(play_guide, "OFF_OPTIONS", {})
    monkeypatch.setattr(play_guide, "seething_pause", lambda search, headline: None)
    monkeypatch.setattr(play_guide, "alignment_row", lambda search, headline: None)


@pytest.mark.parametrize("chain", [False, True])
def test_the_rows_and_the_build_left_are_the_same_either_way(plain, monkeypatch, chain):
    monkeypatch.setattr(play_guide, "GUIDE_CHAIN", chain)
    build = Build()
    search, applies = search_for(build)
    rows = play_guide.guide(search, fresh_base=False)
    assert sorted((r["var"], r["dps_with"], r["dps_without"]) for r in rows) == [
        ("conditionAtCloseRange", 100.0, 90.0), ("conditionHitRecently", 100.0, 90.0),
        ("conditionStationary", 100.0, 90.0)]
    assert build.config == build.applied == {"conditionAtCloseRange": True, "conditionStationary": True,
                                             "conditionHitRecently": True}  # (every trial put back, and applied)
    assert len(applies) == (3 + 1 if chain else 2 * 3)  # (chained: one per trial and the last put-back)


def test_chained_the_next_trial_carries_the_last_ones_put_back(plain, monkeypatch):
    monkeypatch.setattr(play_guide, "GUIDE_CHAIN", True)
    build = Build()
    search, _ = search_for(build)
    play_guide.guide(search, fresh_base=False)
    assert build.sets[1] == {"conditionAtCloseRange": True, "conditionStationary": False}
    assert build.sets[-1] == {"conditionHitRecently": True}


def test_off_by_default():
    import os

    if os.environ.get("POE2_PLAY_GUIDE_CHAIN") is None:
        assert play_guide.GUIDE_CHAIN is False
