"""SEARCH56 (TIME4's 2b75d seed-2 diagnosis, the manager 2 Dec 12:51): the side presses step (inner.Search.side_press_round)
adds a damaging skill the build doesn't have as a pressed Full DPS group; OFF unless POE2_SEARCH_SIDE_PRESS=1. Pure: a
stand-in search (the real step on 10469's build: POE2T10255, Sunder kept, x1.177)."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import inner


class _Boom:
    def __getattr__(self, name):
        raise AssertionError(f"the step touched the build ({name}) while switched off")



def _fake(**kw):
    """A Search stand-in; its _rescore is Search's own (SEARCH61: the trials and re-applies call it) on the stand-in's
    settle and objective, unless the test gives one."""
    ns = SimpleNamespace(**kw)
    if "_rescore" not in kw:
        ns._rescore = lambda: inner.Search._rescore(ns)
    return ns


def test_off_by_default_and_touches_nothing(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_SIDE_PRESS", raising=False)
    monkeypatch.setattr(inner, "SIDE_PRESS", False)
    fake = _fake(build=_Boom(), gems=_Boom(), ctx=_Boom())
    assert inner.Search.side_press_round(fake, float("inf")) is False


def test_kinds_with_their_own_round_are_not_candidates():
    for kind in ("Meta", "Persistent", "Triggered", "Totem", "Mark", "Channel"):
        assert kind in inner.SIDE_PRESS_SKIP


def test_a_kept_skill_with_no_gain_is_put_back(monkeypatch):
    """The trial's best is re-applied; a re-applied state that doesn't hold the gain restores the snapshot."""
    monkeypatch.setattr(inner, "SIDE_PRESS", True)
    calls = []

    class _Build:
        score = 1.0
        stats = {}

        def main_group(self):
            return {"index": 1}

        def snapshot(self):
            return {"score": self.score}

        def restore(self, snap):
            calls.append("restore")
            self.score = snap["score"]

        def set_group(self, **kw):
            calls.append(("add", kw["gems"][0]["name"]))
            return {"index": 9}

    build = _Build()
    build.objective = SimpleNamespace(score=lambda stats: build.score, dps=lambda stats: 0.0)
    trial_scores = iter([2.0, 1.0])  # (the trial gains; the re-applied state doesn't)

    def press_round(deadline, only=None):
        build.score = next(trial_scores)

    fake = _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                 gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                 side_press_candidates=lambda: ["Leap Slam"], settle=lambda: None, press_round=press_round)
    assert inner.Search.side_press_round(fake, float("inf")) is False
    assert calls == [("add", "Leap Slam"), "restore", ("add", "Leap Slam"), "restore"]
    assert build.score == 1.0
