"""SEARCH45, AUDIT42 A42-31 (an OVERCOUNT): a kept-up skill held in two groups (b15's Sigil of Power: its gem, and
Apocalypse Post's granted copy) is switched off and on in every group together. Pure, no PoB."""
from __future__ import annotations

import math
from types import SimpleNamespace

import builder.search.inner as inner

SIGIL = "Sigil of Power"


def test_upkeep_candidates_name_every_group_holding_the_skill(monkeypatch):
    groups = [{"index": 1, "main": True, "gems": [{"name": "Spark"}]},
              {"index": 5, "gems": [{"name": SIGIL}]},
              {"index": 18, "fromItem": True, "gems": [{"name": SIGIL}]},
              {"index": 9, "enabled": False, "gems": [{"name": SIGIL}]}]

    def call(name, **kw):
        if name == "groups":
            return {"mainSocketGroup": 1, "groups": groups}
        return {"rates": [{"index": i, "name": SIGIL, "speed": 1.6, "cooldown": 6.2} for i in kw["indices"]]}

    build = SimpleNamespace(call=call, objective=SimpleNamespace(), ctx=SimpleNamespace(gems={}, any_gems={}, all_gems={}))
    search = object.__new__(inner.Search)
    search.build = build
    search.gems = SimpleNamespace(buttons=lambda: [SIGIL])
    monkeypatch.setattr(inner, "upkeep_charged_elsewhere", lambda: set())
    found = search.upkeep_candidates()
    assert set(found) == {SIGIL} and found[SIGIL]["groups"] == [5, 18]  # (group 9 is off already)


def test_switching_a_skill_off_switches_off_every_copy(monkeypatch):
    monkeypatch.setattr(inner, "UPKEEP_PRESS", True)
    enabled = {5: True, 18: True}
    objective = SimpleNamespace(upkeep_busy=0.0, upkeep_rates={}, dps=lambda stats: math.exp(stats["score"]))
    build = SimpleNamespace(objective=objective, stats={"score": 0.0}, score=0.0,
                            ctx=SimpleNamespace(request=SimpleNamespace(require=SimpleNamespace(skills=[]))))
    build.set_group = lambda index, enabled=True, _state=enabled: _state.__setitem__(index, enabled)
    build.groups = lambda: [{"main": False, "enabled": enabled[i], "gems": [{"name": SIGIL}]} for i in enabled]
    search = object.__new__(inner.Search)
    search.build = build
    row = {"index": 5, "groups": [5, 18], "cooldown": 6.2, "speed": 1.6}
    search.upkeep_candidates = lambda: {SIGIL: dict(row)} if any(enabled.values()) else {}

    def rescore():  # (the buff counts while EITHER copy is on: off only when both are; its casts cost 20%)
        score = (0.1 if any(enabled.values()) else 0.0) + math.log(1 - objective.upkeep_busy)
        build.stats, build.score = {"score": score}, score
        return score

    search._rescore = rescore
    monkeypatch.setattr(inner, "upkeep_use", lambda r: (0.2, "on its cooldown", 1.0))
    search.upkeep_round()
    assert enabled == {5: False, 18: False}  # (before: group 5 off, group 18 left on, its buff counted uncharged)
    assert set(search.upkeep_dropped) == {SIGIL}
