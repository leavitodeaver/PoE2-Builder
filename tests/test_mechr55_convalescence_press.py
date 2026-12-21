"""MECHR55 row 2 (MECHR53's (c), a small OVERCOUNT of the main): Convalescence's press is charged at the rate the build
uses it, min(its cooldown + buff cycle, the boss's hits), 0 with no Energy Shield or no hits (inner.HIT_GATED_PRESSES).
Pure, no PoB."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

import builder.search.inner as inner
from builder.request import constraints
from builder.search import models

NAME = "Convalescence"
# (real PoB POE2T36036, MECHR53: the pressable half's useRates row)
ROW = {"index": 2, "active": 2, "name": NAME, "skillId": "ConvalescenceActivePlayer", "speed": 1.29, "castRate": 1.29,
       "cooldown": 30.03, "duration": 4.455, "cooldownWaitsBuff": True, "repeats": 1}


def test_its_rate_is_its_cycle_where_the_boss_hits_more_often():
    uses, how, seconds = inner.hit_gated_use(ROW, 0.5, "every 2 s", 1000.0)
    assert uses == pytest.approx(1 / (30.03 + 4.455))  # (the cooldown waits for its 4.455 s buff: models.buff_wait)
    assert seconds == pytest.approx(models.press_action(ROW)) and seconds > 0
    assert "each time it's ready" in how


def test_its_rate_is_the_boss_hits_where_they_are_rarer():
    uses, how, _ = inner.hit_gated_use(ROW, 0.01, "every 100 s", 1000.0)
    assert uses == pytest.approx(0.01) and "after the boss's hits" in how


@pytest.mark.parametrize("hits, shield", [(0.0, 1000.0), (0.5, 0.0)])
def test_no_hits_or_no_energy_shield_is_no_press(hits, shield):
    assert inner.hit_gated_use(ROW, hits, "", shield)[0] == 0.0


def test_convalescence_is_a_button():
    gem = {"name": NAME, "support": False, "skillTypes": ["Buff", "OngoingSkill", "HasReservation", "Persistent"]}
    assert constraints.presses(gem)


def _search(monkeypatch, groups, rows_for):
    calls = []

    def call(name, **kw):
        calls.append((name, kw))
        if name == "groups":
            return {"mainSocketGroup": 1, "groups": groups}
        return {"rates": rows_for(kw)}

    build = SimpleNamespace(call=call, objective=SimpleNamespace(), ctx=SimpleNamespace(gems={}, any_gems={}, all_gems={}))
    search = object.__new__(inner.Search)
    search.build = build
    search.gems = SimpleNamespace(buttons=lambda: [NAME])
    monkeypatch.setattr(inner, "upkeep_charged_elsewhere", lambda: set())
    return search, calls


def test_the_candidates_read_its_pressable_half(monkeypatch):
    groups = [{"index": 1, "main": True, "gems": [{"name": "Spark"}]},
              {"index": 2, "mainActiveSkill": 1, "gems": [{"name": NAME}],
               "skills": [{"name": NAME, "id": "ConvalescencePlayer"}, {"name": NAME, "id": "ConvalescenceActivePlayer"}]}]

    def rows_for(kw):  # (the selected Persistent half: no use; the second active: the press)
        if kw.get("actives"):
            assert kw["actives"] == [2] and kw["indices"] == [2]
            return [dict(ROW)]
        return [{"index": 2, "active": 1, "name": NAME, "speed": 0}]

    search, _ = _search(monkeypatch, groups, rows_for)
    found = search.upkeep_candidates()
    assert found[NAME]["skillId"] == "ConvalescenceActivePlayer"
    monkeypatch.setattr(inner, "UPKEEP_HIT_GATED", False)  # (the switch: as before, no row)
    search, _ = _search(monkeypatch, groups, rows_for)
    assert search.upkeep_candidates() == {}


def test_another_persistent_gems_second_half_is_not_read(monkeypatch):
    groups = [{"index": 1, "main": True, "gems": [{"name": "Spark"}]},
              {"index": 2, "gems": [{"name": "Iron Ward"}],
               "skills": [{"name": "Iron Ward", "id": "IronWardPlayer"}, {"name": "Iron Ward", "id": "IronWardNovaPlayer"}]}]
    search, calls = _search(monkeypatch, groups, lambda kw: [{"index": 2, "name": "Iron Ward", "speed": 0}])
    search.gems = SimpleNamespace(buttons=lambda: ["Iron Ward"])
    assert search.upkeep_candidates() == {}
    assert not any(kw.get("actives") for name, kw in calls if name == "useRates")


def test_the_round_charges_it_whatever_the_score_and_never_drops_it(monkeypatch):
    monkeypatch.setattr(inner, "UPKEEP_PRESS", True)
    monkeypatch.setattr(inner, "UPKEEP_WALK", True)
    enabled = {2: True}
    objective = SimpleNamespace(upkeep_busy=0.0, upkeep_rates={}, dps=lambda stats: math.exp(stats["score"]))
    build = SimpleNamespace(objective=objective, stats={"score": 0.0, "EnergyShield": 2000.0}, score=0.0,
                            ctx=SimpleNamespace(request=SimpleNamespace(require=SimpleNamespace(skills=[]))))
    build.set_group = lambda index, enabled=True, _state=enabled: _state.__setitem__(index, enabled)
    build.groups = lambda: [{"main": False, "enabled": enabled[2], "gems": [{"name": NAME}]}]
    search = object.__new__(inner.Search)
    search.build = build
    search.assumptions = SimpleNamespace(boss_hit_rate=lambda: (0.4, "the boss's damaging uses"))
    search.upkeep_candidates = lambda: {NAME: dict(ROW, groups=[2])}

    def rescore():  # (its effect isn't in the score: off reads higher (no cast time), on only costs)
        score = math.log(1 - objective.upkeep_busy) + (0.0 if enabled[2] else 0.001)
        build.stats, build.score = {"score": score, "EnergyShield": 2000.0}, score
        return score

    search._rescore = rescore
    search._rest_rescore = lambda label: (rescore(), objective.dps(build.stats))
    search.upkeep_round()
    assert enabled == {2: True}
    cycle = 1 / (30.03 + 4.455)
    assert objective.upkeep_rates == {NAME: pytest.approx(cycle)}
    assert objective.upkeep_busy == pytest.approx(cycle * models.press_action(ROW))
    assert not getattr(search, "upkeep_dropped", {})
